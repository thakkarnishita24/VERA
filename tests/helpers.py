"""Shared synthetic-fixture helpers for the test suite."""
from __future__ import annotations

import io


def make_pdf_bytes(lines: list[str]) -> bytes:
    """Build a small text PDF in memory (synthetic fixture)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    story = []
    for line in lines:
        story += [Paragraph(line.replace("&", "and"), styles["BodyText"]), Spacer(1, 6)]
    SimpleDocTemplate(buf, pagesize=A4).build(story)
    return buf.getvalue()
