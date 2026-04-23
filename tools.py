"""
tools.py — Outils LangChain exposés au LLM.

Les outils sont créés via une factory `build_tools(db)` pour rester
indépendants de tout singleton global.
"""
import json

from langchain_core.tools import tool

from database import DB


def build_tools(db: DB):
    """Retourne la liste des outils LLM liés à l'instance `db` fournie."""

    @tool
    def execute_sql(query: str) -> str:
        """Exécute une requête SQL SELECT.
        Args:
            query: Requête SQL SELECT uniquement.
        """
        if any(
            query.strip().upper().startswith(k)
            for k in ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "CREATE", "TRUNCATE"]
        ):
            return "ERREUR: SELECT uniquement."
        try:
            res = db.query(query)
            if not res:
                return "Aucun résultat."
            # Résumé pour le LLM (économie tokens) — les données complètes
            # sont capturées par le nœud collect_tool_results.
            return json.dumps({"total": len(res), "apercu": res[:5]}, ensure_ascii=False, default=str)
        except Exception as e:
            return f"ERREUR SQL: {e}"

    @tool
    def get_schema() -> str:
        """Affiche le schéma détaillé de la base de données."""
        try:
            out = []
            for n in db.table_names():
                cols = db.query(f"PRAGMA table_info('{n}')")
                cnt  = db.query(f'SELECT COUNT(*) as c FROM "{n}"')[0]["c"]
                fks  = db.query(f"PRAGMA foreign_key_list('{n}')")
                out.append(f"\n{n} ({cnt} lignes)")
                for c in cols:
                    pk = " [PK]" if c["pk"] else ""
                    out.append(f"  {c['name']}: {c['type']}{pk}")
                for f in fks:
                    out.append(f"  FK: {f['from']}->{f['table']}.{f['to']}")
            return "\n".join(out)
        except Exception as e:
            return f"ERREUR: {e}"

    @tool
    def sample_data(table_name: str, limit: int = 3) -> str:
        """Retourne un échantillon de données d'une table.
        Args:
            table_name: Nom de la table.
            limit:      Nombre de lignes (défaut 3).
        """
        try:
            res = db.query(f'SELECT * FROM "{table_name}" LIMIT {limit}')
            return json.dumps(res, ensure_ascii=False, default=str) if res else "Vide."
        except Exception as e:
            return f"ERREUR: {e}"

    return [execute_sql, get_schema, sample_data]
