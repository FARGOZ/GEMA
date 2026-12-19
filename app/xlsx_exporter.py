"""Official Excel (.xlsx) exporters for GFPI-F-134 V04 (Planeación Pedagógica)
and Formato Proyecto Formativo 2026 using openpyxl."""

from __future__ import annotations

import io
from datetime import date
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

THIN_SIDE = Side(border_style="thin", color="4B5563")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)

DARK_FILL = PatternFill("solid", fgColor="404040")
SUBHEADER_FILL = PatternFill("solid", fgColor="575757")
GRAY_FILL = PatternFill("solid", fgColor="D9D9D9")

WHITE_BOLD = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
TITLE_BOLD = Font(name="Calibri", size=12, bold=True, color="FFFFFF")
LABEL_BOLD = Font(name="Calibri", size=10, bold=True, color="111827")
BODY_FONT = Font(name="Calibri", size=10, bold=False, color="111827")

CENTER_WRAP = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT_WRAP = Alignment(horizontal="left", vertical="top", wrap_text=True)


def _style_range(ws, cell_range: str, fill=None, font=None, alignment=None, border=CELL_BORDER) -> None:
    for row in ws[cell_range]:
        for cell in row:
            if fill is not None:
                cell.fill = fill
            if font is not None:
                cell.font = font
            if alignment is not None:
                cell.alignment = alignment
            if border is not None:
                cell.border = border


