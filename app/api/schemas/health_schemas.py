from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class ContributorSummary(BaseModel):
    name: str
    email: str
    commits_count: int
    prs_merged: int
    impact_score: float


class EngineeringEventSummary(BaseModel):
    event_id: str
    source: str
    event_type: str
    timestamp: str
    summary: str


class EngineeringHealthResponse(BaseModel):
    engineering_score: Optional[float] = Field(None, description="Not available until source metrics are configured")
    deployment_success_rate: Optional[float] = None
    sprint_health_score: Optional[float] = None
    incident_risk_score: Optional[float] = None
    technical_debt_score: Optional[float] = None
    cloud_cost_monthly: Optional[float] = None
    cloud_cost_change_percent: Optional[float] = None
    top_contributors: List[ContributorSummary]
    recent_events: List[EngineeringEventSummary]
