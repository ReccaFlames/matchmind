# MatchMind

An agentic assistant over sports data, built as a production-grade LLM
portfolio project: tool calling against a real API, hybrid RAG over a
sports corpus, and an eval harness that measures whether any of it
actually works.

## What it will be

- **Tools:** typed Pydantic tools wrapping the
  [whistleprint.dev](https://whistleprint.dev) football API, also exposed
  as an MCP server.
- **Retrieval:** hybrid search (vector + BM25 + reranking) over a sports
  corpus first; Polish public documents as a second collection later.
- **Agent:** LangGraph agent that decides when to call a tool, when to
  retrieve, and when to say it doesn't know — with inline citations.
- **Evals as the differentiator:** a golden question set split into
  tool-only / RAG-only / tool+RAG / unanswerable / adversarial, scored
  for correctness, citation faithfulness and tool-selection accuracy,
  with latency and cost per query published alongside.

## Getting started

You need [uv](https://docs.astral.sh/uv/); it installs Python 3.13 if you
don't have it. Run all commands from the repo root.

```sh
uv sync                 # install everything into .venv
cp -n .env.example .env # then set WHISTLEPRINT_API_KEY in .env
```

`.env` is ignored by git. An exported environment variable takes precedence
over the value in `.env`.

### Run the app

```sh
uv run uvicorn matchmind.main:app --reload
```

- Health check: <http://127.0.0.1:8000/health>
- API docs: <http://127.0.0.1:8000/docs>

If port 8000 is taken, add `--port 8001`.

### Run the tests

```sh
uv run pytest           # all tests
uv run pytest -k health # only tests matching a name
```

Tests use mocked responses, so they need neither an API key nor a running
server. GitHub Actions runs them on every push and pull request.

### Try the matches tool

This calls the live API and needs a real key:

```sh
uv run python -c "
from matchmind.tools.matches import ListMatchesInput, list_matches
print(list_matches(ListMatchesInput(competition='premier-league', season='2026-2027', limit=5)))"
```

### Build the corpus

```sh
uv run python -m matchmind.ingest
```

Fetches every page in `corpus/sources.yaml` from Wikipedia as plain text and
writes `corpus/raw/documents.jsonl`, replacing the previous file. No API key
needed. Wikipedia's plain text leaves out tables, such as standings and results.

### Add a dependency

```sh
uv add <package>        # needed by the app
uv add --dev <package>  # needed only for development
```

Commit both `pyproject.toml` and `uv.lock`; CI fails if they don't match.

## Project layout

| Path | Contents |
|---|---|
| `src/matchmind/main.py` | FastAPI app |
| `src/matchmind/config.py` | Settings, read from the environment and `.env` |
| `src/matchmind/tools/` | Typed tools for the agent |
| `src/matchmind/ingest.py` | Builds the corpus from Wikipedia |
| `corpus/sources.yaml` | Pages in the corpus, with their licence |
| `tests/` | Tests |
| `docs/tools.md` | How tools are designed, and how to add one |

## Status

Week 1: repo, FastAPI skeleton, first typed tool. Live demo planned
mid-January 2027, portfolio-ready mid-February.
- Corpus v1 landed: 4 Wikipedia season pages (Ekstraklasa pl, Premier League en)
  ingested to `corpus/raw/documents.jsonl` with CC BY-SA attribution.

## Stack

Python · FastAPI · Pydantic · LangGraph · PostgreSQL + pgvector ·
React/TypeScript · Langfuse/OpenTelemetry · Docker · k3s
