"""Version parallèle de segment_audio().

À coller dans votre fichier à la place de segment_audio() (gardez l'ancienne
version, renommée segment_audio_debug, pour le mode interactif MODE_TEST).
Elle réutilise preparer_donnees_espnet() et prefix_utt_id() ainsi que les imports
déjà présents en tête de votre fichier (os, pandas, tqdm, torch, silero_vad,
ctc_forced_aligner). Seuls les deux imports ci-dessous sont nouveaux
(soundfile est déjà installé avec ESPnet).

Clés de config optionnelles :
    NUM_WORKERS      nombre de processus (défaut 3)
    CTC_BATCH_SIZE   fenêtres CTC par passe GPU et par processus (défaut 8)

IMPORTANT : l'appel doit se faire depuis un script protégé par
    if __name__ == "__main__":
car les processus « spawn » ré-importent le module (obligatoire avec CUDA).
Ne fonctionne pas si les fonctions sont définies dans un notebook Jupyter.
"""
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import soundfile as sf
from tqdm import tqdm
import pandas as pd
import torch
import os
from dotenv import load_dotenv
from silero_vad import load_silero_vad, read_audio, get_speech_timestamps
from ctc_forced_aligner import (
    load_audio,
    load_alignment_model,
    generate_emissions,
    preprocess_text,
    get_alignments,
    get_spans,
    postprocess_results,
)

_W = {}  # modèles et paramètres propres à chaque processus
load_dotenv('/workspace/.env')

# ==========================================
# 0. PRÉPARATION ET FONCTIONS UTILES
# ==========================================

