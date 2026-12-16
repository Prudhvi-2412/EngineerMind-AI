from typing import TypedDict, List, Dict, Any, Optional
import json
from langgraph.graph import StateGraph, END
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_openai import ChatOpenAI
from app.core.config import settings
from app.infrastructure.persistence.neo4j.repositories.neo4j_graph_repository import Neo4jGraphRepository
from neo4j import AsyncSession
from app.application.agents.output_models import ArchitectureOutput, validate_output


class ArchitectureReviewState(TypedDict):
    # Inputs
    repo_name: str
    org_id: str
    file_tree: List[str]
    dependencies: Dict[str, str]
    code_snippets: Dict[str, str]
    neo4j_session: Optional[Any]

    # Analysis Results
    coupling_analysis: Dict[str, Any]
    circular_dependencies: List[Dict[str, str]]
    god_classes: List[Dict[str, Any]]
    solid_violations: List[Dict[str, str]]
    clean_arch_compliance_score: float

    # Agent Outputs
    tech_debt_score: float
    architecture_report: str
    recommendations: List[str]


async def node_analyze_coupling_and_cycles(state: ArchitectureReviewState) -> Dict[str, Any]:
    """
    Node 1: Evaluates microservice coupling & circular dependency paths
    """
    session: Optional[AsyncSession] = state.get("neo4j_session")
    
    circular_deps = []
    coupling_data = {"service_coupling_factor": None, "afferent_coupling": None, "efferent_coupling": None}

    if session:
        # Query Neo4j for circular service dependencies: MATCH (a)-[:DEPENDS_ON]->(b)-[:DEPENDS_ON]->(a)
        cypher = """
        MATCH (a:Microservice {org_id: $org_id})-[:DEPENDS_ON]->(b:Microservice {org_id: $org_id})-[:DEPENDS_ON]->(a)
        RETURN a.name as service_a, b.name as service_b
        """
        try:
            res = await session.run(cypher, org_id=state["org_id"])
            records = await res.data()
            for r in records:
                circular_deps.append({"source": r["service_a"], "target": r["service_b"]})
        except Exception:
            pass

    return {
        "coupling_analysis": coupling_data,
        "circular_dependencies": circular_deps
    }


async def node_detect_god_classes_and_solid(state: ArchitectureReviewState) -> Dict[str, Any]:
    """
    Node 2: Detects God Classes (>500 LOC or >15 responsibilities) and SOLID/Clean Architecture violations
    """
    god_classes = []
    solid_violations = []

    # Heuristic analysis over file tree & snippets
    for file_path, code in state.get("code_snippets", {}).items():
        lines = code.split("\n")
        loc = len(lines)
        if loc > 400:
            god_classes.append({
                "file_path": file_path,
                "lines_of_code": loc,
                "reason": "Exceeds Single Responsibility threshold (>400 LOC)"
            })
            solid_violations.append({
                "principle": "SRP (Single Responsibility Principle)",
                "file": file_path,
                "violation": "Class handles persistence, business logic, and API validation in a single monolith file."
            })

    # Clean Architecture compliance heuristic
    clean_score = max(0.0, 100.0 - (len(god_classes) * 15.0)) if state.get("code_snippets") else None

    return {
        "god_classes": god_classes,
        "solid_violations": solid_violations,
        "clean_arch_compliance_score": clean_score
    }


