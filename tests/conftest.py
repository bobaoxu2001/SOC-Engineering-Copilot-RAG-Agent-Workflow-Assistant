"""Keep tests independent of local model credentials and persisted indexes."""
import pytest

from src import config, ingestion, retrieval


@pytest.fixture(scope="session", autouse=True)
def offline_index(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(config, "INDEX_DIR", tmp_path_factory.mktemp("index"))
        patch.setattr(config, "FORCE_MOCK_LLM", True)
        patch.setattr(ingestion, "_load_st_model", lambda: None)
        retrieval.reset_state()
        yield
        retrieval.reset_state()
