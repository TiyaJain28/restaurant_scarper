"""
exporter.py
Exports collected restaurant data to Excel with exactly two sheets:
  Sheet 1: Menu Sheet  (Shop Name | Shop Code | Name | Description | Price)
  Sheet 2: External Shop Links Sheet  (Shop Name | Shop Code | Ubareats Links | Doordash Links)
Matches the provided reference template exactly.
"""

import logging
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

log = logging.getLogger(__name__)

# ── Exact column names from the template ──────────────────────────────────────
MENU_COLUMNS = ["Shop Name", "Shop Code", "Name", "Description", "Price"]
LINKS_COLUMNS = ["Shop Name", "Shop Code", "Ubareats Links", "Doordash Links"]


def _header_style(cell, bg: str = "2D3748"):
    cell.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
    cell.font = Font(color="FFFFFF", bold=True, size=11)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = _thin_border()


def _thin_border():
    s = Side(style="thin")
    return Border(left=s, right=s, top=s, bottom=s)


def _data_style(cell, even_row: bool = False):
    if even_row:
        cell.fill = PatternFill(start_color="F7FAFC", end_color="F7FAFC", fill_type="solid")
    cell.alignment = Alignment(vertical="top", wrap_text=True)
    cell.border = _thin_border()


def _write_sheet(ws, columns: list, rows: list[dict], col_widths: list):
    """Generic sheet writer."""
    # Headers
    for col_idx, col_name in enumerate(columns, 1):
        _header_style(ws.cell(row=1, column=col_idx, value=col_name))
    ws.row_dimensions[1].height = 28

    # Data
    for row_idx, row_data in enumerate(rows, 2):
        even = row_idx % 2 == 0
        for col_idx, col_name in enumerate(columns, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=row_data.get(col_name, ""))
            _data_style(cell, even)
        ws.row_dimensions[row_idx].height = 40

    # Column widths
    for col_idx, width in enumerate(col_widths, 1):
        ws.column_dimensions[
            ws.cell(row=1, column=col_idx).column_letter
        ].width = width

    ws.freeze_panes = "A2"


def export(
    menu_rows: list[dict],
    links_rows: list[dict],
    missing_rows: list[dict],
    output_path: str = "output/restaurant_data.xlsx",
):
    """
    Write the final Excel file with 3 sheets:
      1. Menu Sheet
      2. External Shop Links Sheet
      3. Missing Data Report
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()

    # ── Sheet 1: Menu ─────────────────────────────────────────────────────────
    ws_menu = wb.active
    ws_menu.title = "Menu Sheet"
    _write_sheet(
        ws_menu,
        MENU_COLUMNS,
        menu_rows,
        col_widths=[30, 36, 30, 50, 10],
    )
    log.info(f"Menu sheet: {len(menu_rows)} rows")

    # ── Sheet 2: Links ────────────────────────────────────────────────────────
    ws_links = wb.create_sheet("External Shop Links Sheet")
    _write_sheet(
        ws_links,
        LINKS_COLUMNS,
        links_rows,
        col_widths=[30, 36, 55, 55],
    )
    log.info(f"Links sheet: {len(links_rows)} rows")

    # ── Sheet 3: Missing Data Report ──────────────────────────────────────────
    ws_missing = wb.create_sheet("Missing Data Report")
    missing_cols = ["Shop Name", "Shop Code", "Place ID", "Failure Reason"]
    _write_sheet(
        ws_missing,
        missing_cols,
        missing_rows,
        col_widths=[30, 36, 36, 60],
    )
    log.info(f"Missing report: {len(missing_rows)} rows")

    wb.save(output_path)
    log.info(f"Saved: {output_path}")
    print(f"Excel exported: {output_path}")
    return output_path