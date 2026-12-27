"""Cold start, concurrent session and offline Streamlit regressions."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from src import config, ingestion, retrieval


@pytest.fixture(autouse=True)
def fresh_worker(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "INDEX_DIR", tmp_path / "index")
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "hash")
    retrieval.reset_state()
    yield
    retrieval.reset_state()


def test_cold_start_and_interactive_search_without_model_downloads(monkeypatch):
    def forbidden():
        pytest.fail("The offline profile must never load model weights")

    monkeypatch.setattr(ingestion, "_load_st_model", forbidden)
    ui = AppTest.from_file(str(config.REPO_ROOT / "app.py"), default_timeout=30).run()
    assert not ui.exception and not ui.error
    assert [tab.label for tab in ui.tabs] == [
        "Ask Copilot", "Retrieval Inspector", "Workflow Triage", "Evaluation Dashboard"
    ]
    chunks = ingestion.chunk_corpus()
    status = retrieval.index_status()
    assert status["n_chunks"] == len(chunks) > 0
    assert status["n_sources"] == len({c.source for c in chunks}) >= 6
    assert any("Offline vectors" in caption.value for caption in ui.sidebar.caption)
    next(b for b in ui.button if b.label == "Search index").click().run()
    assert not ui.exception and not ui.error
    assert len(ui.dataframe[0].value) == 5
    assert "clock_reset_cdc_notes.md" in set(ui.dataframe[0].value["source"])
    next(b for b in ui.sidebar.button if b.label == "Rebuild index").click().run()
    assert not ui.exception and not ui.error
    assert retrieval.index_status() == status


def test_single_build_for_concurrent_sessions_and_preserve_last_good_index(monkeypatch):
    started, release = Event(), Event()
    builds = []
    original = ingestion.build_or_load_index

    def build(force=False):
        builds.append(force)
        if force:
            raise RuntimeError("interrupted refresh")
        started.set()
        assert release.wait(10)
        return original()

    monkeypatch.setattr(retrieval, "build_or_load_index", build)
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(retrieval.index_status) for _ in range(6)]
        assert started.wait(10)
        release.set()
        first = futures[0].result()
        assert all(f.result() == first for f in futures)
    assert builds == [False]
    with pytest.raises(RuntimeError, match="interrupted refresh"):
        retrieval.rebuild_index()
    assert retrieval.index_status() == first
    assert builds == [False, True]


def test_cache_recovers_after_partial_write_and_read_only_storage(tmp_path, monkeypatch):
    first = ingestion.build_or_load_index()
    assert not ingestion.build_or_load_index()["built"]
    (config.INDEX_DIR / "manifest.json").write_text("{")
    assert ingestion.build_or_load_index()["built"]
    (config.INDEX_DIR / "chunks.pkl").write_bytes(b"")
    assert ingestion.build_or_load_index()["built"]
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("do not change")
    monkeypatch.setattr(config, "INDEX_DIR", blocked)
    assert retrieval.index_status()["n_chunks"] == len(first["chunks"])
    assert retrieval.retrieve("clock synchronizer")
    assert blocked.read_text() == "do not change"


def test_changing_embedding_profile_rebuilds_the_matching_index(monkeypatch):
    class FakeModel:
        def encode(self, texts, **kwargs):
            return np.ones((len(texts), 4), dtype=np.float32)

    assert ingestion.build_or_load_index()["embedder"] == "hash"
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "local-model")
    monkeypatch.setattr(ingestion, "_load_st_model", lambda: FakeModel())
    neural = ingestion.build_or_load_index()
    assert neural["built"] and neural["embedder"] == "local-model"
    assert neural["index"].d == 4
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "hash")
    assert ingestion.build_or_load_index()["embedder"] == "hash"
