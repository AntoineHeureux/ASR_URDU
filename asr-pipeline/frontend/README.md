# Sada web

Interface de recherche pour les transcriptions de radio ourdoue : trouvez un mot, écoutez le moment où il a été dit.

```bash
npm installSadaصدا

Enregistrement et transcription en direct de 
npm run dev        # http://localhost:5173, API attendue sur http://localhost:8000
npm run build      # vérification de types + build de production dans dist/
```

L'état de recherche (requête, source, dates, page) vit dans l'URL, donc toute recherche peut être partagée comme un lien. Au chargement, la barre de recherche est vide et la page liste tous les enregistrements transcrits ; une requête vide continue de tout lister, filtré par la source et les dates.

Deux onglets : **Trouver un mot** (recherche plein texte, chaque résultat jouable) et **Poser une question** (RAG : le modèle de langage répond à partir des passages correspondants, avec des sources numérotées que vous pouvez écouter). L'onglet RAG nécessite la route `/v1/rag/answer` de l'API, un service d'embedding et une `LLM_API_KEY` dans le `.env` de l'API.
