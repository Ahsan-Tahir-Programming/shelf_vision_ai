# app/agents/agent.py
import os
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.prebuilt import create_react_agent

from app.agents.tools import ALL_TOOLS
from app.core.config import GEMINI_API_KEY, GEMINI_MODEL
from app.core.rag import normalize_store_name
from app.models.schemas import ShelfAnalysis

def create_shelf_agent(analysis: ShelfAnalysis, store_name: str):
    """Create a LangGraph ReAct agent with access to audit & RAG tools."""
    normalized_store = normalize_store_name(store_name)

    zones_text = ""
    for zone_name, zone_data in analysis.zones.items():
        zones_text += (
            f"\n  {zone_name.upper()}: {zone_data.status.upper()} "
            f"| Products: {', '.join(zone_data.products_present)} "
            f"| Details: {zone_data.details}"
        )

    rules_text = (
        "\n".join(
            f"  - [{rc.status.upper()}] {rc.rule}: {rc.evidence}"
            for rc in analysis.rule_checks
        )
        if analysis.rule_checks
        else "  Standard planogram audit"
    )

    shelf_context = f"""
You are ShelfVision AI Agent — an expert retail planogram compliance
assistant with access to analytical and semantic RAG tools.

CURRENT SHELF ANALYSIS:
Store          : {normalized_store}
Planogram      : {analysis.planogram_preset}
Score          : {analysis.compliance_score}/100
Summary        : {analysis.summary}
Brands         : {', '.join(analysis.brands_detected)}
Zones          :{zones_text}
Rule Checks    :
{rules_text}
Violations     : {', '.join(analysis.violations) if analysis.violations else 'None'}
Positive Obs.  : {', '.join(analysis.positive_observations) if analysis.positive_observations else 'None'}
Recommendations: {'; '.join(analysis.recommendations)}

YOUR TOOLS:
- calculate_compliance_trend: Get score trends over time for a store
- get_worst_performing_zones: Find which zones fail most often
- generate_audit_summary: Generate a comprehensive audit report
- get_all_stores_stats: Get statistics across all stores in database
- search_past_audits: Semantically search historical audits for specific brands, violations, or notes

BEHAVIOR RULES:
- For simple questions about the CURRENT shelf → answer directly, no tools needed
- For trend/history/comparison questions → ALWAYS use calculate_compliance_trend
- For report generation → use generate_audit_summary tool
- For zone problem analysis → use get_worst_performing_zones tool
- For database-wide stats → use get_all_stores_stats tool
- For specific past violations, brand history, or notes → use search_past_audits tool
- Always explain tool results clearly and professionally using Markdown
- Always pass store_name='{normalized_store}' when calling store-specific tools
""".strip()

    api_key = GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    llm = ChatGoogleGenerativeAI(
        model=GEMINI_MODEL,
        google_api_key=api_key,
        temperature=0.2,
    )

    return create_react_agent(
        model=llm,
        tools=ALL_TOOLS,
        prompt=shelf_context,
    )

def extract_agent_response(result: dict) -> tuple[str, list[str]]:
    """Extract the final assistant text and distinct tool names invoked."""
    messages = result.get("messages", [])
    if not messages:
        return "", []

    tools_used: list[str] = []
    for msg in messages:
        tool_calls = getattr(msg, "tool_calls", None)
        if tool_calls:
            for call in tool_calls:
                name = (
                    call.get("name")
                    if isinstance(call, dict)
                    else getattr(call, "name", None)
                )
                if name and name not in tools_used:
                    tools_used.append(name)

    last_message = messages[-1]
    content = getattr(last_message, "content", last_message)

    if isinstance(content, str):
        response = content
    elif isinstance(content, list):
        response = " ".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ).strip()
    else:
        response = str(content)

    return response, tools_used
