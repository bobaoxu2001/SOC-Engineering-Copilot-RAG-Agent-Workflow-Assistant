"""Regenerate the offline search page with python -m scripts.build_quick_demo."""
import json
from pathlib import Path

from src import config
from src.ingestion import chunk_document

# Only these public samples may be published. Do not glob a developer's data folder.
PUBLIC_SOURCES = (
    "build_flow_makefile_notes.md",
    "clock_reset_cdc_notes.md",
    "rtl_design_basics.md",
    "soc_integration_checklist.md",
    "systemverilog_notes.md",
    "verification_debug_playbook.md",
)
OUTPUT = config.REPO_ROOT / "quick-demo" / "index.html"
TEMPLATE = Path(__file__).with_name("quick_demo.html")


def render() -> str:
    documents = []
    for source in PUBLIC_SOURCES:
        path = config.KB_DIR / source
        lines = path.read_text(encoding="utf-8").splitlines()
        headings = {s[3:]: i for i, s in enumerate(lines, 1) if s.startswith("## ")}
        passages = [
            {"section": c.section, "text": c.text, "line": headings.get(c.section, 1)}
            for c in chunk_document(path)
        ]
        documents.append({"file": source, "title": lines[0].removeprefix("# "), "passages": passages})
    data = {"documents": documents, "review": config.HIGH_RISK_TOPICS}
    # Never allow Markdown content to terminate the embedded JSON script element.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("__PUBLIC_DATA__", payload)


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(render(), encoding="utf-8")
