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

## Status

Week 1: repo, FastAPI skeleton, first typed tool. Live demo planned
mid-January 2027, portfolio-ready mid-February.

## Stack

Python · FastAPI · Pydantic · LangGraph · PostgreSQL + pgvector ·
React/TypeScript · Langfuse/OpenTelemetry · Docker · k3s
