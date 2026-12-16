import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth_deps import get_current_user
from app.api.dependencies.database_deps import get_db
from app.api.schemas.analytics_schemas import AnalyticsTimeSeriesResponse
from app.domain.entities.user import User
from app.infrastructure.persistence.postgres.models.engineering_event_model import EngineeringEventModel
from app.infrastructure.persistence.postgres.models.github_models import PullRequestModel, RepositoryModel

router = APIRouter(prefix="/analytics", tags=["Engineering Analytics, Trends & Report Export"])

TIMEFRAME_DAYS = {"30d": 30, "90d": 90, "1y": 365}


def _event_payload(event: EngineeringEventModel) -> dict[str, Any]:
    payload = event.payload or {}
    return payload.get("normalized", payload.get("raw", payload))


async def _build_trends(session: AsyncSession, org_id, timeframe: str) -> AnalyticsTimeSeriesResponse:
    start = datetime.now(timezone.utc) - timedelta(days=TIMEFRAME_DAYS[timeframe])
    event_rows = (await session.execute(
        select(EngineeringEventModel)
        .where(EngineeringEventModel.org_id == org_id, EngineeringEventModel.created_at >= start)
        .order_by(EngineeringEventModel.created_at.asc())
    )).scalars().all()

    repo_ids = (await session.execute(
        select(RepositoryModel.id).where(RepositoryModel.org_id == org_id)
    )).scalars().all()
    prs = []
    if repo_ids:
        prs = (await session.execute(
            select(PullRequestModel)
            .where(PullRequestModel.repo_id.in_(repo_ids), PullRequestModel.merged_at.is_not(None),
                   PullRequestModel.merged_at >= start)
            .order_by(PullRequestModel.merged_at.asc())
        )).scalars().all()

    velocity = defaultdict(float)
    deployments = defaultdict(int)
    mttr_sum = defaultdict(float)
    mttr_count = defaultdict(int)
    bugs_opened = defaultdict(int)
    bugs_resolved = defaultdict(int)
    last_jira_state: dict[str, tuple[datetime, dict[str, Any]]] = {}

    def week_key(dt: datetime) -> str:
        day = dt.astimezone(timezone.utc).date()
        return (day - timedelta(days=day.weekday())).isoformat()

    for event in event_rows:
        data = _event_payload(event)
        key = week_key(event.created_at)
        if event.source == "github" and event.event_type.split(".", 1)[0] in {"deployment", "deployment_status"}:
            deployments[key] += 1
        elif event.source == "jira":
            issue_key = data.get("issue_key")
            if issue_key:
                last_jira_state[issue_key] = (event.created_at, data)
            if str(data.get("issue_type", "")).lower() == "bug":
                if "created" in event.event_type:
                    bugs_opened[key] += 1
                if str(data.get("status", "")).lower() in {"done", "closed", "resolved"}:
                    bugs_resolved[key] += 1
        elif event.source in {"prometheus", "grafana"}:
            for alert in data.get("alerts", []):
                starts, ends = alert.get("starts_at"), alert.get("ends_at")
                if starts and ends:
                    try:
                        began = datetime.fromisoformat(starts.replace("Z", "+00:00"))
                        ended = datetime.fromisoformat(ends.replace("Z", "+00:00"))
                        minutes = max(0.0, (ended - began).total_seconds() / 60)
                        mttr_sum[key] += minutes
                        mttr_count[key] += 1
                    except (ValueError, TypeError):
                        continue

    for completed_at, data in last_jira_state.values():
        if str(data.get("status", "")).lower() in {"done", "closed", "resolved"}:
            try:
                velocity[week_key(completed_at)] += float(data.get("story_points") or 0)
            except (ValueError, TypeError):
                continue

    lead_time_sum = defaultdict(float)
    lead_time_count = defaultdict(int)
    for pr in prs:
        merged = pr.merged_at
        if merged:
            key = week_key(merged)
            lead_time_sum[key] += max(0.0, (merged - pr.created_at).total_seconds() / 3600)
            lead_time_count[key] += 1

    return AnalyticsTimeSeriesResponse(
        timeframe=timeframe,
        velocity_trend=[{"date": day, "story_points": round(value, 1)} for day, value in sorted(velocity.items())],
        deployment_frequency_trend=[{"date": day, "deployments": count} for day, count in sorted(deployments.items())],
        mttr_trend=[{"date": day, "mttr_minutes": round(mttr_sum[day] / mttr_count[day], 1)}
                    for day in sorted(mttr_count)],
        lead_time_trend=[{"date": day, "lead_time_hours": round(lead_time_sum[day] / lead_time_count[day], 2)}
                         for day in sorted(lead_time_count)],
        bug_trends=[{"date": day, "opened": bugs_opened[day], "resolved": bugs_resolved[day]}
                    for day in sorted(set(bugs_opened) | set(bugs_resolved))],
        engineering_score_trend=[],
    )


