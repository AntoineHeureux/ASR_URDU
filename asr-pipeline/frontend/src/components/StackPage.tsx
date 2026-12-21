interface Row {
  step: string;
  tech: string;
  points: string;
}

const RND: Row[] = [
  {
    step: "Données",
    tech: "Python, format Kaldi",
    points:
      "UrduSpeech : 65 h (ASLP lab), Rasa : 51 h (AI4Bharat), Common Voice : 20 h (Mozilla)",
  },
  {
    step: "Entraînement ASR",
    tech: "ESPnet2, PyTorch, CUDA",
    points:
      "Conformer CTC/attention de 46 M de paramètres, tokenizer BPE adapté au code-switch anglais/ourdou, entraîné en 8 h sur une RTX 4090",
  },
  {
    step: "Data augmentation",
    tech: "FFmpeg",
    points:
      "Dégradations aléatoires à chaque epoch pour s'adapter aux flux radio/TV : mp3, téléphone (G.711), AAC, Opus",
  },
  {
    step: "Évaluation",
    tech: "WER (jiwer)",
    points:
      "Benchmark de 23 min d'enregistrements radio annotés à la main : modèle custom 25,3 %, Whisper large-v3 27,7 %, Indic-Transcribe 16,1 %, Whisper tiny fine-tuné (taille proche) 41,4 %",
  },
];

const AUDIO_ML: Row[] = [
  {
    step: "Ingestion",
    tech: "FFmpeg",
    points:
      "Flux live ou fichiers → WAV 16 kHz mono, reconnexion automatique, reprise idempotente",
  },
  {
    step: "Détection de parole (VAD)",
    tech: "Silero VAD (PyTorch)",
    points: "Seuils configurables, fusion/découpage des segments (1–30 s)",
  },
  {
    step: "Transcription (ASR)",
    tech: "ESPnet2, modèle ourdou personnalisé",
    points: "Beam search + CTC joint, quantification int8, inférence CPU",
  },
];

const SEARCH_RAG: Row[] = [
  {
    step: "Embeddings",
    tech: "TEI + multilingual-e5-large-instruct",
    points: "Vecteurs de 1024 dimensions, service dédié",
  },
  {
    step: "Stockage & recherche",
    tech: "PostgreSQL, pgvector (HNSW), pg_trgm",
    points: "Recherche hybride vectoriel + BM25, fusion RRF, dans une seule base",
  },
  {
    step: "RAG",
    tech: "LLM via OpenRouter (configurable)",
    points: "Réponse ancrée dans les extraits, citations renvoyant à l'audio horodaté",
  },
];

const APP_INFRA: Row[] = [
  {
    step: "API",
    tech: "FastAPI (async)",
    points: "Recherche, RAG, streaming audio",
  },
  {
    step: "Frontend",
    tech: "React 18 + TypeScript + Vite",
    points: "Lecteur audio segmenté, citations cliquables vers le passage audio",
  },
  {
    step: "Déploiement",
    tech: "Docker Compose, Git / GitHub",
    points: "6 services : Recorder, worker, API, TEI, PostgreSQL, nginx",
  },
];

interface Stage {
  name: string;
  tech: string;
}

const STAGES: Stage[] = [
  { name: "Flux live", tech: "FFmpeg" },
  { name: "VAD", tech: "Silero VAD" },
  { name: "ASR", tech: "ESPnet2" },
  { name: "Index PostgreSQL", tech: "pgvector" },
  { name: "Recherche hybride", tech: "HNSW + BM25 + RRF" },
  { name: "RAG", tech: "LLM" },
  { name: "Interface", tech: "React 18" },
];

function Pipeline() {
  return (
    <ol className="pipeline" aria-label="Pipeline de traitement">
      {STAGES.map((stage, i) => (
        <li key={stage.name} className="pipeline-item">
          <div className="pipeline-box">
            <span className="pipeline-name">{stage.name}</span>
            <span className="pipeline-tech">{stage.tech}</span>
          </div>
          {i < STAGES.length - 1 && (
            <span className="pipeline-arrow" aria-hidden="true">
              →
            </span>
          )}
        </li>
      ))}
    </ol>
  );
}

function StackTable({ rows }: { rows: Row[] }) {
  return (
    <table className="stack-table">
      <thead>
        <tr>
          <th scope="col">Étape</th>
          <th scope="col">Technologies</th>
          <th scope="col">Points clés</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.step}>
            <th scope="row">{r.step}</th>
            <td>
              <strong>{r.tech}</strong>
            </td>
            <td>{r.points}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function StackPage() {
  return (
    <section className="stack-page" aria-labelledby="stack-title">
      <h1 id="stack-title">Stack technique</h1>

      <section className="stack-section">
        <p>
          <strong>Sada</strong> : enregistrement, transcription et recherche sémantique de contenus
          radio/TV en ourdou. Un projet en Python et PyTorch, du modèle de reconnaissance vocale,
          entraîné et évalué par mes soins, jusqu'à l'application de recherche.
        </p>
        <Pipeline />
      </section>

      <section className="stack-section">
        <h2>R&amp;D : modèle et évaluation</h2>
        <StackTable rows={RND} />
      </section>

      <section className="stack-section">
        <h2>Pipeline audio &amp; ML</h2>
        <StackTable rows={AUDIO_ML} />
      </section>

      <section className="stack-section">
        <h2>Recherche &amp; RAG</h2>
        <StackTable rows={SEARCH_RAG} />
      </section>

      <section className="stack-section">
        <h2>Application &amp; infrastructure</h2>
        <StackTable rows={APP_INFRA} />
      </section>
    </section>
  );
}