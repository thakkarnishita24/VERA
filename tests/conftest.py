from __future__ import annotations

import datetime as dt
import io
from pathlib import Path

import pytest

from config.settings import Settings
from database.repository import Repository


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        ai_provider="demo", anthropic_api_key="", google_api_key="",
        db_path=tmp_path / "test.db", upload_dir=tmp_path / "uploads",
        report_dir=tmp_path / "reports", max_upload_bytes=5 * 1024 * 1024,
    )


@pytest.fixture
def repo(settings: Settings) -> Repository:
    return Repository(settings.db_path)


@pytest.fixture
def today() -> dt.date:
    return dt.date(2026, 12, 19)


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