def format_time(seconds: float) -> str:
    """Convertit des secondes en format MM:SS.ms (ex: 33.84 -> 00:33.840)"""
    minutes = int(seconds // 60)
    secs = seconds % 60
    return f"{minutes:02d}:{secs:06.3f}"

def prefix_utt_id(utt_id: str, speaker_id: str, sep: str = "_") -> str:
    """
    Ajoute speaker_id en préfixe à utt_id si et seulement si le préfixe n'est pas déjà présent.
    """
    utt_str = str(utt_id).strip()
    spk_str = str(speaker_id).strip()
    prefix = f"{spk_str}{sep}"
    
    # Si l'utt_id commence déjà par "speaker_id_", on le renvoie tel quel
    if utt_str.startswith(prefix):
        return utt_str
    
    return f"{prefix}{utt_str}"

def afficher_vad_et_transcription(vad_timestamps, ctc_timestamps, sample_rate=16000):
    """
    Affiche la chronologie pour voir l'alignement visuellement dans le terminal.
    """
    if not vad_timestamps:
        print("Aucun segment VAD détecté.")
        return

    vad_segments_sec = []
    is_seconds = isinstance(vad_timestamps[0]['start'], float)

    for i, seg in enumerate(vad_timestamps):
        start_sec = seg['start'] if is_seconds else seg['start'] / sample_rate
        end_sec = seg['end'] if is_seconds else seg['end'] / sample_rate
        vad_segments_sec.append({'id': i + 1, 'start': start_sec, 'end': end_sec})

    print("\n" + "="*80)
    print(" ALIGNEMENT COMBINÉ : VAD + TRANSCRIPTION (CTC)".center(80))
    print("="*80)

    mots_assignes = set()
    for vad in vad_segments_sec:
        duree = vad['end'] - vad['start']
        print(f"\n▶ [VAD Segment {vad['id']}] {format_time(vad['start'])} --> {format_time(vad['end'])} (Durée : {duree:.2f}s)")
        print("-" * 80)
        
        mots_dans_segment = []
        for i, mot in enumerate(ctc_timestamps):
            mot_mid = (mot['start'] + mot['end']) / 2
            if (vad['start'] - 0.1) <= mot_mid <= (vad['end'] + 0.1):
                if i not in mots_assignes:
                    mots_dans_segment.append(mot)
                    mots_assignes.add(i)

        if not mots_dans_segment:
            print("  (Aucun texte aligné par le CTC ici)")
        else:
            phrase = " ".join([m['text'] for m in mots_dans_segment])
            print(f"[{phrase}]\n")

def preparer_donnees_espnet(
    vad_timestamps, 
    ctc_timestamps, 
    row,
    max_duration=10, 
    min_duration=2.0, 
    max_gap_silence=0.5,
    pad_sec=0.15,
    min_score_threshold=-1.5, 
    sample_rate=16000,
    debug=False):

    # Extraction sécurisée de TOUTES les colonnes de 'row'
    audio_id = row.get('audio_id', '')
    speaker_id = row.get('speaker_id', '')
    audio_category = row.get('audio_category', '')
    audio_clip = row.get('audio_clip', '')
    duration_type = row.get('duration_type', '')
    path = row.get('path', '')
    dataset = row.get('dataset', '')
    split = row.get('split', '')
    path_exists = row.get('path_exists', True)

    segments_data = []
    
    is_seconds = isinstance(vad_timestamps[0]['start'], float)
    mots_assignes = set()
    tous_les_chunks_bruts = []
    
    # --- Étape 1 : Extraction ---
    for vad in vad_timestamps:
        vad_start = vad['start'] if is_seconds else vad['start'] / sample_rate
        vad_end = vad['end'] if is_seconds else vad['end'] / sample_rate
        
        mots_du_segment = []
        for i, mot in enumerate(ctc_timestamps):
            mot_mid = (mot['start'] + mot['end']) / 2
            if (vad_start - 0.2) <= mot_mid <= (vad_end + 0.2) and i not in mots_assignes:
                mots_du_segment.append(mot)
                mots_assignes.add(i)
                
        if not mots_du_segment: 
            continue

        chunk_courant = []
        for i, mot in enumerate(mots_du_segment):
            chunk_courant.append(mot)
            if i == len(mots_du_segment) - 1:
                tous_les_chunks_bruts.append(chunk_courant)
                break
                
            duree_actuelle = mot['end'] - chunk_courant[0]['start']
            gap_prochain_mot = mots_du_segment[i+1]['start'] - mot['end']
            
            if duree_actuelle > max_duration or (duree_actuelle > (max_duration * 0.7) and gap_prochain_mot > 0.4):
                tous_les_chunks_bruts.append(chunk_courant)
                chunk_courant = []

    if not tous_les_chunks_bruts:
        return segments_data

    # --- Étape 2 : Fusion ---
    chunks_fusionnes = []
    chunk_en_cours = tous_les_chunks_bruts[0]
    for suivant in tous_les_chunks_bruts[1:]:
        debut_suivant = suivant[0]['start']
        fin_courant = chunk_en_cours[-1]['end']
        if (debut_suivant - fin_courant) <= max_gap_silence and (suivant[-1]['end'] - chunk_en_cours[0]['start']) <= max_duration:
            chunk_en_cours.extend(suivant)
        else:
            chunks_fusionnes.append(chunk_en_cours)
            chunk_en_cours = suivant
    chunks_fusionnes.append(chunk_en_cours)

    # --- Étape 3 : Filtrage ---
    if debug:
        print("\n" + "-"*80)
        print(" ANALYSE DES REJETS / ACCEPTATIONS ".center(80))
        print("-"*80)

    for chunk in chunks_fusionnes:
        if not chunk: 
            continue
        
        start_chunk = max(0, chunk[0]['start'] - pad_sec)
        end_chunk = chunk[-1]['end'] + pad_sec
        duree = end_chunk - start_chunk
        
        scores = [m.get('score', 0) for m in chunk]
        score_moyen = sum(scores) / len(scores) if scores else 0
        texte_chunk = " ".join([m['text'] for m in chunk]).strip()
        
        if debug:
            print(f"🔍 Segment candidat [{format_time(start_chunk)} -> {format_time(end_chunk)}] | Durée: {duree:.2f}s | Score: {score_moyen:.3f}")
            print(f"   Texte: {texte_chunk[:50]}...")
            
        if duree < min_duration:
            if debug: print(f"   ❌ REJETÉ : Trop court (Durée < {min_duration}s)\n")
            continue
        if duree > max_duration + 1.0:
            if debug: print(f"   ❌ REJETÉ : Trop long (Durée > {max_duration + 1.0}s)\n")
            continue
        if score_moyen < min_score_threshold:
            if debug: print(f"   ❌ REJETÉ : Mauvaise qualité (Score {score_moyen:.3f} < {min_score_threshold})\n")
            continue
            
        # Accepté !
        start_ms = int(start_chunk * 100)
        end_ms = int(end_chunk * 100)
        utt_id = f"{audio_id}_{start_ms:06d}_{end_ms:06d}"
        
        if debug: print(f"   ✅ ACCEPTÉ : {utt_id}\n")
        
        # Inclusions de toutes les métadonnées de la ligne d'origine
        segments_data.append({
            'utt_id': utt_id,
            'audio_id': audio_id,
            'speaker_id': speaker_id,
            'start': round(start_chunk, 3),
            'end': round(end_chunk, 3),
            'duration': round(duree, 3),
            'transcription': texte_chunk,
            'path': path,
            'audio_category': audio_category,
            'audio_clip': audio_clip,
            'duration_type': duration_type,
            'dataset': dataset,
            'path_exists': path_exists,
            'split': split
        })

    return segments_data

def _init_worker(config: dict, batch_size: int):
    """Exécutée une fois par processus : charge les modèles VAD et CTC."""
    torch.set_num_threads(1)  # évite la sur-souscription CPU entre processus
    device = "cuda" if torch.cuda.is_available() else "cpu"
    _W['vad'] = load_silero_vad()
    _W['align'], _W['tokenizer'] = load_alignment_model(
        device,
        dtype=torch.float16 if device == "cuda" else torch.float32,
    )
    _W['audio'] = config['AUDIO']
    _W['batch_size'] = batch_size
 
 
def _short_row(row: dict, audio_id, duration: float, transcription, path) -> dict:
    """Ligne de sortie pour un audio conservé tel quel (sans découpe)."""
    return {
        'utt_id': f"{audio_id}_{0:06d}_{int(duration * 100):06d}",
        'audio_id': audio_id,
        'speaker_id': row.get('speaker_id', ''),
        'start': 0.0,
        'end': round(duration, 3),
        'duration': round(duration, 3),
        'transcription': transcription,
        'path': path,
        'audio_category': row.get('audio_category', ''),
        'audio_clip': row.get('audio_clip', ''),
        'duration_type': row.get('duration_type', ''),
        'dataset': row.get('dataset', ''),
        'path_exists': row.get('path_exists', True),
        'split': row.get('split', ''),
    }
 
 
def _process_row(item):
    """Segmente un fichier audio. Retourne (lignes de sortie, message d'erreur ou None)."""
    index, row = item
    audio_id = row.get('audio_id', f'audio_{index}')
    path = row.get('path', '')
    transcription = row.get('transcription', '')
    cfg = _W['audio']
    sr, max_dur = cfg['SAMPLE_RATE'], cfg['MAX_AUDIO_DURATION']
 
    try:
        # 1. Durée lue dans l'en-tête du fichier : pas de décodage pour les audios courts
        wav = None
        try:
            duration = sf.info(path).duration
        except Exception:  # format non géré par libsndfile : on décode
            wav = read_audio(path, sampling_rate=sr)
            duration = len(wav) / sr
 
        # 2. Audios courts : conservés tels quels, sans VAD ni CTC
        if duration < max_dur:
            return [_short_row(row, audio_id, duration, transcription, path)], None
 
        # 3. VAD
        if wav is None:
            wav = read_audio(path, sampling_rate=sr)
        speech_timestamps = get_speech_timestamps(wav, _W['vad'], return_seconds=False)
        if not speech_timestamps:
            return [], None
 
        # 4. Alignement CTC
        model = _W['align']
        audio_waveform = load_audio(path, model.dtype, model.device)
        emissions, stride = generate_emissions(model, audio_waveform, batch_size=_W['batch_size'])
        tokens_starred, text_starred = preprocess_text(transcription, romanize=True, language="urd")
        segments, scores, blank_token = get_alignments(emissions, tokens_starred, _W['tokenizer'])
        spans = get_spans(tokens_starred, segments, blank_token)
        word_timestamps = postprocess_results(text_starred, spans, stride, scores)
 
        # 5. Découpage
        rows = preparer_donnees_espnet(
            vad_timestamps=speech_timestamps,
            ctc_timestamps=word_timestamps,
            row=row,
            sample_rate=sr,
            max_duration=max_dur,
            min_duration=cfg['MIN_AUDIO_DURATION'],
            max_gap_silence=cfg['MAX_SILENCE_SEGMENT'],
        )
        return rows, None
 
    except Exception as e:
        return [], f"❌ Erreur sur {audio_id} : {e}"


def segment_audio(config: dict):
    """Segmentation CTC + VAD répartie sur NUM_WORKERS processus (un fichier par tâche)."""
    dataset_path = config.get("DATASET_PATH", "")
    num_workers = config.get("NUM_WORKERS", 8)
    batch_size = config.get("CTC_BATCH_SIZE", 8)

    metadata = os.path.join(dataset_path, "metadata.csv")
    if not os.path.exists(metadata):
        print(f"Fichier introuvable : {metadata}. Traitement interrompu.")
        return

    df = pd.read_csv(metadata)

    items = list(enumerate(df.to_dict('records')))
    print(f"Segmentation de {len(items)} fichiers avec {num_workers} processus...")

    all_rows = []
    with ProcessPoolExecutor(
        max_workers=num_workers,
        mp_context=mp.get_context('spawn'),
        initializer=_init_worker,
        initargs=(config, batch_size),
    ) as pool:
        pbar = tqdm(pool.map(_process_row, items, chunksize=1), total=len(items), desc="Audio", unit="fichier")
        for rows, err in pbar:
            if err:
                tqdm.write(err)
            all_rows.extend(rows)
            pbar.set_postfix({"Segments générés": len(all_rows)})

    df_out = pd.DataFrame(all_rows)
    print(f"✅ Traitement terminé pour: {len(df_out)} segments générés au total.")
    if df_out.empty:
        return  # évite un KeyError sur 'utt_id' avec un DataFrame vide

    df_out['utt_id'] = df_out.apply(
        lambda r: prefix_utt_id(utt_id=r['utt_id'], speaker_id=r['speaker_id']), axis=1)

    df_out.to_csv(metadata, index=False)
    print(f"💾 Fichier sauvegardé sous : {metadata}")