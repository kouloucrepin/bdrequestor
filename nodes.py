"""
nodes.py — Nœuds du graphe LangGraph.

Chaque nœud est instancié via `build_nodes(db, llm_sql, sql_tools)`
pour éviter tout état global.
"""
import json
import re
from datetime import datetime

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from database import DB
from excel_writer import write_excel


# ── Prompts ──────────────────────────────────────────────────────────────────

def make_prompts(schema: str) -> tuple[str, str]:
    prompt_sql = (
        "Assistant SQL concis. BDD SQLite3. Français. Pro.\n"
        f"SCHEMA:\n{schema}\n"
        "COMMENTAIRE: Tu es un analyste expert du domaine\n"
        "REGLES: SELECT uniquement. Requêtes optimisées. Commente brièvement les résultats.\n"
        "- Signaler les outliers, anomalies ou points d'attention.\n"
        "À la fin de chaque réponse, ajoute toujours une ligne : 'Tables utilisées : table1, table2, ...'\n"
        "Si question floue: consulte get_schema ou sample_data. Comprends l'intention malgré les fautes."
    )
    prompt_excel = (
        "Tu dois générer les requêtes SQL nécessaires pour un export Excel. BDD SQLite3.\n"
        f"SCHEMA:\n{schema}\n"
        "INSTRUCTIONS:\n"
        "- L'utilisateur veut un fichier Excel. Génère UNIQUEMENT les requêtes SQL pour récupérer les données.\n"
        "- Utilise execute_sql pour CHAQUE feuille/ensemble de données demandé.\n"
        "- Réponds avec un bref commentaire sur les données extraites.\n"
        "- Après avoir extrait les données, rédige un commentaire expert structuré avec :\n"
        "  * Les points d'attention (anomalies, valeurs faibles, écarts importants)\n"
        "  * 1-2 recommandations concrètes si necessaire \n"
        "- À la fin ajoute toujours : 'Tables utilisées : table1, table2, ...'\n"
        "- NE parle PAS de création de fichier, Python s'en charge automatiquement."
    )
    return prompt_sql, prompt_excel


# ── Factory ───────────────────────────────────────────────────────────────────

def build_nodes(db: DB, llm_sql, sql_tools: list):
    """Retourne un dict {nom_nœud: callable} lié à l'instance db."""

    schema       = db.schema_compact()
    PROMPT_SQL, PROMPT_EXCEL = make_prompts(schema)

    # Imports locaux pour ne pas polluer le namespace du module
    from langgraph.prebuilt import ToolNode
    tool_node = ToolNode(sql_tools)

    # Récupère l'outil get_schema pour le nœud schema
    get_schema_tool = next(t for t in sql_tools if t.name == "get_schema")

    # ── Nœuds ────────────────────────────────────────────────────────────────

    def classify(state):
        """Classification locale (0 token)."""
        msg      = state["messages"][-1].content.lower()
        excel_kw  = ["excel", "classeur", "xlsx", "export", "feuille", "rapport", "exporter", "fichier"]
        schema_kw = ["schéma", "schema", "structure", "tables", "colonnes", "relation", "modèle de données"]

        if any(k in msg for k in excel_kw):
            qt = "excel"
        elif any(k in msg for k in schema_kw):
            qt = "schema"
        else:
            qt = "sql"

        fn_match = re.search(r"[\w-]+\.xlsx", msg)
        fn       = fn_match.group() if fn_match else ""
        
        return {
            **state,
            "query_type":      qt,
            "iteration_count": 0,
            "collected_data":  {},
            "excel_sheets":    {},
            "excel_filename":  fn,
            "file_path":       "",
        }

    def sql_agent(state):
        msgs = [SystemMessage(content=PROMPT_SQL)] + state["messages"]
        resp = llm_sql.invoke(msgs)
        return {**state, "messages": [resp], "iteration_count": state["iteration_count"] + 1}

    def excel_agent(state):
        msgs = [SystemMessage(content=PROMPT_EXCEL)] + state["messages"]
        resp = llm_sql.invoke(msgs)
        return {**state, "messages": [resp], "iteration_count": state["iteration_count"] + 1}

    def schema_agent(state):
        schema_full = get_schema_tool.invoke({})
        msgs = [SystemMessage(content=PROMPT_SQL)] + state["messages"]
        msgs.append(HumanMessage(content=f"Voici le schéma, présente-le clairement:\n{schema_full}"))
        resp = llm_sql.invoke(msgs)
        return {**state, "messages": [resp], "iteration_count": state["iteration_count"] + 1}

    def collect_tool_results(state):
        collected = dict(state.get("collected_data", {}))

        # 1. Construire un mapping tool_call_id → query SQL
        id_to_query = {}
        for m in state["messages"]:
            if hasattr(m, "tool_calls"):
                for tc in (m.tool_calls or []):
                    if tc["name"] == "execute_sql":
                        id_to_query[tc["id"]] = tc["args"]["query"]

        # 2. Pour chaque ToolMessage, rejouer le BON SQL via son tool_call_id
        seen = set()

        for msg in state["messages"]:
            if isinstance(msg, ToolMessage) and msg.content and msg.tool_call_id not in seen:
                try:
                    parsed = json.loads(msg.content)
                    if isinstance(parsed, dict) and "total" in parsed:
                        query = id_to_query.get(msg.tool_call_id)
                        if query:
                            label = f"resultat_{len(collected) + 1}"
                            full  = db.query(query)
                            collected[label] = full
                            seen.add(msg.tool_call_id)
                except (json.JSONDecodeError, TypeError):
                    pass

        return {**state, "collected_data": collected}

    def excel_export(state):
        """Construit le fichier Excel à partir des données collectées (0 token)."""
        collected = state.get("collected_data", {})
        if not collected:
            return state

        question  = state["messages"][0].content if state["messages"] else ""
        data_keys = list(collected.keys())

        sheet_names = re.findall(r"""['"]([^'"]+)['"]""", question)
        ordinal_map = {
            "première": 0, "premiere": 0, "premier": 0, "1ère": 0, "1ere": 0,
            "seconde": 1, "deuxième": 1, "deuxieme": 1, "2ème": 1, "2eme": 1,
            "troisième": 2, "troisieme": 2, "3ème": 2, "3eme": 2,
            "quatrième": 3, "quatrieme": 3, "4ème": 3, "4eme": 3,
        }

        sheets = {}
        if sheet_names and len(sheet_names) >= len(data_keys):
            for i, key in enumerate(data_keys):
                name         = sheet_names[i] if i < len(sheet_names) else f"Feuille_{i+1}"
                sheets[name] = {"data": collected[key], "title": name}
        else:
            for i, (key, data) in enumerate(collected.items()):
                name         = key.replace("resultat_", "Données_")
                sheets[name] = {"data": data, "title": name}

        fn       = state.get("excel_filename") or f"export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        filepath = write_excel(sheets, fn)

        return {**state, "excel_sheets": sheets, "file_path": filepath}

    return {
        "classify":            classify,
        "sql_agent":           sql_agent,
        "excel_agent":         excel_agent,
        "schema_agent":        schema_agent,
        "tools":               tool_node,
        "collect":             collect_tool_results,
        "excel_export":        excel_export,
    }
