# Deployment Guide — Streamlit Community Cloud

**Live app:** https://soc-ai-copilot.streamlit.app/
**Deployed on:** Streamlit Community Cloud
**App entrypoint:** `app.py`
**Default mode:** deterministic mock LLM fallback — no `OPENAI_API_KEY` required for the public demo
**API key policy:** optional `OPENAI_API_KEY` must be configured only through Streamlit Cloud Secrets, never committed to the repository

## Quick deploy

1. Go to **https://share.streamlit.io**
2. Sign in with GitHub
3. Click **New app**
4. Fill in:
   - **Repository:** `bobaoxu2001/SOC-Engineering-Copilot-RAG-Agent-Workflow-Assistant`
   - **Branch:** `main`
   - **Main file path:** `app.py`
5. Expand **Advanced settings**:
   - **Python version:** 3.11
   - **Secrets:** leave empty for mock-LLM mode (see [Secrets](#secrets) below)
6. Click **Deploy**

The standard installation uses offline hash vectors. It does not install PyTorch or download neural model weights. The sample corpus and deterministic mock answers work without external model access.

---

## App entrypoint

```
app.py          ← Streamlit four-tab UI (Ask Copilot / Retrieval Inspector / Workflow Triage / Evaluation Dashboard)
```

No `packages.txt` is needed — all dependencies are pure Python wheels with no system-level `apt` packages.

---

## Python version

Requires **Python 3.11**. Declared in `runtime.txt`:

```
python-3.11
```

---

## Secrets

The app works without any API key — it falls back automatically to the deterministic mock LLM.

| Secret | Required | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | No | Enables live LLM (OpenAI / Together / Groq / Ollama). Without it, the mock LLM is used. |
| `OPENAI_BASE_URL` | No | Override the OpenAI base URL for compatible endpoints. Default: `https://api.openai.com/v1` |
| `LLM_MODEL` | No | Chat-completion model name. Default: `gpt-4o-mini` |

**To add a secret on Streamlit Cloud:**
App menu (⋮) → **Edit secrets** → add:
```toml
OPENAI_API_KEY = "sk-..."
```
Never commit API keys to the repository.

---

## How the index is built

A fresh worker builds a FAISS index from the bundled Markdown files. A lock allows one builder at a time. The index is available to all sessions in the process, with an optional local cache under `data/index/`. Unreadable or incomplete entries are rebuilt. Read-only workers keep the index in memory.

The public profile displays **Offline vectors**. To use neural embeddings in a separate installation, install `requirements-semantic.txt` and set `EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2` or an existing model directory before launching. Check the sidebar to confirm which embedder loaded. Neural vectors can improve matching across different words. They also add a model download and a heavier runtime.

---

## Troubleshooting

### The public page is slow to open

Check whether the **SOC Engineering Copilot** heading, index counts and four tabs appear. The hosting shell can respond before a worker receives its WebSocket connection. An HTTP 200 alone does not establish that the app started. When a worker reports an index error, use **Rebuild index** to retry. Check that all six public knowledge files are available.

### App starts but shows "Mock LLM" badge
This is expected when `OPENAI_API_KEY` is not set. The mock LLM provides deterministic, extractive answers from retrieved chunks. All four tabs work in mock mode.

### `pandas`/`numpy` binary incompatibility warning
Streamlit Cloud installs all packages from scratch, so there is no binary incompatibility. If you see warnings locally, it means your environment has mixed-version compiled extensions — upgrade them with `pip install --upgrade pandas pyarrow`.

### Evaluation Dashboard shows no charts
The charts render after clicking **Run evaluation**. Streamlit Cloud fully supports `st.dataframe` and `st.bar_chart`.

---

## Local development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py           # mock LLM, no API key required
python -m pytest -q            # includes cold-start and recovery tests
uvicorn api:app --reload       # optional FastAPI layer on :8000
```
