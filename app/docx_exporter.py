"""Official GFPI-F-135 V04 (and GFPI-F-134 / Checklist) Word .docx generator."""

from __future__ import annotations

import io
from datetime import date
from typing import Any

from docx import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Cm, Pt, RGBColor


def _set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_table_borders(table, color: str = "4B5563", sz: str = "6") -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _add_label_paragraph(doc: DocxDocument, label: str, value: str, bullet: bool = False) -> None:
    p = doc.add_paragraph(style="List Bullet" if bullet else None)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(3)
    run_lbl = p.add_run(f"{label}: ")
    run_lbl.bold = True
    run_lbl.font.size = Pt(10.5)
    run_val = p.add_run(str(value or ""))
    run_val.font.size = Pt(10.5)


def _add_section_heading(doc: DocxDocument, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(5)
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(11.5)
    run.font.color.rgb = RGBColor(0x11, 0x18, 0x27)


def _add_subsection_heading(doc: DocxDocument, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(9)
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(text)
    run.bold = True
    run.underline = True
    run.font.size = Pt(10.5)


def _style_header_row(row, headers: list[str]) -> None:
    for idx, title in enumerate(headers):
        cell = row.cells[idx]
        _set_cell_bg(cell, "1F2937")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(title)
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)


def _write_activity_block(
    doc: DocxDocument,
    act: dict[str, Any],
    include_eval_fields: bool = False,
) -> None:
    if not isinstance(act, dict):
        return

    ev_name = act.get("nombre_evidencia")
    if ev_name:
        p_ev = doc.add_paragraph()
        p_ev.paragraph_format.space_before = Pt(6)
        p_ev.paragraph_format.space_after = Pt(2)
        r_ev = p_ev.add_run(str(ev_name))
        r_ev.bold = True
        r_ev.underline = True
        r_ev.font.size = Pt(10.5)

    code = act.get("codigo", "")
    title = act.get("titulo", "")
    if code or title:
        p_t = doc.add_paragraph()
        p_t.paragraph_format.space_before = Pt(3)
        p_t.paragraph_format.space_after = Pt(4)
        r_t = p_t.add_run(f"{code} {title}".strip())
        r_t.bold = True
        r_t.font.size = Pt(10.5)

    if act.get("descripcion"):
        _add_label_paragraph(doc, "Descripción de la actividad", str(act["descripcion"]))
    if act.get("entregable"):
        _add_label_paragraph(doc, "Entregable", str(act["entregable"]))
    if include_eval_fields:
        p_note = doc.add_paragraph()
        p_note.paragraph_format.space_before = Pt(2)
        p_note.paragraph_format.space_after = Pt(2)
        r_note = p_note.add_run("Nota: esta actividad es calificable.")
        r_note.bold = True
        r_note.font.size = Pt(10)
    if act.get("criterio_evaluacion_literal"):
        _add_label_paragraph(doc, "Criterio de Evaluación", str(act["criterio_evaluacion_literal"]))

    _add_label_paragraph(doc, "Ambiente requerido", str(act.get("ambiente_requerido") or "Ambiente de formación"))
    _add_label_paragraph(
        doc,
        "Estrategias o técnicas didácticas activas",
        str(act.get("estrategias_didacticas") or ""),
    )
    _add_label_paragraph(doc, "Materiales de formación", str(act.get("materiales_formacion") or ""))
    _add_label_paragraph(doc, "Material de apoyo", str(act.get("material_apoyo") or ""))

    if include_eval_fields:
        _add_label_paragraph(doc, "Evidencias de aprendizaje", str(act.get("evidencias_aprendizaje") or ""))
        _add_label_paragraph(doc, "Instrumentos de evaluación", str(act.get("instrumentos_evaluacion") or ""))

    _add_label_paragraph(doc, "Duración de la actividad", str(act.get("duracion_horas") or ""))


def _build_gfpi_f135_docx(doc: DocxDocument, payload: dict[str, Any]) -> None:
    # Centered Header (open-source, clean, ready for any center)
    for line in (
        "PROCESO DE GESTIÓN DE FORMACIÓN PROFESIONAL INTEGRAL",
        "FORMATO GUÍA DE APRENDIZAJE",
    ):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(line)
        r.bold = True
        r.font.size = Pt(11.5)

    # Footer: GFPI-F-135 V04
    footer = doc.sections[0].footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = fp.add_run("GFPI-F-135 V04")
    fr.font.size = Pt(9.5)

    # 1. IDENTIFICACIÓN DE LA GUÍA DE APRENDIZAJE
    _add_section_heading(doc, "1. IDENTIFICACIÓN DE LA GUÍA DE APRENDIZAJE")
    idf = payload.get("identificacion") or {}
    raps = idf.get("raps_literales") or []
    raps_text = "\n".join(str(x) for x in raps) if isinstance(raps, list) else str(raps)

    _add_label_paragraph(doc, "Denominación del Programa de Formación", str(idf.get("programa") or ""), bullet=True)
    _add_label_paragraph(doc, "Código del Programa de Formación", str(idf.get("codigo_programa") or ""), bullet=True)
    _add_label_paragraph(doc, "Nombre del Proyecto Formativo", str(idf.get("nombre_proyecto") or ""), bullet=True)
    _add_label_paragraph(doc, "Fase del Proyecto", str(idf.get("fase_proyecto") or ""), bullet=True)
    _add_label_paragraph(doc, "Actividad de Proyecto Formativo", str(idf.get("actividad_proyecto") or ""), bullet=True)
    _add_label_paragraph(doc, "Competencia", str(idf.get("competencia") or ""), bullet=True)
    _add_label_paragraph(doc, "Resultados de Aprendizaje", raps_text, bullet=True)
    _add_label_paragraph(doc, "Duración de la Guía de Aprendizaje", str(idf.get("duracion_horas") or ""), bullet=True)

    # 2. PRESENTACIÓN
    _add_section_heading(doc, "2. PRESENTACIÓN")
    p_pres = doc.add_paragraph(str(payload.get("presentacion") or ""))
    p_pres.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_pres.paragraph_format.space_after = Pt(6)

    # 3. FORMULACIÓN DE LAS ACTIVIDADES DE APRENDIZAJE
    _add_section_heading(doc, "3. FORMULACIÓN DE LAS ACTIVIDADES DE APRENDIZAJE")
    if payload.get("descripcion_actividades"):
        _add_label_paragraph(doc, "Descripción de la(s) Actividad(es)", str(payload["descripcion_actividades"]))

    # 3.1 Reflexión Inicial
    _add_subsection_heading(doc, "3.1 Actividades de reflexión inicial:")
    if isinstance(payload.get("reflexion_inicial"), dict):
        _write_activity_block(doc, payload["reflexion_inicial"], include_eval_fields=False)
    elif isinstance(payload.get("momentos"), dict):
        doc.add_paragraph(str(payload["momentos"].get("reflexion_inicial") or ""))

    # 3.2 Contextualización
    _add_subsection_heading(
        doc,
        "3.2 Actividades de contextualización e identificación de conocimientos necesarios para el aprendizaje:",
    )
    if isinstance(payload.get("contextualizacion"), dict):
        _write_activity_block(doc, payload["contextualizacion"], include_eval_fields=False)
    elif isinstance(payload.get("momentos"), dict):
        doc.add_paragraph(str(payload["momentos"].get("contextualizacion") or ""))

    # 3.3 Apropiación
    _add_subsection_heading(doc, "3.3 Actividades de apropiación:")
    aprop = payload.get("apropiacion")
    if isinstance(aprop, list) and aprop:
        for act in aprop:
            _write_activity_block(doc, act, include_eval_fields=True)
    elif isinstance(payload.get("momentos"), dict):
        doc.add_paragraph(str(payload["momentos"].get("apropiacion_conocimiento") or ""))

    # 3.4 Transferencia
    _add_subsection_heading(doc, "3.4 Actividades de Transferencia del Conocimiento:")
    transf = payload.get("transferencia")
    if isinstance(transf, list) and transf:
        for act in transf:
            _write_activity_block(doc, act, include_eval_fields=True)
    elif isinstance(payload.get("momentos"), dict):
        doc.add_paragraph(str(payload["momentos"].get("transferencia_conocimiento") or ""))

    # 4. PLANTEAMIENTO DE EVIDENCIAS DE APRENDIZAJE PARA LA EVALUACIÓN
    _add_section_heading(
        doc,
        "4. PLANTEAMIENTO DE EVIDENCIAS DE APRENDIZAJE PARA LA EVALUACIÓN EN EL PROCESO FORMATIVO.",
    )
    evals = payload.get("evaluacion") or []
    headers_4 = [
        "Fase del proyecto formativo",
        "Actividad del proyecto formativo",
        "Actividad de Aprendizaje",
        "Evidencias de Aprendizaje",
        "Criterios de Evaluación",
        "Técnicas e Instrumentos de Evaluación",
    ]
    tbl4 = doc.add_table(rows=1, cols=6)
    tbl4.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl4)
    _style_header_row(tbl4.rows[0], headers_4)

    for ev in evals:
        if not isinstance(ev, dict):
            continue
        row = tbl4.add_row().cells
        row[0].text = str(ev.get("fase_proyecto") or idf.get("fase_proyecto") or "")
        row[1].text = str(ev.get("actividad_proyecto") or idf.get("actividad_proyecto") or "")
        row[2].text = str(ev.get("actividad_aprendizaje") or "")
        ev_block = f"{ev.get('tipo_evidencia', '')}\n{ev.get('evidencia', '')}"
        if ev.get("forma_entrega"):
            ev_block += f"\nForma de entrega: {ev['forma_entrega']}"
        row[3].text = ev_block.strip()
        row[4].text = str(ev.get("criterio_evaluacion_literal") or "")
        row[5].text = str(ev.get("tecnica_instrumento") or "")
        for c in row:
            for p in c.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(9.5)

    # 5. GLOSARIO DE TÉRMINOS
    _add_section_heading(doc, "5. GLOSARIO DE TÉRMINOS")
    glosario = payload.get("glosario") or []
    for item in glosario:
        if isinstance(item, dict):
            _add_label_paragraph(doc, str(item.get("termino") or ""), str(item.get("definicion") or ""))

    # 6. REFERENTES BIBLIOGRÁFICOS
    _add_section_heading(doc, "6. REFERENTES BIBLIOGRÁFICOS")
    refs = payload.get("referentes_bibliograficos") or []
    for ref in refs:
        p = doc.add_paragraph(str(ref))
        p.paragraph_format.space_after = Pt(3)
    p_bib = doc.add_paragraph(
        "Biblioteca digital de consulta: http://biblioteca.sena.edu.co/"
    )
    p_bib.paragraph_format.space_after = Pt(6)

    # 7. CONTROL DEL DOCUMENTO
    _add_section_heading(doc, "7. CONTROL DEL DOCUMENTO")
    ctrl = payload.get("control_documento") or {}
    tbl7 = doc.add_table(rows=2, cols=5)
    tbl7.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl7)
    _style_header_row(tbl7.rows[0], ["", "Nombre", "Cargo", "Dependencia", "Fecha"])
    r7 = tbl7.rows[1].cells
    r7[0].text = "Autor (es)"
    r7[1].text = str(ctrl.get("nombre") or "")
    r7[2].text = str(ctrl.get("cargo") or "Instructor")
    r7[3].text = str(ctrl.get("dependencia") or "Formación")
    r7[4].text = str(ctrl.get("fecha") or date.today().strftime("%d/%m/%Y"))

    # 8. CONTROL DE CAMBIOS
    _add_section_heading(
        doc, "8. CONTROL DE CAMBIOS (diligenciar únicamente si realiza ajustes a la guía)"
    )
    tbl8 = doc.add_table(rows=2, cols=6)
    tbl8.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl8)
    _style_header_row(
        tbl8.rows[0], ["", "Nombre", "Cargo", "Dependencia", "Fecha", "Razón del Cambio"]
    )
    tbl8.rows[1].cells[0].text = "Autor (es)"


