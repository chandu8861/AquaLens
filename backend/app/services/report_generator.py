"""Verifiable Civic Escalation PDF (ReportLab + QR code + SHA-256 fingerprint)."""

import io
import json

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..core.config import settings as app_settings


class _BrandMark(Flowable):
    """AquaLens droplet-aperture mark drawn as vectors (deep-ocean fill, white iris ring)."""

    def __init__(self, size=13 * mm):
        super().__init__()
        self.width = size
        self.height = size
        self._size = size

    def wrap(self, *args):
        return self.width, self.height

    def draw(self):
        c = self.canv
        s = self._size / 48.0
        c.saveState()
        p = c.beginPath()
        p.moveTo(24 * s, (48 - 2.8) * s)
        p.curveTo(24 * s, (48 - 2.8) * s, 12.8 * s, (48 - 17.2) * s, 10.2 * s, (48 - 27.6) * s)
        p.curveTo(9.6 * s, (48 - 36.2) * s, 16.1 * s, (48 - 42.8) * s, 24 * s, (48 - 42.8) * s)
        p.curveTo(31.9 * s, (48 - 42.8) * s, 38.4 * s, (48 - 36.2) * s, 37.8 * s, (48 - 27.6) * s)
        p.curveTo(35.2 * s, (48 - 17.2) * s, 24 * s, (48 - 2.8) * s, 24 * s, (48 - 2.8) * s)
        p.close()
        c.setFillColor(colors.HexColor("#0369A1"))
        c.drawPath(p, stroke=0, fill=1)
        cy = (48 - 29.5) * s
        c.setStrokeColor(colors.white)
        c.setLineWidth(2 * s)
        c.circle(24 * s, cy, 8.6 * s, stroke=1, fill=0)
        c.setFillColor(colors.white)
        c.circle(24 * s, cy, 3.1 * s, stroke=0, fill=1)
        c.restoreState()


def _loads(text, default=None):
    try:
        return json.loads(text or "{}")
    except Exception:
        return default or {}


def generate_pdf(row) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"AquaLens Civic Escalation Pack — {row.id}")
    styles = getSampleStyleSheet()
    triage = _loads(row.triage_json)
    cv = _loads(row.cv_metrics_json)
    ml = _loads(row.ml_output_json)
    reg = _loads(row.regulatory_output_json)
    tab = _loads(row.tabular_inputs_json)
    story = []
    story.append(_BrandMark())
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("AquaLens — Civic Escalation Pack", styles["Title"]))
    story.append(Paragraph("Verified Water Quality Inspection &bull; SDG 6 Clean Water &bull; Tamper-evident SHA-256 ledger record", styles["Normal"]))
    story.append(Spacer(1, 6 * mm))

    severity_color = {"SAFE": "#10B981", "ADVISORY": "#F59E0B", "WARNING": "#F97316", "CRITICAL": "#EF4444"}.get(row.severity, "#333333")
    summary_data = [
        ["Field", "Value"],
        ["Record ID", str(row.id)],
        ["Severity", f"{row.severity}  (Water Risk Index {row.fusion_score}/100)"],
        ["Water source", f"{row.water_type} — {row.location_label or 'Unspecified location'}"],
        ["GPS", f"{row.latitude}, {row.longitude}"],
        ["Recorded", str(row.created_at)],
        ["Model used", str(row.model_used)],
        ["Data completeness", f"{round((row.data_completeness or 0) * 100)}%"],
    ]
    t = Table(summary_data, colWidths=[42 * mm, 118 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B1120")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#E0F2FE")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#94A3B8")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t)
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(f"<b>Severity tag:</b> <font color='{severity_color}'><b>{row.severity}</b></font>", styles["Normal"]))
    story.append(Spacer(1, 4 * mm))

    if triage:
        story.append(Paragraph("AI Triage (grounded in measured CV / ML / Regulatory outputs)", styles["Heading2"]))
        story.append(Paragraph(str(triage.get("executive_summary", "")), styles["Normal"]))
        for title, key in [("Immediate public health actions", "immediate_public_health_actions"),
                           ("Likely contamination drivers", "likely_contamination_drivers"),
                           ("Recommended lab follow-up", "recommended_lab_followup")]:
            items = triage.get(key) or []
            if items:
                story.append(Paragraph(title, styles["Heading3"]))
                for it in items:
                    story.append(Paragraph(f"&bull; {it}", styles["Normal"]))
        letter = triage.get("civic_escalation_letter") or {}
        if letter:
            story.append(Paragraph("Civic escalation letter", styles["Heading2"]))
            story.append(Paragraph(f"<b>{letter.get('subject', '')}</b>", styles["Normal"]))
            story.append(Paragraph(f"To: {letter.get('target_authority', '')}", styles["Normal"]))
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(str(letter.get("formal_body", "")), styles["Normal"]))
        if triage.get("uncertainty_and_limitations"):
            story.append(Paragraph("Uncertainty & limitations", styles["Heading3"]))
            story.append(Paragraph(str(triage["uncertainty_and_limitations"]), styles["Normal"]))

    story.append(Paragraph("Measurement evidence", styles["Heading2"]))
    ev = []
    if cv:
        ev.append(["Forel-Ule Index", f"{cv.get('forel_ule_index')}/21 ({cv.get('forel_ule_label')})"])
        ev.append(["Visual turbidity proxy", f"{cv.get('visual_turbidity_score')}/100 — {cv.get('estimated_ntu_band')}"])
        ev.append(["Algal bloom risk", f"{cv.get('algal_bloom_risk')} ({cv.get('algal_area_pct')}% area)"])
        ev.append(["CV risk score", f"{cv.get('cv_risk_score')}/100"])
    if ml:
        ev.append(["ML potability probability", f"{round(float(ml.get('potability_probability', 0)) * 100, 1)}% (confidence {ml.get('confidence_label')})"])
    for k, v in (tab or {}).items():
        ev.append([f"Measured: {k}", f"{v}"])
    for v in (reg.get("violations") or [])[:8]:
        ev.append([f"Violation: {v.get('label')}", v.get("message", "")])
    if ev:
        et = Table([["Item", "Evidence"]] + ev, colWidths=[55 * mm, 105 * mm])
        et.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0284C7")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#94A3B8")),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(et)

    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph("Cryptographic verification", styles["Heading2"]))
    verify_url = f"{app_settings.frontend_origin.rstrip('/')}/verify/{row.id}"
    story.append(Paragraph(
        f"Record SHA-256: <b>{row.record_hash}</b><br/>Payload SHA-256: {row.payload_hash}<br/>Previous record hash: {row.previous_hash}<br/>"
        f"Image SHA-256: {row.image_sha256 or 'no image'}<br/>"
        f"Verify online (no login needed): {verify_url}. Scan the QR code to open this record's verification page.",
        styles["Normal"]))

    # QR code linking to the zero-login public verification portal
    qr = qrcode.QRCode(box_size=4, border=2)
    qr.add_data(verify_url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="#0B1120", back_color="white")
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format="PNG")
    qr_buf.seek(0)
    story.append(Spacer(1, 3 * mm))
    story.append(RLImage(qr_buf, width=34 * mm, height=34 * mm))
    story.append(Paragraph(f"Fingerprint: {(row.record_hash or '')[:16]}… &bull; Record {row.id}", styles["Normal"]))
    doc.build(story)
    return buffer.getvalue()
