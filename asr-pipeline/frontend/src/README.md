# Sada web

Search interface for Urdu radio transcripts: find a word, hear the moment it was said.

```bash
npm install
npm run dev        # http://localhost:5173, API expected on http://localhost:8000
npm run build      # type-check + production build in dist/
```

Search state (query, source, dates, page) lives in the URL, so any search can be shared as a link. On load the search box is empty and the page lists every transcribed recording; an empty query keeps listing everything, filtered by source and dates.

Two tabs: **Find a word** (full-text search, every hit playable) and **Ask a question** (RAG: the language model answers from the matching passages, with numbered sources you can play). The RAG tab needs the API's `/v1/rag/answer` route, an embedding service and an `LLM_API_KEY` in the API's `.env`.
