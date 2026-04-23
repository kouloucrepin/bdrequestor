"""
agent.py — Interface publique de l'agent SQL.

Usage rapide
------------
    from agent import ask, chat

    # Utilise DB_PATH défini dans .env (ou "db.sqlite3" par défaut)
    ask("liste les 10 premiers apprenants")

    # Spécifier le chemin de la BD explicitement
    ask("répartition par prestataire", db_path="/data/mon_projet.sqlite3")

    # Export Excel
    ask("exporte les apprenants en Excel", db_path="./prod.db")

    # Mode interactif
    chat(db_path="./prod.db")
"""
from langchain_core.messages import AIMessage, HumanMessage

from config import DB_PATH
from database import DB
from graph import build_graph, AgentState


# Cache des graphes compilés par chemin BD (évite de recompiler à chaque appel)
_graph_cache: dict = {}


def _get_graph(db_path: str):
    if db_path not in _graph_cache:
        db = DB(db_path)
        _graph_cache[db_path] = build_graph(db)
    return _graph_cache[db_path]


def ask(question: str, verbose: bool = False, db_path: str = None) -> dict:
    """Interroge l'agent SQL.

    Args:
        question: Question en langage naturel (français, fautes tolérées).
        verbose:  Affiche la trace complète des messages si True.
        db_path:  Chemin vers la base SQLite. Si None, utilise DB_PATH du .env.

    Returns:
        {
            "question":     str,
            "commentaire":  str,
            "sql_utilise":  list[str],
            "donnees":      dict,        # {label: list[dict]} — données complètes
            "nb_resultats": int,
            "fichier":      str | None,  # chemin Excel si branche excel
            "branche":      str,         # "sql" | "schema" | "excel"
        }
    """
    show_sql = question.strip().startswith("/sql")
    if show_sql:
        question = question[4:].strip()
        
        
    resolved_path = db_path or DB_PATH
    graph         = _get_graph(resolved_path)

    initial: AgentState = {
        "messages":        [HumanMessage(content=question)],
        "query_type":      "",
        "iteration_count": 0,
        "collected_data":  {},
        "excel_sheets":    {},
        "excel_filename":  "",
        "file_path":       "",
    }
    

    result = graph.invoke(initial)

    # ── Extraction des résultats ──────────────────────────────────────────────
    sql_list = [
        tc["args"].get("query", "")
        for msg in result["messages"]
        if hasattr(msg, "tool_calls")
        for tc in (msg.tool_calls or [])
        if tc["name"] == "execute_sql"
    ]

    commentaire = ""
    for msg in reversed(result["messages"]):
        if isinstance(msg, AIMessage) and msg.content and not getattr(msg, "tool_calls", None):
            commentaire = msg.content
            break

    donnees = result.get("collected_data", {})
    nb      = sum(len(v) for v in donnees.values())
    fichier = result.get("file_path") or None
    branche = result.get("query_type", "sql")
    
    if show_sql and sql_list:
        sql_block = "\n\n---\n**SQL utilisé :**\n" + "\n\n".join(f"```sql\n{s}\n```" for s in sql_list)
        commentaire += sql_block
        
        

    output = {
        "question":     question,
        "commentaire":  commentaire,
        "sql_utilise":  sql_list,
        "donnees":      donnees,
        "nb_resultats": nb,
        "fichier":      fichier,
        "branche":      branche,
    }
    
    

    # ── Affichage console ─────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"  BD       : {resolved_path}")
    print(f"  Question : {question}")
    print(f"  Branche  : {branche}")
    if sql_list:
        print(f"  SQL ({len(sql_list)}):")
        for i, s in enumerate(sql_list, 1):
            print(f"    [{i}] {s}")
    print(f"  Résultats: {nb} ligne(s)")
    if fichier:
        print(f"  Fichier  : {fichier}")
    # Extraire les tables depuis les requêtes SQL
    import re
    tables = set()
    for s in sql_list:
        tables.update(re.findall(r'(?:FROM|JOIN)\s+"?(\w+)"?', s, re.IGNORECASE))
    if tables:
        print(f"  Tables   : {', '.join(sorted(tables))}")
    
    print(f"{'─'*60}")
    print(f"  Commentaire:\n  {commentaire}")
    print(f"{'='*60}")

    if verbose:
        print("\n--- Trace ---")
        for msg in result["messages"]:
            role = type(msg).__name__
            c    = str(msg.content)[:200] if msg.content else ""
            print(f"  [{role}] {c}")
        print("--- Fin ---")

    return output


def chat(db_path: str = None):
    """Mode conversationnel interactif.

    Args:
        db_path: Chemin vers la base SQLite (utilise DB_PATH du .env si None).
    """
    resolved_path = db_path or DB_PATH
    print(f"Agent SQL — BD: {resolved_path}")
    print("Tapez 'quit' pour quitter, préfixez 'verbose ' pour la trace détaillée.")
    while True:
        try:
            q = input("\nVous: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q or q.lower() in ("quit", "exit", "q"):
            break
        v = q.lower().startswith("verbose ")
        if v:
            q = q[8:]
        ask(q, verbose=v, db_path=resolved_path)
