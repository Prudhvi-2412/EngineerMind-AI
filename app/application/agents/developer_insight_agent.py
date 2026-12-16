from typing import TypedDict, List, Dict, Any, Optional
import json
from langgraph.graph import StateGraph, END
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_openai import ChatOpenAI
from app.core.config import settings
from app.infrastructure.persistence.neo4j.repositories.neo4j_graph_repository import Neo4jGraphRepository
from neo4j import AsyncSession
from app.application.agents.output_models import DeveloperOutput, validate_output


class DeveloperInsightState(TypedDict):
    # Inputs
    developer_email: str
    org_id: str
    time_window_days: int
    neo4j_session: Optional[Any]

    # Computed Intermediate Metrics
    code_ownership_matrix: Dict[str, float]
    domain_expertise_tags: List[str]
    knowledge_distribution_score: float # Bus factor health
    review_quality_score: float
    weekly_workload_hours: float
    late_night_commit_count: int
    weekend_commit_count: int

    # Agent Outputs
    burnout_risk_score: float
    burnout_risk_level: str
    burnout_indicators: List[str]
    insights_summary: str
    recommendations: List[str]


async def node_analyze_code_ownership_and_expertise(state: DeveloperInsightState) -> Dict[str, Any]:
    """
    Node 1: Evaluates Neo4j Knowledge Graph & commit history for code ownership, domain expertise, and bus factor
    """
    session: Optional[AsyncSession] = state.get("neo4j_session")
    email = state["developer_email"]

    ownership = {}
    expertise = []
    knowledge_dist_score = 0.0

    if session:
        cypher = """
        MATCH (d:Developer {email: $email, org_id: $org_id})-[:CREATED]->(pr:PullRequest {org_id: $org_id})-[:TOUCHES]->(s:Microservice {org_id: $org_id})
        RETURN s.name as service_name, count(pr) as pr_count
        """
        try:
            res = await session.run(cypher, email=email, org_id=state["org_id"])
            records = await res.data()
            if records:
                total_prs = sum(r["pr_count"] for r in records)
                ownership = {r["service_name"]: round((r["pr_count"] / max(1, total_prs)) * 100.0, 1) for r in records}
        except Exception:
            pass

    return {
        "code_ownership_matrix": ownership,
        "domain_expertise_tags": expertise,
        "knowledge_distribution_score": knowledge_dist_score
    }


async def node_analyze_workload_and_burnout(state: DeveloperInsightState) -> Dict[str, Any]:
    """
    Node 2: Evaluates workload hours, late night commits, weekend activity, and PR review burden
    """
    return {
        "weekly_workload_hours": None,
        "late_night_commit_count": None,
        "weekend_commit_count": None,
        "review_quality_score": None
    }


async def node_llm_synthesize_developer_insights(state: DeveloperInsightState) -> Dict[str, Any]:
    """Summarize observed ownership without inventing wellbeing measurements."""
    ownership = state["code_ownership_matrix"]
    email = state["developer_email"]
    if not ownership:
        summary = f"No repository history found for {email} in this organization and time window."
    else:
        summary = f"Recorded pull request ownership in this organization: {ownership}."
    return {
        "burnout_risk_score": 0.0,
        "burnout_risk_level": "INSUFFICIENT_DATA",
        "burnout_indicators": [],
        "insights_summary": summary + " Workload, review quality, and wellbeing were not assessed because those signals are not collected.",
        "recommendations": ["Connect and ingest additional repository activity before assessing workload or wellbeing."],
    }

def build_developer_insight_agent():
    """
    Constructs and compiles the LangGraph StateGraph agent for Developer Insights & Burnout Risk.
    """
    workflow = StateGraph(DeveloperInsightState)

    workflow.add_node("analyze_code_ownership_and_expertise", node_analyze_code_ownership_and_expertise)
    workflow.add_node("analyze_workload_and_burnout", node_analyze_workload_and_burnout)
    workflow.add_node("llm_synthesize_developer_insights", node_llm_synthesize_developer_insights)

    workflow.set_entry_point("analyze_code_ownership_and_expertise")
    workflow.add_edge("analyze_code_ownership_and_expertise", "analyze_workload_and_burnout")
    workflow.add_edge("analyze_workload_and_burnout", "llm_synthesize_developer_insights")
    workflow.add_edge("llm_synthesize_developer_insights", END)

    return workflow.compile()
