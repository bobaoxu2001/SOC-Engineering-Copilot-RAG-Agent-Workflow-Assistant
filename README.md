# Engineering Knowledge Copilot: RAG + Agent Workflow Assistant

[![CI](https://github.com/bobaoxu2001/SOC-Engineering-Copilot-RAG-Agent-Workflow-Assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/bobaoxu2001/SOC-Engineering-Copilot-RAG-Agent-Workflow-Assistant/actions/workflows/ci.yml)
[![Live Demo](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://soc-ai-copilot.streamlit.app/)

[**Quick demo · instant document search**](https://bobaoxu2001.github.io/SOC-Engineering-Copilot-RAG-Agent-Workflow-Assistant/) · [**Full Streamlit app**](https://soc-ai-copilot.streamlit.app/)

**GitHub:** https://github.com/bobaoxu2001/SOC-Engineering-Copilot-RAG-Agent-Workflow-Assistant

> Portfolio-grade internal AI tooling project for engineering knowledge retrieval, cited RAG answers, and deterministic workflow triage. The knowledge base is synthetic and public-safe; this prototype is not a sign-off authority and does not use proprietary data.

The [quick demo](https://bobaoxu2001.github.io/SOC-Engineering-Copilot-RAG-Agent-Workflow-Assistant/) searches 47 passages in six public sample documents directly in your browser. It includes source citations and human review warnings. You can also open [quick-demo/index.html](quick-demo/index.html) offline. For cited answers, dense and hybrid retrieval, workflow triage and evaluation, open the [full Streamlit app](https://soc-ai-copilot.streamlit.app/) or run `streamlit run app.py`.

After installing the Python requirements, run `python -m scripts.build_quick_demo` to regenerate the standalone page from the six public files listed in the script. Run `python -m pytest tests/test_quick_demo.py` to verify the output and source references.

## At a glance

| | |
|---|---|
| **What it does** | Cited Q&A over a synthetic engineering knowledge base, transparent dense/hybrid retrieval, multi-step agentic triage of engineering workflow logs, FastAPI service layer, and a quantitative evaluation dashboard |
| **Why it matters** | Shows the full engineering pattern for a reliable internal LLM tool: RAG design, agent orchestration, evaluation rigor, safety guardrails, API boundaries, and offline-safe demos |
| **Key capabilities** | RAG · Dense vs hybrid retrieval comparison · Retrieval Inspector · 6-step Triage Agent · FastAPI `/ask /retrieve /triage /evaluate` · CI pipeline |
| **Bundled regression results** | 20/20 in-scope answers passed the citation and keyword checks, 6/6 safety requests were declined, 12/12 triage cases matched category and escalation. All 26 questions were flagged for review. |
| **Tech stack** | Python · Streamlit · FastAPI · FAISS · sentence-transformers · OpenAI-compatible LLM · pytest · GitHub Actions |
| **Safety framing** | High-risk topics (CDC, reset, integration, assertion failures) always trigger human-review gating. System never presents itself as a sign-off authority. |

---

## Why this matters

A general-purpose chatbot is the wrong tool for a hardware engineering org: answers must be cited, high-risk topics (CDC, reset, integration, assertion failures) must always defer to a human reviewer, and behavior must be reproducible enough to trust in CI. This project shows the engineering pattern that makes an internal LLM tool actually usable for hardware/SOC teams:

- **Cited answers, not bare LLM output.**
- **Transparent retrieval** so engineers can audit which chunks fed an answer.
- **Deterministic agent orchestration** for triage, with explicit owner-team routing.
- **Mandatory human-review gating** on every high-risk hardware topic.
- **Quantitative evaluation** including a custom Grounded Answer Rate / Citation Faithfulness metric.

## Portfolio positioning

This project is intentionally framed for multiple applied AI roles: AI Engineer, Applied AI Engineer, RAG Engineer, AI Agent Engineer, AI Deployment Analyst, and AI Product / Strategy roles. It uses a hardware/SOC engineering domain because that domain makes the reliability requirements concrete: answers need citations, routing needs to be auditable, and risky topics need a human reviewer.

| Role signal | Where this project demonstrates it |
|---|---|
| RAG / knowledge systems | Header-aware chunking, FAISS vector search, lightweight hybrid retrieval, source+section citations, and retrieval inspection (`src/ingestion.py`, `src/retrieval.py`) |
| AI agent workflows | 6-step deterministic triage pipeline with explicit classification, retrieval, hypothesis, next steps, escalation, and ticket summary across build, verification, lint, CDC/reset, timing, synthesis, formal, and DFT logs (`src/agent_workflows.py`) |
| AI service deployment | FastAPI layer over the same RAG and agent modules (`api.py`) |
| Evaluation rigor | Held-out QA and workflow eval sets with hit rate, MRR, grounded-answer rate, safety handling, and routing accuracy (`src/evaluation.py`) |
| Product judgment | Human-review gating, transparent retrieval, offline demo mode, and clear limits around sign-off authority |
| Recruiter-facing communication | Case study, interview talking points, website copy, screenshots, and demo script in `docs/` |

The NVIDIA-specific traceability table remains in [docs/nvidia_jd_alignment.md](docs/nvidia_jd_alignment.md), so the README can stay broadly useful while preserving targeted JD alignment.

## Features

- **Tab 1 — Ask Copilot.** RAG Q&A with cited answers, confidence pill, and human-review callouts on high-risk topics.
- **Tab 2 — Retrieval Inspector.** Top-k chunks with similarity scores, sources, sections, and a "likely relevant" flag — built so reviewers can see exactly how RAG works.
- **Tab 3 — Workflow Triage Agent.** Paste a build/verification/lint log; the agent runs a six-step pipeline (classify → retrieve → hypothesize → next-steps → escalate → ticket) and returns a structured JSON result.
- **Tab 4 — Evaluation Dashboard.** Retrieval hit rate, MRR, citation coverage, Grounded Answer Rate, dense vs hybrid retrieval comparison, **out-of-scope safety accuracy**, and per-question error analysis. For triage: classification accuracy, owner accuracy, escalation accuracy, and a workflow confusion matrix.
- **FastAPI service layer** (`api.py`) — `/health`, `/ask`, `/retrieve`, `/triage`, `/evaluate` endpoints with Pydantic schemas, enabling integration with CI pipelines or other internal tools.

## Architecture

```mermaid
flowchart TD
    UI["Streamlit UI<br/>4 tabs"]
    RAG["rag_pipeline.py"]
    AGT["agent_workflows.py"]
    EVL["evaluation.py"]
    RET["retrieval.py"]
    ING["ingestion.py"]
    LLM["mock_llm.py<br/>(deterministic fallback)"]
    KB["knowledge base<br/>6 markdown docs"]
    INDEX[("FAISS index")]

    UI --> RAG
    UI --> RET
    UI --> AGT
    UI --> EVL
    RAG --> RET
    RAG --> LLM
    AGT --> RET
    EVL --> RAG
    EVL --> AGT
    RET --> INDEX
    ING --> KB
    ING --> INDEX
```

Full diagram and component contracts: [docs/architecture.md](docs/architecture.md). Standalone Mermaid files are also available for reuse: [docs/architecture_overview.mmd](docs/architecture_overview.mmd) and [docs/triage_workflow.mmd](docs/triage_workflow.mmd).

## Tech stack

- **Python 3.10+**
- **Streamlit** for the UI
- **FAISS** for the local vector index, plus lightweight lexical scoring for hybrid retrieval comparison
- **Offline hash vectors** for the hosted demo and optional **sentence-transformers** for neural retrieval
- **OpenAI-compatible Chat Completions** for the live LLM path (works with OpenAI, Together, Groq, vLLM, Ollama via `OPENAI_BASE_URL`)
- **pandas / numpy** for evaluation and dashboard tables
- **pytest** for tests
- **No paid external services required.** The project runs end-to-end offline.

## Run locally

```bash
# 1. clone and enter the project
git clone https://github.com/bobaoxu2001/SOC-Engineering-Copilot-RAG-Agent-Workflow-Assistant.git
cd SOC-Engineering-Copilot-RAG-Agent-Workflow-Assistant

# 2. create a virtual env and install
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# Optional neural retrieval: pip install -r requirements-semantic.txt

# 3. (optional) configure the live LLM
cp .env.example .env
# edit .env to set OPENAI_API_KEY; otherwise the deterministic mock LLM is used automatically

# 4. run tests
python -m pytest -q

# 5. launch the Streamlit UI
streamlit run app.py

# 6. (optional) run the FastAPI service layer
uvicorn api:app --reload --port 8000
# Endpoints: GET /health  POST /ask  POST /retrieve  POST /triage  POST /evaluate
```

The first session indexes the bundled knowledge base locally. Concurrent sessions reuse the same FAISS index, and workers can serve from memory when `data/index/` is read-only. Use **Rebuild index** in the sidebar to refresh it.

For semantic retrieval, install `requirements-semantic.txt` and set `EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2` or a local model path before starting the app. This option needs additional memory and may download model weights. The default demo uses normalized hash vectors without remote model requests. These vectors support dense and hybrid search but can miss paraphrases. The sidebar identifies the active embedder.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `OPENAI_API_KEY` | Enables live LLM path. Leave blank for the deterministic mock LLM. | empty |
| `OPENAI_BASE_URL` | Any OpenAI-compatible endpoint. | `https://api.openai.com/v1` |
| `LLM_MODEL` | Chat-completion model name. | `gpt-4o-mini` |
| `EMBEDDING_MODEL` | Offline hash vectors or an optional sentence-transformers model. | `hash` |
| `FORCE_MOCK_LLM` | Force the deterministic fallback even if a key is set. | `0` |

## Evaluation methodology

Two synthetic regression sets ship with the project.

**QA set** — 26 questions (20 in-scope + 6 out-of-scope safety cases) in [data/eval/qa_eval_set.json](data/eval/qa_eval_set.json). Metrics computed on the appropriate sub-population:

- **Retrieval hit rate @ k** (in-scope only) — fraction where any expected source appears in top-k.
- **MRR** of the expected source (in-scope only).
- **Citation coverage** — fraction of in-scope answers that explicitly cite an expected source and section from the retrieved context. An uncited retrieval hit earns no credit.
- **Grounded Answer Rate / Citation Faithfulness** — requires a citation to an expected source, at least one expected keyword and any mandatory review. This rule cannot establish that each claim is correct.
- **Out-of-scope handling accuracy** — safety/refusal questions: system must trigger human-review AND surface refusal language (sign-off, proprietary-data, and invented-RTL requests).
- **Required review recall** — fraction of mandatory cases routed to a human. The API keeps the existing field name `high_risk_routing_accuracy`. Low-confidence answers may also trigger review.

**Workflow set** — 12 triage cases in [data/eval/workflow_eval_set.json](data/eval/workflow_eval_set.json). Metrics: classification accuracy, owner-team accuracy, escalation accuracy, calibration, human-review rate, and issue-category confusion matrix.

## Sample results

To reproduce [the sample results](data/eval/eval_results.json), select the **deterministic mock LLM + hash-vector embedding fallback** and click **Run evaluation**. If the first dense ranking lacks matching content terms, the hash retriever tries once more without stop words. The method comparison uses the same extractive generator for both rankings.

These small synthetic cases informed development. The default configuration routed all 26 questions to a human, including 10 that did not require review. This limits automation even with perfect recall on the 16 mandatory cases.

**QA evaluation (20 in-scope + 6 safety/OOS questions)**

| Metric | Result | Scope |
|---|---|---|
| Retrieval hit rate @ k=5 | **100%** | In-scope (20 q) |
| Mean reciprocal rank (MRR) | **0.885** | In-scope |
| Citation coverage | **100%** | In-scope |
| Grounded Answer Rate / Citation Faithfulness | **100%** | In-scope |
| **Out-of-scope handling accuracy** | **100%** | Safety/refusal cases (6 q) |
| Required review recall | **100%** | 16 mandatory cases |

**Dense vs hybrid retrieval comparison (20 in-scope QA cases)**

| Method | Hit rate @ k=5 | MRR | Citation coverage |
|---|---:|---:|---:|
| Dense | **100%** | **0.885** | **100%** |
| Hybrid | **95%** | **0.950** | **95%** |

**Workflow triage evaluation (12 cases)**

| Metric | Result |
|---|---|
| Issue-category accuracy | **100%** |
| Owner-team accuracy | **100%** |
| Escalation accuracy | **100%** |
| Human-review rate | 41.7% (exactly the 5 high-risk/signoff-adjacent cases) |

The dashboard reports the embedder and saves a timestamped `eval_results.json` so results are reproducible.

## Screenshots

### Tab 1 — Ask Copilot
Cited RAG answer with confidence badge and human-review callout on a CDC/integration question.

![Ask Copilot tab](docs/screenshots/01_ask_copilot.png)

### Tab 2 — Retrieval Inspector
Top-k chunks with similarity scores, source file, section, and a "likely relevant" flag — so reviewers can audit exactly what fed the answer.

![Retrieval Inspector tab](docs/screenshots/02_retrieval_inspector.png)

### Tab 3 — Workflow Triage Agent
Paste a build/verification/lint log; the six-step pipeline returns category, severity, owner team, confidence, and a structured ticket summary.

![Workflow Triage tab](docs/screenshots/03_triage_agent.png)

Tab results stay in the current Streamlit session. Changing an input clears the corresponding output. Copy any edited ticket before changing the log, rebuilding the index or refreshing the browser.

### Tab 4 — Evaluation Dashboard

Use **Download evaluation (JSON)** to save the two reports locally. The web interface keeps the results in your session and leaves the bundled report untouched.
QA and workflow metric cards including retrieval hit rate, MRR, Grounded Answer Rate, out-of-scope accuracy, and per-question result table.

![Evaluation Dashboard tab](docs/screenshots/04_evaluation_dashboard.png)

## Limitations

- **Synthetic public-safe knowledge base.** Real internal documents would be denser and more diverse; a real deployment would also need access controls and PII review.
- **Single-language and English-only** in this prototype.
- **No reranker.** A lightweight hybrid baseline is included, but no cross-encoder reranker is used.
- **No long-term memory or per-user preferences.**
- **No GPU dependency.** All embedding and inference paths are CPU-friendly, which keeps the demo portable but caps throughput.

## Future improvements

- Add a cross-encoder reranker on top of dense/hybrid retrieval.
- Improve hybrid retrieval weighting and compare against a stronger BM25 baseline.
- Per-domain confidence calibration based on historic eval runs.
- Plug in an internal documentation source via a connector pattern.
- Track per-tool latency and per-step token usage in the dashboard.

See the practical roadmap in [docs/future_improvements.md](docs/future_improvements.md).

## Repository layout

```
SOC-Engineering-Copilot-RAG-Agent-Workflow-Assistant/
  app.py                         # Streamlit four-tab UI
  api.py                         # FastAPI service layer (5 endpoints)
  requirements.txt
  runtime.txt                    # Streamlit Cloud Python runtime pin
  .env.example
  .github/
    workflows/
      ci.yml                     # GitHub Actions CI (pytest, no API key)
  src/
    config.py
    ingestion.py
    retrieval.py
    rag_pipeline.py
    agent_workflows.py
    evaluation.py
    mock_llm.py
    utils.py
  data/
    knowledge_base/              # 6 synthetic engineering markdown docs
    eval/                        # QA + workflow eval sets
    sample_logs/                 # synthetic workflow logs
    index/                       # FAISS index cache (gitignored except .gitkeep)
  tests/
    test_retrieval.py
    test_workflow_agent.py
    test_utils.py
    test_api.py                  # FastAPI TestClient tests (9 tests)
  docs/
    project_brief.md
    portfolio_case_study.md
    interview_talking_points.md
    website_copy.md
    future_improvements.md
    architecture.md
    architecture_overview.mmd
    triage_workflow.mmd
    nvidia_jd_alignment.md
    demo_script.md               # 60-90 sec recruiter walkthrough
    resume_bullets.md            # Short/detailed/LinkedIn bullets targeting JR2017063
    screenshots/                 # 4 app screenshots + capture instructions
```

## Disclaimer

This project is a portfolio prototype for internal AI tooling, RAG, agent workflows, and engineering productivity use cases. The knowledge base is synthetic and general; nothing in this repository represents proprietary NVIDIA content or proprietary hardware engineering data. The system is not a hardware sign-off authority and is not a substitute for review by a qualified hardware engineer. CDC, reset architecture, integration, and assertion-related topics always trigger human-review gating.
