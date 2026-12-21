# Sada : transcription et recherche dans les médias en ourdou

Pipeline qui enregistre des flux radio/TV en ourdou, les transcrit avec un modèle ASR et permet de les interroger par mot-clé ou par question (RAG).

## Fonctionnement

```
flux radio/TV → recorder (FFmpeg) → VAD (Silero) → ASR (ESPnet2)
             → PostgreSQL → embeddings (TEI) → API (FastAPI) → front (React)
```

- **Enregistrement** : audio WAV 16 kHz mono, découpé en fichiers.
- **Transcription** : segmentation par VAD puis ASR sur CPU.
- **Recherche** : hybride (vecteurs HNSW + BM25, fusion RRF), avec lecture de l'audio.
- **RAG** : réponse d'un LLM via OpenRouter à partir des extraits retrouvés.

## Stack technique

| Étape | Technologies |
|---|---|
| Ingestion | FFmpeg |
| Détection de parole | Silero VAD |
| Reconnaissance vocale | ESPnet2, modèle ourdou (quantifié int8) |
| Base de données | PostgreSQL, pgvector, pg_trgm |
| Embeddings | TEI, `intfloat/multilingual-e5-large-instruct` |
| API | FastAPI |
| Interface | React 18, TypeScript, Vite |
| Déploiement | Docker Compose |

## Modèle ASR

Modèle hybride CTC/attention d'environ 46 M de paramètres : encodeur Conformer
(12 blocs, dimension 256), décodeur Transformer (6 blocs), 80 mels à 16 kHz, BPE 2000.

Disponible sur Hugging Face : [antoineheureux/Urdu_ASR](https://huggingface.co/antoineheureux/Urdu_ASR)

### Évaluation sur un benchmark radio (136 extraits)

| Modèle | WER | Parameters (M) |
|---|---:|---:|
| Indic-Transcribe-core | 16,1 % | 1 200 |
| **Ce modèle (ESPnet)** | **25,3 %** | 46 |
| whisper-large-v3 | 27,7 % | 1 550 |
| openai_whisper-tiny-finetuned | 41,3 % | 39 |

## Installation

### Prérequis

- Docker et Docker Compose
- Une clé API OpenRouter (pour le RAG)

### Lancement du projet

```bash
make demo
```