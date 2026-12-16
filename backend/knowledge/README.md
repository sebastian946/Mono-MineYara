# Yara's knowledge base

Financial-education notes the agent retrieves (RAG) when it writes analyses and plans. The
notes are in Spanish, the language of the app's users; this README is for developers.

- One `.md` file per topic. The first line, `# Title`, names the document.
- Each `## ...` section is one fragment and is retrieved on its own, so it must make sense
  without the others.
- Only general, stable advice. Do not include figures that change (this month's rates,
  current legal caps, prices): the agent would repeat them once they are out of date.
- After a change, sync with `uv run python -m rag.ingest` (from `backend/`). The container
  does it on start. Only changed sections are embedded again.

This README is not ingested.
