import hashlib
import hmac
import time
from fastapi import APIRouter, Request, Header, Depends, Response, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies.database_deps import get_db
from app.application.services.collector_service import EventCollectorService
from app.infrastructure.monitoring.collector_metrics import get_prometheus_metrics_payload, CONTENT_TYPE_LATEST
from app.core.config import settings


def verify_slack_signature(body: bytes, timestamp: str | None, signature: str | None, secret: str) -> bool:
    if not timestamp or not signature:
        return False
    try:
        if abs(time.time() - int(timestamp)) > 300:
            return False
    except ValueError:
        return False
    base = b"v0:" + timestamp.encode() + b":" + body
    expected = "v0=" + hmac.new(secret.encode(), base, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)

router = APIRouter(tags=["Multi-Source Event Collector & Observability Metrics"])


def require_integration_token(expected: str, supplied: str | None, source: str) -> None:
    if not expected:
        raise HTTPException(status_code=503, detail=f"{source} webhook authentication is not configured")
    if not supplied or not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=401, detail=f"Invalid {source} webhook token")


@router.post("/collect/jira", status_code=status.HTTP_202_ACCEPTED)
async def collect_jira_event(
    request: Request,
    x_atlassian_webhook_identifier: str = Header(None, alias="X-Atlassian-Webhook-Identifier"),
    x_collector_token: str = Header(None, alias="X-Collector-Token"),
    session: AsyncSession = Depends(get_db)
):
    """
    Ingest Jira issue webhooks (jira:issue_created, jira:issue_updated, jira:issue_deleted).
    """
    require_integration_token(settings.JIRA_WEBHOOK_TOKEN, x_collector_token, "Jira")
    payload = await request.json()
    delivery_id = x_atlassian_webhook_identifier or f"jira-evt-{hashlib.sha256(await request.body()).hexdigest()}"
    service = EventCollectorService(session)
    return await service.ingest_event("jira", payload, delivery_id, settings.TELEMETRY_ORG_ID)


@router.post("/collect/slack", status_code=status.HTTP_202_ACCEPTED)
async def collect_slack_event(
    request: Request,
    x_slack_request_timestamp: str = Header(None, alias="X-Slack-Request-Timestamp"),
    x_slack_signature: str = Header(None, alias="X-Slack-Signature"),
    session: AsyncSession = Depends(get_db)
):
    """
    Ingest Slack Event Subscriptions webhooks (chat.message, app_mention).
    Handles URL verification challenges automatically.
    """
    body = await request.body()
    if not settings.SLACK_SIGNING_SECRET:
        raise HTTPException(status_code=503, detail="Slack request signing is not configured")
    if not verify_slack_signature(body, x_slack_request_timestamp, x_slack_signature, settings.SLACK_SIGNING_SECRET):
        raise HTTPException(status_code=401, detail="Invalid Slack request signature")
    payload = await request.json()
    if payload.get("type") == "url_verification":
        return {"challenge": payload.get("challenge")}

    event = payload.get("event", {})
    delivery_id = payload.get("event_id") or event.get("client_msg_id") or f"slack-evt-{event.get('ts')}"
    service = EventCollectorService(session)
    return await service.ingest_event("slack", payload, delivery_id, settings.TELEMETRY_ORG_ID)


@router.post("/collect/prometheus", status_code=status.HTTP_202_ACCEPTED)
async def collect_prometheus_alert(
    request: Request,
    x_collector_token: str = Header(None, alias="X-Collector-Token"),
    session: AsyncSession = Depends(get_db)
):
    """
    Ingest Prometheus Alertmanager webhooks (firing & resolved operational alerts).
    """
    require_integration_token(settings.PROMETHEUS_WEBHOOK_TOKEN, x_collector_token, "Prometheus")
    payload = await request.json()
    delivery_id = f"prom-alert-{hashlib.sha256(await request.body()).hexdigest()}"
    service = EventCollectorService(session)
    return await service.ingest_event("prometheus", payload, delivery_id, settings.TELEMETRY_ORG_ID)


@router.post("/collect/grafana", status_code=status.HTTP_202_ACCEPTED)
async def collect_grafana_alert(
    request: Request,
    x_collector_token: str = Header(None, alias="X-Collector-Token"),
    session: AsyncSession = Depends(get_db)
):
    """
    Ingest Grafana Webhook alert notifications.
    """
    require_integration_token(settings.GRAFANA_WEBHOOK_TOKEN, x_collector_token, "Grafana")
    payload = await request.json()
    delivery_id = f"grafana-alert-{payload.get('ruleId')}-{hashlib.sha256(await request.body()).hexdigest()}"
    service = EventCollectorService(session)
    return await service.ingest_event("grafana", payload, delivery_id, settings.TELEMETRY_ORG_ID)


@router.get("/metrics", include_in_schema=False)
async def get_metrics():
    """
    Exposes Prometheus scrape metrics endpoint.
    """
    payload = get_prometheus_metrics_payload()
    return Response(content=payload, media_type=CONTENT_TYPE_LATEST)
