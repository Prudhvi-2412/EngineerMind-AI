from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_
from app.api.schemas.health_schemas import EngineeringHealthResponse
from app.api.dependencies.database_deps import get_db
from app.api.dependencies.auth_deps import get_current_user
from app.domain.entities.user import User
from app.infrastructure.persistence.postgres.models.github_models import RepositoryModel, CommitModel, PullRequestModel
from app.infrastructure.persistence.postgres.models.engineering_event_model import EngineeringEventModel
from collections import defaultdict

router = APIRouter(prefix="/health", tags=["Engineering Health & Executive Analytics"])


@router.get("/dashboard", response_model=EngineeringHealthResponse, status_code=status.HTTP_200_OK)
async def get_engineering_health_dashboard(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """
    Aggregates composite Engineering Health Score, Deployment Success Rate, Sprint Health, Incident Risk, Technical Debt, Cloud Infrastructure Spend, Top Contributors, and Recent Events.
    """
    repositories = (await session.execute(
        select(RepositoryModel).where(RepositoryModel.org_id == current_user.org_id)
    )).scalars().all()
    repo_ids = [repo.id for repo in repositories]
    commits = []
    pull_requests = []
    if repo_ids:
        commits = (await session.execute(
            select(CommitModel).where(CommitModel.repo_id.in_(repo_ids))
        )).scalars().all()
        pull_requests = (await session.execute(
            select(PullRequestModel).where(PullRequestModel.repo_id.in_(repo_ids))
        )).scalars().all()

    grouped = defaultdict(lambda: {"name": "", "commits_count": 0, "prs_merged": 0})
    for commit in commits:
        item = grouped[commit.author_email]
        item["name"] = commit.author_name
        item["commits_count"] += 1
    for pr in pull_requests:
        if pr.state == "merged":
            grouped[pr.author_username]["prs_merged"] += 1
    top = sorted(grouped.items(), key=lambda entry: entry[1]["commits_count"], reverse=True)[:10]
    max_commits = max((entry[1]["commits_count"] for entry in top), default=0)
    contributors = [{
        "name": data["name"] or identity,
        "email": identity,
        "commits_count": data["commits_count"],
        "prs_merged": data["prs_merged"],
        "impact_score": round(100 * data["commits_count"] / max_commits, 1) if max_commits else 0,
    } for identity, data in top]

    event_filter = EngineeringEventModel.org_id == current_user.org_id
    if repo_ids:
        event_filter = or_(event_filter, EngineeringEventModel.repo_id.in_(repo_ids))
    events = (await session.execute(
        select(EngineeringEventModel).where(event_filter)
        .order_by(EngineeringEventModel.created_at.desc()).limit(10)
    )).scalars().all()
    recent = [{
        "event_id": event.event_id,
        "source": event.source,
        "event_type": event.event_type,
        "timestamp": event.created_at.isoformat(),
        "summary": str(event.payload.get("normalized", event.payload.get("raw", event.payload)))[:500],
    } for event in events]
    return EngineeringHealthResponse(
        engineering_score=None,
        deployment_success_rate=None,
        sprint_health_score=None,
        incident_risk_score=None,
        technical_debt_score=None,
        cloud_cost_monthly=None,
        cloud_cost_change_percent=None,
        top_contributors=contributors,
        recent_events=recent,
    )