def _build_generic_artifact_docx(
    doc: DocxDocument, artifact_type: str, title: str, payload: dict[str, Any]
) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(title)
    r.bold = True
    r.font.size = Pt(13)

    if artifact_type == "GFPI_F134_MATRIX" and isinstance(payload.get("filas"), list):
        headers = [
            "Fase / Act. Proyecto",
            "Competencia",
            "RAP (Literal)",
            "Actividad de Aprendizaje",
            "Duración / Estrategia",
            "Criterio de Evaluación (Literal)",
            "Evidencia",
            "Cita",
        ]
        tbl = doc.add_table(rows=1, cols=len(headers))
        _set_table_borders(tbl)
        _style_header_row(tbl.rows[0], headers)
        for f in payload["filas"]:
            row = tbl.add_row().cells
            row[0].text = f"{f.get('fase', '')}\n{f.get('actividad_proyecto', '')}".strip()
            row[1].text = str(f.get("competencia") or "")
            row[2].text = str(f.get("rap_literal") or "")
            row[3].text = str(f.get("actividad_aprendizaje") or "")
            row[4].text = f"{f.get('duracion_horas', '')}\n{f.get('estrategia_didactica', '')}".strip()
            row[5].text = str(f.get("criterio_evaluacion_literal") or "")
            row[6].text = str(f.get("evidencia_tipo") or "")
            row[7].text = str(f.get("cita") or "")
    elif artifact_type == "CHECKLIST" and isinstance(payload.get("items"), list):
        headers = ["#", "Criterio de Evaluación (Literal)", "Indicador Verificable", "Tipo", "Sí / No", "Observaciones"]
        tbl = doc.add_table(rows=1, cols=len(headers))
        _set_table_borders(tbl)
        _style_header_row(tbl.rows[0], headers)
        for idx, it in enumerate(payload["items"], start=1):
            row = tbl.add_row().cells
            row[0].text = str(it.get("numero", idx))
            row[1].text = str(it.get("criterio_evaluacion_literal") or "")
            row[2].text = str(it.get("indicador_verificable") or "")
            row[3].text = str(it.get("tipo_evidencia") or "")
            row[4].text = "[ ] Sí   [ ] No"
            row[5].text = ""
    else:
        doc.add_paragraph(str(payload.get("respuesta_directa") or payload.get("resumen_markdown") or ""))
        for h in payload.get("hallazgos_clave") or []:
            if isinstance(h, dict):
                _add_label_paragraph(doc, str(h.get("tipo") or "Hallazgo"), f"{h.get('texto_literal', '')} {h.get('cita', '')}")


def generate_artifact_docx_bytes(
    artifact_type: str, title: str, payload: dict[str, Any]
) -> bytes:
    """Render a GEMA generated artifact into a ready-to-edit Microsoft Word .docx file."""
    doc = DocxDocument()

    # Base margins & typography
    for sec in doc.sections:
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.2)
        sec.right_margin = Cm(2.2)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)

    if artifact_type == "GFPI_F135_ACTIVITY" or payload.get("reflexion_inicial") or payload.get("apropiacion"):
        _build_gfpi_f135_docx(doc, payload)
    else:
        _build_generic_artifact_docx(doc, artifact_type, title, payload)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
