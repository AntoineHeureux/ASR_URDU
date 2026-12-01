# Sada web

Search interface for Urdu radio transcripts: find a word, hear the moment it was said.

```bash
npm install
npm run dev        # http://localhost:5173, API expected on http://localhost:8000
npm run build      # type-check + production build in dist/
```

Search state (query, source, dates, page) lives in the URL, so any search can be shared as a link.
