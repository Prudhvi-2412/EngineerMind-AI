"""Validation schemas for structured model output; never trust LLM JSON directly."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
import json

def validate_output(content: str, model: type[BaseModel]) -> dict:
    content = content.strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return model.model_validate(json.loads(content)).model_dump()

class SprintOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sprint_success_percentage: float = Field(ge=0, le=100)
    delay_probability: float = Field(ge=0, le=100)
    reasons: list[str] = Field(max_length=20)
    recommendations: list[str] = Field(max_length=20)

class IncidentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    predicted_incident_risk: float = Field(ge=0, le=100)
    predicted_incident_level: Literal["NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
    root_cause_analysis: str = Field(min_length=1, max_length=10000)
    affected_services: list[str] = Field(max_length=100)
    mitigation_steps: list[str] = Field(max_length=30)

class DeveloperOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    burnout_risk_score: float = Field(ge=0, le=100)
    burnout_risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    burnout_indicators: list[str] = Field(max_length=30)
    insights_summary: str = Field(min_length=1, max_length=10000)
    recommendations: list[str] = Field(max_length=30)

class ArchitectureOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tech_debt_score: float = Field(ge=0, le=100)
    architecture_report: str = Field(min_length=1, max_length=20000)
    recommendations: list[str] = Field(max_length=30)