def _build_gfpi_f134_sheet(ws, encabezado: dict[str, Any], filas: list[dict[str, Any]]) -> None:
    """Populate a single GFPI-F-134 V04 sheet with exact 16 columns (A-P)."""
    ws.views.sheetView[0].showGridLines = True

    # Top title banner
    ws.merge_cells("A1:O2")
    ws["A1"] = "PROCESO GESTIÓN DE FORMACIÓN PROFESIONAL INTEGRAL\nFORMATO PLANEACIÓN PEDAGÓGICA"
    _style_range(ws, "A1:O2", fill=SUBHEADER_FILL, font=TITLE_BOLD, alignment=CENTER_WRAP)

    ws["P1"] = "Versión: 04"
    ws["P2"] = "Código:\nGFPI-F-134"
    _style_range(ws, "P1:P2", fill=GRAY_FILL, font=LABEL_BOLD, alignment=CENTER_WRAP)
    ws.row_dimensions[1].height = 22
    ws.row_dimensions[2].height = 26

    # Metadata rows (rows 4..10)
    meta_rows = [
        ("Fecha de Elaboración", encabezado.get("fecha") or date.today().strftime("%d/%m/%Y")),
        ("Denominación del Programa de Formación", encabezado.get("programa") or ""),
        ("Modalidad de Formación", encabezado.get("modalidad") or "PRESENCIAL"),
        ("Código y versión del Programa de Formación", encabezado.get("codigo_programa") or ""),
        ("Nombre del Proyecto Formativo", encabezado.get("nombre_proyecto") or ""),
        ("Código del Proyecto", encabezado.get("codigo_proyecto") or ""),
        ("Equipo de Gestión Curricular / Instructor", encabezado.get("instructor") or ""),
    ]
    for idx, (label, value) in enumerate(meta_rows, start=4):
        ws.merge_cells(f"A{idx}:D{idx}")
        ws.merge_cells(f"E{idx}:P{idx}")
        ws[f"A{idx}"] = label
        ws[f"E{idx}"] = str(value)
        _style_range(ws, f"A{idx}:D{idx}", fill=GRAY_FILL, font=LABEL_BOLD, alignment=LEFT_WRAP)
        _style_range(ws, f"E{idx}:P{idx}", fill=None, font=BODY_FONT, alignment=LEFT_WRAP)
        ws.row_dimensions[idx].height = 21

    # Table headers (rows 12..13 — exact 16 columns A..P of GFPI-F-134 V04)
    r_top, r_sub = 12, 13
    single_merges = [
        ("A", "FASE DE PROYECTO FORMATIVO"),
        ("B", "ACTIVIDAD DE PROYECTO FORMATIVO"),
        ("C", "COMPETENCIA"),
        ("D", "RESULTADOS DE APRENDIZAJE"),
        ("E", "SABERES DE CONCEPTOS Y PRINCIPIOS (CONOCIMIENTO DE SABER)"),
        ("F", "SABERES DE PROCESO (CONOCIMIENTO DE PROCESO)"),
        ("G", "CRITERIOS DE EVALUACIÓN"),
        ("H", "ACTIVIDADES DE APRENDIZAJE A DESARROLLAR"),
        ("K", "DESCRIPCIÓN DE LA EVIDENCIA DE APRENDIZAJE"),
        ("L", "ESTRATEGIAS DIDÁCTICAS ACTIVAS E INSTRUMENTOS"),
        ("P", "OBSERVACIONES"),
    ]
    for col, title in single_merges:
        ws.merge_cells(f"{col}{r_top}:{col}{r_sub}")
        ws[f"{col}{r_top}"] = title

    ws.merge_cells(f"I{r_top}:J{r_top}")
    ws[f"I{r_top}"] = "DURACIÓN ACTIVIDAD DE APRENDIZAJE (HORAS)"
    ws[f"I{r_sub}"] = "HORAS TRABAJO DIRECTO"
    ws[f"J{r_sub}"] = "HORAS TRABAJO INDEPENDIENTE"

    ws.merge_cells(f"M{r_top}:O{r_top}")
    ws[f"M{r_top}"] = "AMBIENTES DE APRENDIZAJE TIPIFICADOS"
    ws[f"M{r_sub}"] = "AMBIENTE"
    ws[f"N{r_sub}"] = "MATERIALES DE FORMACIÓN"
    ws[f"O{r_sub}"] = "INSTRUCTORES RESPONSABLES"

    _style_range(ws, f"A{r_top}:P{r_sub}", fill=DARK_FILL, font=WHITE_BOLD, alignment=CENTER_WRAP)
    ws.row_dimensions[r_top].height = 28
    ws.row_dimensions[r_sub].height = 30

    # Data rows
    cur_row = 14
    for f in filas:
        if not isinstance(f, dict):
            continue
        values = [
            f.get("fase") or "",
            f.get("actividad_proyecto") or "",
            f.get("competencia") or "",
            f.get("rap_literal") or "",
            f.get("saberes_saber") or "",
            f.get("saberes_proceso") or "",
            f.get("criterio_evaluacion_literal") or "",
            f.get("actividad_aprendizaje") or "",
            f.get("horas_directas") or "",
            f.get("horas_independientes") or "",
            f.get("evidencia_descripcion") or f.get("evidencia_tipo") or "",
            f.get("estrategia_didactica") or "",
            f.get("ambiente") or "Ambiente de formación",
            f.get("materiales") or "",
            f.get("instructor_responsable") or encabezado.get("instructor") or "",
            f.get("observaciones") or f.get("cita") or "",
        ]
        for col_idx, val in enumerate(values, start=1):
            c = ws.cell(row=cur_row, column=col_idx, value=str(val))
            c.font = BODY_FONT
            c.alignment = CENTER_WRAP if col_idx in (9, 10) else LEFT_WRAP
            c.border = CELL_BORDER
        ws.row_dimensions[cur_row].height = 95
        cur_row += 1

    # Column widths tuned for readability in Excel
    widths = {
        "A": 15, "B": 28, "C": 28, "D": 30, "E": 38, "F": 32, "G": 32, "H": 38,
        "I": 12, "J": 14, "K": 30, "L": 28, "M": 18, "N": 24, "O": 22, "P": 22,
    }
    for col, w in widths.items():
        ws.column_dimensions[col].width = w


