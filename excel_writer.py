"""
excel_writer.py — Génération de fichiers Excel (100 % Python, 0 token LLM).
"""
import os
from datetime import datetime

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from config import EXCEL_DIR


def write_excel(sheets_data: dict, filename: str = None) -> str:
    """Crée un classeur Excel avec plusieurs feuilles stylisées.

    Args:
        sheets_data: {nom_feuille: {"data": list[dict], "title": str (optionnel)}}
        filename:    Nom du fichier (auto-généré si None).

    Returns:
        Chemin absolu du fichier créé.
    """
    if not filename:
        filename = f"export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    if not filename.endswith(".xlsx"):
        filename += ".xlsx"

    wb = openpyxl.Workbook()
    wb.remove(wb.active)          # supprimer la feuille vide par défaut

    hfont = Font(bold=True, color="FFFFFF", size=11)
    hfill = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
    bord  = Border(*(Side(style="thin") for _ in range(4)))

    for sheet_name, info in sheets_data.items():
        data  = info.get("data", [])
        title = info.get("title", "")
        ws    = wb.create_sheet(title=sheet_name[:31])   # limite Excel : 31 chars

        row = 1
        if title:
            c = ws.cell(row=1, column=1, value=title)
            c.font = Font(bold=True, size=13, color="2F5496")
            if data:
                ws.merge_cells(
                    start_row=1, start_column=1,
                    end_row=1,   end_column=max(len(data[0]), 1),
                )
            row = 3

        if not data:
            ws.cell(row=row, column=1, value="Aucune donnée")
            continue

        headers = list(data[0].keys())
        for ci, h in enumerate(headers, 1):
            c = ws.cell(row=row, column=ci, value=h)
            c.font, c.fill, c.alignment, c.border = hfont, hfill, Alignment(horizontal="center"), bord

        for ri, d in enumerate(data, row + 1):
            for ci, h in enumerate(headers, 1):
                c = ws.cell(row=ri, column=ci, value=d.get(h, ""))
                c.border = bord

        for ci, h in enumerate(headers, 1):
            mx = max(len(str(h)), *(len(str(d.get(h, ""))) for d in data[:100]))
            ws.column_dimensions[get_column_letter(ci)].width = min(mx + 3, 45)

    filepath = os.path.join(EXCEL_DIR, filename)
    wb.save(filepath)
    return filepath
