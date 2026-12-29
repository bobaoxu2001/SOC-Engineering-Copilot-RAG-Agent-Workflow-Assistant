"""Interactive results stay within a single browser session and input."""
from streamlit.testing.v1 import AppTest

from src import config, rag_pipeline


def start():
    return AppTest.from_file(str(config.REPO_ROOT / "app.py"), default_timeout=30).run()


def click(ui, label):
    next(button for button in ui.button if button.label == label).click().run()
    assert not ui.exception and not ui.error


def test_editing_a_ticket_and_searching_does_not_drop_the_draft():
    ui = start()
    ui.selectbox[1].select("build_error_01.txt").run()
    click(ui, "Run triage agent")
    assert "BUILD" in ui.text_area[2].value
    ui.text_area[2].set_value("Check file paths with owner").run()
    click(ui, "Search index")
    assert ui.text_area[2].value == "Check file paths with owner"
    assert len(start().text_area) == 2
    ui.selectbox[1].select("timing_violation_01.txt").run()
    assert len(ui.text_area) == 2
    click(ui, "Run triage agent")
    assert "TIMING" in ui.text_area[2].value
    ui.text_area[1].set_value("").run()
    assert len(ui.text_area) == 2


def test_answer_and_inspector_results_follow_their_own_inputs(monkeypatch):
    calls = []
    original = rag_pipeline.answer

    def counted(query):
        calls.append(query)
        return original(query)

    monkeypatch.setattr(rag_pipeline, "answer", counted)
    ui = start()
    query = "What is a two-flop synchronizer used for?"
    ui.text_area[0].set_value(query).run()
    click(ui, "Ask Copilot")
    click(ui, "Search index")
    assert any("class=\"citation\"" in m.value for m in ui.markdown)
    assert len(ui.dataframe) == 1 and calls == [query]
    ui.slider[0].set_value(2).run()
    assert not ui.dataframe and calls == [query]
    assert any("class=\"citation\"" in m.value for m in ui.markdown)
    click(ui, "Search index")
    assert len(ui.dataframe[0].value) == 2
    ui.text_area[0].set_value("Something else").run()
    assert not any("class=\"citation\"" in m.value for m in ui.markdown)
    assert len(ui.dataframe) == 1 and calls == [query]
    click(ui, "Rebuild index")
    assert not ui.dataframe


def test_evaluation_stays_in_the_session_without_writing_a_shared_file(tmp_path, monkeypatch):
    for name in ["qa_eval_set.json", "workflow_eval_set.json"]:
        (tmp_path / name).write_bytes((config.EVAL_DIR / name).read_bytes())
    monkeypatch.setattr(config, "EVAL_DIR", tmp_path)
    ui = start()
    click(ui, "Run evaluation")
    click(ui, "Search index")
    assert any("Evaluation complete." in s.value for s in ui.success)
    assert len(ui.get("download_button")) == 1
    assert not (tmp_path / "eval_results.json").exists()
    assert not start().get("download_button")
