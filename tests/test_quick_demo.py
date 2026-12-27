"""Static publication includes the same six reviewed samples as the full app."""
import json
import re

from scripts.build_quick_demo import OUTPUT, PUBLIC_SOURCES, render
from src import config, ingestion


def test_quick_demo_is_current_and_cites_every_passage():
    html = OUTPUT.read_text(encoding="utf-8")
    assert html == render(), "Run python -m scripts.build_quick_demo after changing the public samples"
    payload = re.search(r'<script type="application/json" id="corpus">(.*?)</script>', html)
    assert payload and "<" not in payload.group(1)
    data = json.loads(payload.group(1))
    assert data["review"] == list(config.HIGH_RISK_TOPICS)
    assert tuple(d["file"] for d in data["documents"]) == PUBLIC_SOURCES
    assert len(PUBLIC_SOURCES) == 6
    assert sum(len(d["passages"]) for d in data["documents"]) == 47
    for doc in data["documents"]:
        path = config.KB_DIR / doc["file"]
        lines = path.read_text(encoding="utf-8").splitlines()
        assert [p["text"] for p in doc["passages"]] == [c.text for c in ingestion.chunk_document(path)]
        for p in doc["passages"]:
            heading = doc["title"] if p["section"] == "Overview" else p["section"]
            assert lines[p["line"] - 1].lstrip("# ") == heading


def test_quick_demo_requires_no_network_or_external_scripts():
    html = OUTPUT.read_text(encoding="utf-8")
    assert "default-src 'none'" in html and "form-action 'none'" in html
    assert "https://soc-ai-copilot.streamlit.app/" in html
    assert not re.search(r"<(?:script|link|img|iframe)\b[^>]*(?:src|href)=[\"']https?://", html)
