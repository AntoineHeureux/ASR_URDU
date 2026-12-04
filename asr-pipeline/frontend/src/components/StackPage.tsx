export function StackPage() {
  return (
    <section className="stack-page" aria-labelledby="stack-title">
      <h1 id="stack-title">Stack technique</h1>

      <section className="stack-section">
        <h2>Architecture globale</h2>
        <p>
          Sada est un système complet d'enregistrement, de transcription et de recherche de contenus radio/TV en ourdou.
          L'architecture suit un modèle <strong>pipeline asynchrone</strong> découplé en plusieurs services indépendants
          communiquant via une base de données PostgreSQL partagée et un stockage d'objets (fichiers WAV/JSON).
        </p>
        <div className="stack-diagram">
          <pre>{`┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Recorder   │────▶│   Ingest    │────▶│  Segment    │────▶│ Transcribe  │────▶│   Export    │
│  (live)     │     │  (ffmpeg)   │     │  (Silero)   │     │  (ESPnet)   │     │  (PostgreSQL)│
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                                                                                       │
                                                                                       ▼
                                              ┌─────────────────────────────────────────────────┐
                                              │              API FastAPI                        │
                                              │  ┌─────────┐  ┌─────────┐  ┌─────────────────┐  │
                                              │  │ Search  │  │  RAG    │  │   Audio clips   │  │
                                              │  │ (BM25 + │  │ (TEI +  │  │   (byte-range)  │  │
                                              │  │  pg_trgm)│  │  LLM)   │  │                 │  │
                                              │  └─────────┘  └─────────┘  └─────────────────┘  │
                                              └─────────────────────────────────────────────────┘
                                                                                       │
                                                                                       ▼
                                              ┌─────────────────────────────────────────────────┐
                                              │           Frontend React + Vite                 │
                                              │  • Recherche plein texte                        │
                                              │  • RAG (question/réponse avec citations)        │
                                              │  • Lecteur audio segmenté                       │
                                              └─────────────────────────────────────────────────┘`}</pre>
        </div>
      </section>

      <section className="stack-section">
        <h2>1. Enregistrement en direct (Recorder)</h2>
        <ul className="stack-list">
          <li><strong>Outil :</strong> FFmpeg (via subprocess Python)</li>
          <li><strong>Format de sortie :</strong> WAV 16 kHz mono, PCM 16 bits (pcm_s16le)</li>
          <li><strong>Segmentation :</strong> Découpage par segments de 60 secondes (<code>-segment_time 60</code>) alignés sur l'horloge (<code>-segment_atclocktime 1</code>)</li>
          <li><strong>Résilience :</strong> Reconnexion automatique (<code>-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 10</code>), backoff exponentiel (5s → 60s max) en cas d'échec</li>
          <li><strong>Configuration :</strong> Fichier YAML (<code>streams.yaml</code>) listant les flux (URL, slug, métadonnées)</li>
          <li><strong>Sortie :</strong> Fichiers nommés <code>{`{slug}_%Y%m%d_%H%M%S.wav`}</code> dans <code>/app/data/audio/wav/</code></li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>2. Ingestion &amp; Normalisation audio (Ingest)</h2>
        <ul className="stack-list">
          <li><strong>Outil :</strong> FFmpeg</li>
          <li><strong>Entrées supportées :</strong> MP3, MP4, M4A, AAC, OGG, OPUS, FLAC, WAV, MKV, TS, WebM, AVI, MOV</li>
          <li><strong>Normalisation :</strong> Conversion forcée en mono 16 kHz PCM 16 bits (<code>-vn -ac 1 -ar 16000 -c:a pcm_s16le</code>)</li>
          <li><strong>Écriture atomique :</strong> Fichier temporaire <code>.part</code> puis rename</li>
          <li><strong>Idempotence :</strong> Skip si le fichier de sortie existe déjà et n'est pas vide</li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>3. Segmentation vocale VAD (Segment)</h2>
        <ul className="stack-list">
          <li><strong>Modèle :</strong> Silero VAD (modèle PyTorch pré-entraîné, <code>silero_vad</code> package)</li>
          <li><strong>Paramètres configurables (config.yaml) :</strong>
            <ul>
              <li><code>THRESHOLD</code> : seuil de détection de parole (défaut ~0.5)</li>
              <li><code>MIN_SPEECH_DURATION_MS</code> : durée minimale de parole (ex. 250 ms)</li>
              <li><code>MIN_SILENCE_DURATION_MS</code> : silence minimal pour couper (ex. 100 ms)</li>
              <li><code>SPEECH_PAD_MS</code> : padding autour des segments détectés (ex. 30 ms)</li>
              <li><code>MIN_AUDIO_DURATION</code> / <code>MAX_AUDIO_DURATION</code> : bornes finales des segments (ex. 1s / 30s)</li>
              <li><code>MAX_SILENCE_SEGMENT</code> : gap max pour fusionner deux segments proches</li>
            </ul>
          </li>
          <li><strong>Post-traitement :</strong> Fusion des segments proches, découpage des segments trop longs, filtrage des trop courts</li>
          <li><strong>Sortie :</strong> JSON par épisode <code>{`{stem}.json`}</code> avec tableaux de <code>{`{start, end}`}</code> en secondes absolues</li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>4. Transcription ASR (Transcribe)</h2>
        <ul className="stack-list">
          <li><strong>Framework :</strong> ESPnet2 (<code>espnet2.bin.asr_inference.Speech2Text</code>)</li>
          <li><strong>Modèle :</strong> Modèle ESPnet personnalisé pour l'ourdou (config + weights via <code>MODEL_CONFIG</code> et <code>MODEL_PATH</code>)</li>
          <li><strong>Décodage :</strong> Beam search (<code>BEAM_SIZE</code>, ex. 10), poids CTC (<code>CTC_WEIGHT</code>, ex. 0.3), n-best = 1</li>
          <li><strong>Quantification :</strong> <code>quantize_asr_model=True</code> (int8 dynamique) pour réduire la VRAM/latence</li>
          <li><strong>Device :</strong> CPU (configuré via <code>torch.set_num_threads</code>)</li>
          <li><strong>Entrée :</strong> WAV + segments VAD → transcription par segment avec timestamps absolus conservés</li>
          <li><strong>Sortie :</strong> JSON <code>{`{start, end, text, score}`}</code> par segment dans <code>/app/data/audio/transcripts/</code></li>
          <li><strong>Métriques :</strong> RTF (Real-Time Factor) loggué par épisode</li>
          <li><strong>Gestion d'erreurs :</strong> Skip segment sur OOM ou exception, échec de l'épisode si &gt;10% d'erreurs</li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>5. Export &amp; Indexation PostgreSQL (Export)</h2>
        <ul className="stack-list">
          <li><strong>Base :</strong> PostgreSQL + extensions <code>pg_trgm</code> (trigrammes) + <code>pgvector</code> (vecteurs HNSW)</li>
          <li><strong>Schéma :</strong>
            <ul>
              <li><code>episodes</code> : métadonnées (id, name, channel, show, aired_at Asia/Karachi, status)</li>
              <li><code>segments</code> : segments bruts (id, episode_id, idx, start_s, end_s, text, score, <code>tsv</code> TSVECTOR généré)</li>
              <li><code>chunks</code> : passages agrégés pour RAG (concaténation de segments adjacents, <code>embedding vector(1024)</code>, <code>text_tsv</code>, version de chunking)</li>
            </ul>
          </li>
          <li><strong>Index :</strong>
            <ul>
              <li>GIN sur <code>segments.tsv</code> (recherche plein texte)</li>
              <li>GIN trigramme sur <code>segments.text</code> (recherche floue/prefixe)</li>
              <li>HNSW (<code>vector_cosine_ops</code>) sur <code>chunks.embedding</code> (recherche vectorielle)</li>
              <li>GIN sur <code>chunks.text_tsv</code> (recherche lexicale hybride)</li>
            </ul>
          </li>
          <li><strong>Idempotence :</strong> UPSERT sur episodes, DELETE + COPY pour segments/chunks (ré-exécutable)</li>
          <li><strong>Métadonnées :</strong> Parsing du nom de fichier <code>{`{channel}_{YYYYMMDD}_{HHMMSS}`}</code> + sidecar JSON optionnel</li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>6. Embeddings &amp; Recherche vectorielle (TEI)</h2>
        <ul className="stack-list">
          <li><strong>Service :</strong> Text Embeddings Inference (TEI) — serveur HTTP Rust haute performance</li>
          <li><strong>Modèle :</strong> <code>intfloat/multilingual-e5-large-instruct</code> (1024 dimensions, multilingue, instruction-tuned)</li>
          <li><strong>Endpoint :</strong> <code>POST /embed</code> avec <code>normalize=true</code>, <code>truncate=true</code></li>
          <li><strong>Stratégie e5-instruct :</strong>
            <ul>
              <li>Requêtes (questions utilisateur) : préfixées par <code>{`Instruct: Given a question, retrieve transcript passages that answer the question\nQuery: {query}`}</code></li>
              <li>Passages indexés : <strong>sans instruction</strong> (texte brut)</li>
            </ul>
          </li>
          <li><strong>Paramètres :</strong> Timeout 30s, 2 retries avec backoff, max 1000 caractères par requête</li>
          <li><strong>Indexation :</strong> Effectuée côté worker (job séparé), pas dans l'API</li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>7. Recherche hybride (API /search)</h2>
        <ul className="stack-list">
          <li><strong>Deux voies fusionnées par RRF (Reciprocal Rank Fusion) :</strong>
            <ul>
              <li><strong>Vectorielle :</strong> Cosinus sur <code>chunks.embedding</code> (HNSW, <code>ef_search=100</code>, top 20, filtre <code>sim &gt;= 0.0</code>)</li>
              <li><strong>Lexicale :</strong> BM25 via <code>ts_rank_cd</code> sur <code>chunks.text_tsv</code> (config <code>simple</code>), top 20</li>
            </ul>
          </li>
          <li><strong>Fusion RRF :</strong> <code>score = Σ 1/(k + rank)</code> avec <code>k=60</code></li>
          <li><strong>Déduplication :</strong> Suppression des chunks chevauchants (même épisode, intervalles d'index qui se chevauchent)</li>
          <li><strong>Filtres :</strong> Par source (channel), par dates</li>
          <li><strong>Pagination :</strong> Offset-based, page size 20</li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>8. RAG — Question/Réponse (API /v1/rag/answer)</h2>
        <ul className="stack-list">
          <li><strong>Pipeline :</strong> Recherche hybride (top 6 par défaut) → Sélection par budget de contexte (6000 chars max) → LLM</li>
          <li><strong>LLM :</strong> Via OpenRouter (API compatible OpenAI), modèle configurable (<code>LLM_MODEL</code>, ex. <code>meta-llama/llama-3.1-70b-instruct</code>)</li>
          <li><strong>Prompt système :</strong> Contraintes strictes — utiliser uniquement les extraits fournis, citer avec <code>[n]</code>, répondre dans la langue de la question, dire si info absente</li>
          <li><strong>Paramètres :</strong> Temperature 0.2, max_tokens 600, timeout 60s, 2 retries</li>
          <li><strong>Sortie :</strong> Réponse + sources citées (métadonnées épisode, timestamps, score, flag <code>cited</code>) + nom du modèle</li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>9. API FastAPI</h2>
        <ul className="stack-list">
          <li><strong>Framework :</strong> FastAPI (Python 3.11+), async/await natif</li>
          <li><strong>Routes principales :</strong>
            <ul>
              <li><code>GET /search</code> : recherche plein texte + vectorielle (pagination, filtres)</li>
              <li><code>POST /v1/rag/answer</code> : RAG complet (question → réponse + sources)</li>
              <li><code>{`GET /audio/{episode_id}`}</code> : streaming audio byte-range (lecteur web)</li>
              <li><code>GET /sources</code> : liste des channels distincts</li>
            </ul>
          </li>
          <li><strong>Pool DB :</strong> <code>psycopg_pool</code> (min 1, max 5 connexions, <code>dict_row</code>)</li>
          <li><strong>CORS :</strong> Configuré pour <code>http://localhost:5173</code> (dev)</li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>10. Frontend React</h2>
        <ul className="stack-list">
          <li><strong>Stack :</strong> React 18 + TypeScript + Vite 5</li>
          <li><strong>UI :</strong> CSS natif (variables CSS, pas de framework UI), polices <code>Bricolage Grotesque Variable</code> (UI) + <code>Noto Nastaliq Urdu</code> (ourdou)</li>
          <li><strong>État :</strong> URL-driven (query params pour recherche, hash pour onglets) — partageable, bookmarkable</li>
          <li><strong>Fonctionnalités :</strong>
            <ul>
              <li>Recherche plein texte avec filtres (source, dates, fuseau horaire Pakistan/France)</li>
              <li>RAG : question libre, réponse avec citations cliquables → passage audio</li>
              <li>Lecteur audio segmenté : bande de progression, zone de correspondance (jaune), seek clavier/souris, auto-stop à la fin du segment</li>
              <li>Responsive : sidebar repliée en menu horizontal sur mobile</li>
            </ul>
          </li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>11. Infrastructure &amp; Déploiement</h2>
        <ul className="stack-list">
          <li><strong>Conteneurisation :</strong> Docker Compose (services : recorder, worker, api, embed/TEI, postgres, frontend/nginx)</li>
          <li><strong>Volumes partagés :</strong> <code>/app/data/audio</code> (WAV, segments, transcripts), <code>/app/config</code> (YAML)</li>
          <li><strong>Variables d'environnement clés :</strong>
            <ul>
              <li><code>DATABASE_URL</code> : connexion PostgreSQL</li>
              <li><code>TEI_URL</code> : endpoint embeddings (ex. <code>http://embed:80</code>)</li>
              <li><code>LLM_API_KEY</code> / <code>LLM_MODEL</code> / <code>LLM_BASE_URL</code> : OpenRouter</li>
              <li><code>RAG_CANDIDATES</code>, <code>RAG_RRF_K</code>, <code>RAG_HNSW_EF_SEARCH</code> : réglages recherche</li>
            </ul>
          </li>
          <li><strong>Ordonnancement worker :</strong> Scripts lancés manuellement ou via cron/systemd (ingest → segment → transcribe → export → embed)</li>
        </ul>
      </section>

      <section className="stack-section">
        <h2>Résumé des technologies clés</h2>
        <table className="stack-table">
          <thead>
            <tr><th>Couche</th><th>Technologie</th><th>Rôle</th></tr>
          </thead>
          <tbody>
            <tr><td>Enregistrement</td><td>FFmpeg</td><td>Capture flux live → WAV 16kHz mono segmenté</td></tr>
            <tr><td>Normalisation</td><td>FFmpeg</td><td>Conversion formats divers → WAV standard</td></tr>
            <tr><td>VAD</td><td>Silero VAD (PyTorch)</td><td>Détection segments de parole</td></tr>
            <tr><td>ASR</td><td>ESPnet2 (modèle ourdou custom)</td><td>Transcription avec timestamps</td></tr>
            <tr><td>Base de données</td><td>PostgreSQL + pgvector + pg_trgm</td><td>Stockage + index plein texte + vectoriel</td></tr>
            <tr><td>Embeddings</td><td>TEI + multilingual-e5-large-instruct</td><td>Vectorisation passages (1024 dim)</td></tr>
            <tr><td>Recherche</td><td>Hybride (HNSW + BM25) + RRF</td><td>Retrieval précis pour RAG</td></tr>
            <tr><td>LLM</td><td>OpenRouter (Llama 3.1 70B / configurable)</td><td>Génération réponse avec citations</td></tr>
            <tr><td>API</td><td>FastAPI + psycopg_pool</td><td>Backend async haute performance</td></tr>
            <tr><td>Frontend</td><td>React 18 + TypeScript + Vite</td><td>UI réactive, état dans l'URL</td></tr>
          </tbody>
        </table>
      </section>
    </section>
  );
}