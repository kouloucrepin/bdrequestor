"""
graph.py — Construction du graphe LangGraph.
"""
from typing import Annotated
from typing_extensions import TypedDict

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

from config import MODEL
from database import DB
from tools import build_tools
from nodes import build_nodes


# ── État ──────────────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    messages:        Annotated[list, add_messages]
    query_type:      str
    iteration_count: int
    collected_data:  dict
    excel_sheets:    dict
    excel_filename:  str
    file_path:       str


# ── Conditions ────────────────────────────────────────────────────────────────

def _route(state):
    qt = state.get("query_type", "sql")
    return {"schema": "schema_agent", "excel": "excel_agent"}.get(qt, "sql_agent")

def _should_continue(state):
    if state.get("iteration_count", 0) > 10:
        return "end"
    last = state["messages"][-1]
    return "tools" if (hasattr(last, "tool_calls") and last.tool_calls) else "end"

def _after_tools(state):
    qt = state.get("query_type", "sql")
    return {"excel": "excel_agent"}.get(qt, "sql_agent")

def _should_continue_excel(state):
    if state.get("iteration_count", 0) > 10:
        return "export"
    last = state["messages"][-1]
    return "tools" if (hasattr(last, "tool_calls") and last.tool_calls) else "export"


# ── Factory principale ────────────────────────────────────────────────────────

def build_graph(db: DB):
    """Compile et retourne le graphe LangGraph lié à l'instance `db`."""

    sql_tools = build_tools(db)
    llm       = ChatAnthropic(model=MODEL, temperature=0, max_tokens=1024)
    llm_sql   = llm.bind_tools(sql_tools)

    nodes = build_nodes(db, llm_sql, sql_tools)

    wf = StateGraph(AgentState)

    for name, fn in nodes.items():
        wf.add_node(name, fn)

    wf.set_entry_point("classify")

    wf.add_conditional_edges("classify", _route, {
        "sql_agent":    "sql_agent",
        "schema_agent": "schema_agent",
        "excel_agent":  "excel_agent",
    })

    wf.add_conditional_edges("sql_agent",    _should_continue,       {"tools": "tools", "end": END})
    wf.add_conditional_edges("schema_agent", _should_continue,       {"tools": "tools", "end": END})
    wf.add_conditional_edges("excel_agent",  _should_continue_excel, {"tools": "tools", "export": "excel_export"})

    wf.add_edge("tools", "collect")
    wf.add_conditional_edges("collect", _after_tools, {
        "sql_agent":   "sql_agent",
        "excel_agent": "excel_agent",
    })

    wf.add_edge("excel_export", END)

    return wf.compile()