@router.get("/trends", response_model=AnalyticsTimeSeriesResponse, status_code=status.HTTP_200_OK)
async def get_analytics_trends(
    timeframe: str = Query("30d", enum=["30d", "90d", "1y"]),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await _build_trends(session, current_user.org_id, timeframe)


@router.get("/export/csv", status_code=status.HTTP_200_OK)
async def export_analytics_csv(
    timeframe: str = Query("30d", enum=["30d", "90d", "1y"]),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    trends = await _build_trends(session, current_user.org_id, timeframe)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Story Points Completed", "Deployments", "MTTR (minutes)",
                     "Lead Time (hours)", "Bugs Opened", "Bugs Resolved"])
    rows: dict[str, dict[str, Any]] = defaultdict(dict)
    for entry in trends.velocity_trend:
        rows[entry["date"]]["story_points"] = entry["story_points"]
    for entry in trends.deployment_frequency_trend:
        rows[entry["date"]]["deployments"] = entry["deployments"]
    for entry in trends.mttr_trend:
        rows[entry["date"]]["mttr"] = entry["mttr_minutes"]
    for entry in trends.lead_time_trend:
        rows[entry["date"]]["lead_time"] = entry["lead_time_hours"]
    for entry in trends.bug_trends:
        rows[entry["date"]]["opened"] = entry["opened"]
        rows[entry["date"]]["resolved"] = entry["resolved"]
    for day, values in sorted(rows.items()):
        writer.writerow([day, values.get("story_points", ""), values.get("deployments", ""),
                         values.get("mttr", ""), values.get("lead_time", ""),
                         values.get("opened", ""), values.get("resolved", "")])
    output.seek(0)
    headers = {"Content-Disposition": f"attachment; filename=engineering_analytics_{timeframe}.csv"}
    return StreamingResponse(io.BytesIO(output.getvalue().encode()), media_type="text/csv", headers=headers)


def _pdf_report(timeframe: str, row_count: int) -> bytes:
    text = f"Engineering Analytics Report - {timeframe}; data points: {row_count}"
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 14 Tf 50 760 Td ({escaped}) Tj ET".encode("latin-1", errors="replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    result = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(result))
        result.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref_offset = len(result)
    result.extend(f"xref\n0 {len(offsets)}\n".encode())
    result.extend(b"0000000000 65535 f \\n")
    for offset in offsets[1:]:
        result.extend(f"{offset:010d} 00000 n \\n".encode())
    result.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode())
    return bytes(result)


@router.get("/export/pdf", status_code=status.HTTP_200_OK)
async def export_analytics_pdf(
    timeframe: str = Query("30d", enum=["30d", "90d", "1y"]),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    trends = await _build_trends(session, current_user.org_id, timeframe)
    row_count = sum(len(items) for items in (
        trends.velocity_trend, trends.deployment_frequency_trend, trends.mttr_trend,
        trends.lead_time_trend, trends.bug_trends,
    ))
    headers = {"Content-Disposition": f"attachment; filename=executive_analytics_{timeframe}.pdf"}
    return Response(content=_pdf_report(timeframe, row_count), media_type="application/pdf", headers=headers)