def generate_gfpi_f134_xlsx_bytes(payload: dict[str, Any]) -> bytes:
    """Export GFPI-F-134 V04 (Planeación Pedagógica) into an official Excel .xlsx workbook."""
    wb = Workbook()
    encabezado = payload.get("encabezado") or {}
    filas = payload.get("filas") or []

    # Group rows by phase so sheets match ANALISIS / PLANEACIÓN / EJECUCIÓN / EVALUACIÓN
    grouped: dict[str, list[dict[str, Any]]] = {}
    for f in filas:
        if not isinstance(f, dict):
            continue
        phase = str(f.get("fase") or "PLANEACIÓN").strip().upper()[:28]
        grouped.setdefault(phase, []).append(f)

    if not grouped:
        grouped = {"PLANEACIÓN": []}

    first = True
    for phase_name, phase_rows in grouped.items():
        ws = wb.active if first else wb.create_sheet()
        first = False
        safe_title = "".join(ch for ch in phase_name if ch not in r"[]:*?/\\")[:31] or "PLANEACIÓN"
        ws.title = safe_title
        _build_gfpi_f134_sheet(ws, encabezado, phase_rows)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_proyecto_formativo_xlsx_bytes(payload: dict[str, Any]) -> bytes:
    """Export Formato Proyecto Formativo 2026 (8 official sections) to Excel .xlsx."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Proyecto Formativo"
    ws.views.sheetView[0].showGridLines = True

    info = payload.get("informacion_basica") or {}
    alc = payload.get("alcance") or {}
    inno = payload.get("innovacion") or {}
    prog = payload.get("programa_formacion") or {}
    fases = payload.get("fases_proyecto") or []
    presupuesto = payload.get("presupuesto") or []

    # Header
    ws.merge_cells("A1:H2")
    ws["A1"] = "FORMATO PROYECTO FORMATIVO\nGESTIÓN DE FORMACIÓN PROFESIONAL INTEGRAL"
    _style_range(ws, "A1:H2", fill=SUBHEADER_FILL, font=TITLE_BOLD, alignment=CENTER_WRAP)
    ws.row_dimensions[1].height = 24
    ws.row_dimensions[2].height = 24

    row = 4

    def _sec_title(text: str) -> None:
        nonlocal row
        ws.merge_cells(f"A{row}:H{row}")
        ws[f"A{row}"] = text
        _style_range(ws, f"A{row}:H{row}", fill=DARK_FILL, font=WHITE_BOLD, alignment=LEFT_WRAP)
        ws.row_dimensions[row].height = 22
        row += 1

    def _kv(label: str, val: Any, height: int = 24) -> None:
        nonlocal row
        ws.merge_cells(f"A{row}:B{row}")
        ws.merge_cells(f"C{row}:H{row}")
        ws[f"A{row}"] = label
        ws[f"C{row}"] = str(val or "")
        _style_range(ws, f"A{row}:B{row}", fill=GRAY_FILL, font=LABEL_BOLD, alignment=LEFT_WRAP)
        _style_range(ws, f"C{row}:H{row}", fill=None, font=BODY_FONT, alignment=LEFT_WRAP)
        ws.row_dimensions[row].height = height
        row += 1

    # 1. INFORMACIÓN BÁSICA
    _sec_title("1. INFORMACIÓN BÁSICA DEL PROYECTO")
    _kv("Nombre del proyecto:", info.get("nombre_proyecto"))
    _kv("Regional / Centro de Formación:", f"{info.get('regional', '')} - {info.get('centro_formacion', '')}".strip(" -"))
    _kv("Tiempo estimado de ejecución (meses):", info.get("tiempo_meses"))
    _kv("Palabras clave:", info.get("palabras_clave"))
    _kv("Planteamiento del problema:", info.get("planteamiento_problema"), height=64)
    _kv("Justificación del proyecto:", info.get("justificacion"), height=64)
    _kv("Objetivo general:", info.get("objetivo_general"), height=32)
    objs = info.get("objetivos_especificos") or []
    _kv("Objetivos específicos:", "\n".join(f"• {o}" for o in objs) if isinstance(objs, list) else objs, height=64)

    row += 1
    # 2. ALCANCE
    _sec_title("2. ALCANCE")
    _kv("Beneficiarios del proyecto:", alc.get("beneficiarios"))
    _kv("Impacto Social:", alc.get("impacto_social"), height=40)
    _kv("Impacto Económico:", alc.get("impacto_economico"), height=40)
    _kv("Impacto Ambiental:", alc.get("impacto_ambiental"), height=40)
    _kv("Impacto Tecnológico:", alc.get("impacto_tecnologico"), height=40)
    riesgos = alc.get("riesgos") or []
    _kv("Restricciones o riesgos y alternativas:", "\n".join(f"• {r}" for r in riesgos) if isinstance(riesgos, list) else riesgos, height=54)
    prods = alc.get("productos_por_fase") or []
    _kv("Productos o resultados por fase:", "\n".join(f"{i+1}. {p}" for i, p in enumerate(prods)) if isinstance(prods, list) else prods, height=64)

    row += 1
    # 3 & 4. INNOVACIÓN Y VALORACIÓN
    _sec_title("3. INNOVACIÓN / GESTIÓN TECNOLÓGICA Y AMBIENTE")
    _kv("Descripción del ambiente de aprendizaje requerido:", inno.get("ambiente_requerido"), height=46)
    _kv("No. Instructores / Aprendices sugeridos:", f"Instructores: {inno.get('num_instructores', '')} | Aprendices: {inno.get('num_aprendices', 30)}")

    row += 1
    # 5. PROGRAMA DE FORMACIÓN
    _sec_title("5. PROGRAMA DE FORMACIÓN")
    _kv("Código y Versión del Programa:", f"{prog.get('codigo', '')} - {prog.get('version', '')}".strip(" -"))
    _kv("Nombre del Programa de Formación:", prog.get("nombre"))

    row += 1
    # 7. FASES DEL PROYECTO
    _sec_title("7. FASES DEL PROYECTO FORMATIVO")
    phase_headers = [
        "FASE",
        "ACTIVIDAD DE PROYECTO",
        "DURACIÓN (HORAS)",
        "MODALIDAD",
        "COMPETENCIA",
        "RESULTADO DE APRENDIZAJE (LITERAL)",
        "RECURSOS",
        "CITA PDF",
    ]
    for col_idx, h in enumerate(phase_headers, start=1):
        c = ws.cell(row=row, column=col_idx, value=h)
        c.fill = DARK_FILL
        c.font = WHITE_BOLD
        c.alignment = CENTER_WRAP
        c.border = CELL_BORDER
    ws.row_dimensions[row].height = 28
    row += 1

    for item in fases:
        if not isinstance(item, dict):
            continue
        vals = [
            item.get("fase") or "",
            item.get("actividad_proyecto") or "",
            item.get("duracion_horas") or "",
            item.get("modalidad") or "PRESENCIAL",
            item.get("competencia") or "",
            item.get("rap_literal") or "",
            item.get("recursos") or "",
            item.get("cita") or "",
        ]
        for col_idx, v in enumerate(vals, start=1):
            c = ws.cell(row=row, column=col_idx, value=str(v))
            c.font = BODY_FONT
            c.alignment = CENTER_WRAP if col_idx in (3, 4) else LEFT_WRAP
            c.border = CELL_BORDER
        ws.row_dimensions[row].height = 54
        row += 1

    if presupuesto:
        row += 1
        _sec_title("8. PRESUPUESTO ESTIMADO DEL PROYECTO")
        b_headers = ["Tipo de recurso", "Rubro presupuestal", "Descripción recurso", "Cantidad", "Valor unitario", "Valor total"]
        for col_idx, h in enumerate(b_headers, start=1):
            c = ws.cell(row=row, column=col_idx, value=h)
            c.fill = DARK_FILL
            c.font = WHITE_BOLD
            c.alignment = CENTER_WRAP
            c.border = CELL_BORDER
        ws.row_dimensions[row].height = 24
        row += 1
        start_b = row
        for b in presupuesto:
            if not isinstance(b, dict):
                continue
            qty = float(b.get("cantidad") or 1)
            unit = float(b.get("valor_unitario") or 0)
            ws.cell(row=row, column=1, value=str(b.get("tipo_recurso") or "")).border = CELL_BORDER
            ws.cell(row=row, column=2, value=str(b.get("rubro") or "")).border = CELL_BORDER
            ws.cell(row=row, column=3, value=str(b.get("descripcion") or "")).border = CELL_BORDER
            ws.cell(row=row, column=4, value=qty).border = CELL_BORDER
            c_u = ws.cell(row=row, column=5, value=unit)
            c_u.number_format = '"$" #,##0'
            c_u.border = CELL_BORDER
            c_t = ws.cell(row=row, column=6, value=f"=D{row}*E{row}")
            c_t.number_format = '"$" #,##0'
            c_t.border = CELL_BORDER
            row += 1
        ws.cell(row=row, column=5, value="TOTAL").font = LABEL_BOLD
        c_sum = ws.cell(row=row, column=6, value=f"=SUM(F{start_b}:F{row-1})")
        c_sum.font = LABEL_BOLD
        c_sum.number_format = '"$" #,##0'
        c_sum.border = CELL_BORDER

    widths = [18, 32, 16, 14, 30, 34, 28, 18]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