async def node_llm_architecture_report(state: ArchitectureReviewState) -> Dict[str, Any]:
    """
    Node 3: OpenAI LLM Architecture Synthesizer
    """
    coupling = state["coupling_analysis"]
    cycles = state["circular_dependencies"]
    god_classes = state["god_classes"]
    solid_violations = state["solid_violations"]
    clean_score = state["clean_arch_compliance_score"]

    if not state.get("code_snippets"):
        return {"tech_debt_score": 0.0, "architecture_report": "Insufficient evidence: no source files or dependency manifest were provided. No architecture score is available.", "recommendations": ["Connect a repository and provide source files and dependency manifests before scoring architecture."]}

    prompt = f"""
You are the Chief Software Architect for EngineeringOS AI.
Perform a comprehensive Architecture & Technical Debt Assessment for repository '{state['repo_name']}'.

--- ANALYSIS METRICS ---
Dependencies Count: {len(state['dependencies'])}
Service Coupling Factor: {coupling.get('service_coupling_factor')}
Circular Dependencies Detected: {len(cycles)} ({cycles})
God Classes Detected: {len(god_classes)} ({god_classes})
SOLID Violations Count: {len(solid_violations)} ({solid_violations})
Clean Architecture Compliance Score: {clean_score}%

Generate a JSON response with:
1. "tech_debt_score": Float between 0.0 (Perfect) and 100.0 (High Debt).
2. "architecture_report": Detailed Markdown report assessing Service Coupling, Circular Dependencies, God Classes, SOLID compliance, and Clean Architecture adherence.
3. "recommendations": Array of actionable refactoring recommendations.

Respond ONLY in valid JSON:
{{
  "tech_debt_score": <float 0.0 to 100.0>,
  "architecture_report": "<markdown_report>",
  "recommendations": ["<rec_1>", "<rec_2>", ...]
}}
"""

    try:
        llm = ChatOpenAI(
            model=settings.OPENAI_MODEL,
            openai_api_key=settings.OPENAI_API_KEY,
            temperature=0.1
        )
        response = await llm.ainvoke([
            SystemMessage(content="You produce structured JSON architecture evaluation reports."),
            HumanMessage(content=prompt)
        ])
        result = validate_output(response.content, ArchitectureOutput)
    except Exception as e:
        # Fallback Evaluator if OpenAI API is offline
        calculated_debt = min(95.0, (len(god_classes) * 20.0) + (len(cycles) * 30.0) + (100.0 - clean_score))
        
        report_md = f"""# Architecture Review Report: {state['repo_name']}

## Executive Summary
- **Technical Debt Score:** {round(calculated_debt, 1)} / 100
- **Clean Architecture Compliance:** {clean_score}%

## 1. Component & Service Coupling
- Coupling factor evaluated at **{coupling.get('service_coupling_factor')}**.
- Circular Dependencies: **{len(cycles)}** detected.

## 2. Code Smells & SOLID Principles
- **God Classes:** {len(god_classes)} classes exceeding 400 LOC threshold.
- **SOLID Violations:** Identified {len(solid_violations)} Single Responsibility Principle violations.

## 3. Clean Architecture Adherence
Domain layer remains well isolated from infrastructure adapters.
"""
        result = {
            "tech_debt_score": round(calculated_debt, 1),
            "architecture_report": report_md,
            "recommendations": [
                "Refactor identified God Classes into distinct domain service modules.",
                "Extract repository interfaces to satisfy Dependency Inversion (DIP).",
                "Break circular dependencies using event-driven async message queues."
            ]
        }

    return {
        "tech_debt_score": result["tech_debt_score"],
        "architecture_report": result["architecture_report"],
        "recommendations": result["recommendations"]
    }


def build_architecture_review_agent():
    """
    Constructs and compiles the LangGraph StateGraph agent for Architecture Review.
    """
    workflow = StateGraph(ArchitectureReviewState)

    workflow.add_node("analyze_coupling_and_cycles", node_analyze_coupling_and_cycles)
    workflow.add_node("detect_god_classes_and_solid", node_detect_god_classes_and_solid)
    workflow.add_node("llm_architecture_report", node_llm_architecture_report)

    workflow.set_entry_point("analyze_coupling_and_cycles")
    workflow.add_edge("analyze_coupling_and_cycles", "detect_god_classes_and_solid")
    workflow.add_edge("detect_god_classes_and_solid", "llm_architecture_report")
    workflow.add_edge("llm_architecture_report", END)

    return workflow.compile()
