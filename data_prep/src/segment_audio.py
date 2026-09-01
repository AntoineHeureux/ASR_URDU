from tqdm import tqdm
import pandas as pd
import torch
import os
from dotenv import load_dotenv
from ctc_forced_aligner import (
    load_audio,
    load_alignment_model,
    generate_emissions,
    preprocess_text,
    get_alignments,
    get_spans,
    postprocess_results,
)
from silero_vad import load_silero_vad, read_audio, get_speech_timestamps

load_dotenv('/workspace/.env')

'''# Fichiers de test
input_audio_path = "/workspace/data/benchmark/US-benchmark-CS/long/INTERVIEWS/audio/SPEAKER_001_INTERVIEWS_0023.WAV"
input_text_path = "/workspace/test_seg/transcript.txt"
output_srt_path = "/workspace/test_seg/test.srt"
output_vtt_path = "/workspace/test_seg/test.vtt"
reco_id = input_audio_path.split('/')[-1].rsplit('.', 1)[0]'''

# ==========================================
# 0. PRÉPARATION ET FONCTIONS UTILES
# ==========================================

def format_time(seconds: float) -> str:
    """Convertit des secondes en format MM:SS.ms (ex: 33.84 -> 00:33.840)"""
    minutes = int(seconds // 60)
    secs = seconds % 60
    return f"{minutes:02d}:{secs:06.3f}"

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

    reco_id = row['reco_id']
    audio_path = row['path']
    transcription = row['transcription']
    audio_category = row['audio_category']
    audio_clip = row['audio_clip']
    path_exists = row['path_exists']
    split = row['split']
    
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
                
        if not mots_du_segment: continue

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

    # --- Étape 3 : Filtrage (AVEC DEBUG) ---
    if debug:
        print("\n" + "-"*80)
        print(" ANALYSE DES REJETS / ACCEPTATIONS ".center(80))
        print("-"*80)

    for chunk in chunks_fusionnes:
        if not chunk: continue
        
        start_chunk = max(0, chunk[0]['start'] - pad_sec)
        end_chunk = chunk[-1]['end'] + pad_sec
        duree = end_chunk - start_chunk
        
        scores = [m.get('score', 0) for m in chunk]
        score_moyen = sum(scores) / len(scores) if scores else 0
        texte_chunk = " ".join([m['text'] for m in chunk]).strip()
        
        # Affichage du test en cours
        if debug:
            print(f"🔍 Segment candidat [{format_time(start_chunk)} -> {format_time(end_chunk)}] | Durée: {duree:.2f}s | Score: {score_moyen:.3f}")
            print(f"   Texte: {texte_chunk[:50]}...")
            
        # Filtrage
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
        utt_id = f"{reco_id}_{start_ms:06d}_{end_ms:06d}"
        
        if debug: print(f"   ✅ ACCEPTÉ : {utt_id}\n")
        
        segments_data.append({
            'utt_id': utt_id,
            'reco_id': reco_id,
            'start': round(start_chunk, 3),
            'end': round(end_chunk, 3),
            'duration': round(duree, 3),
            'transcription': texte_chunk,
            'path':audio_path,
            'audio_category':audio_category,
            'audio_clip':audio_clip,
            'path_exists':path_exists,
            'split':split
        })

    return segments_data


def segment_audio(config: dict):
    """Segmentation de l'audio et transcription par CTC+VAD avec barre de progression."""
    DATASETS = config.get("DATASETS", [])
    DATASET_PATH = config.get("DATASET_PATH", "")

    SAMPLE_RATE = config.get('AUDIO')['SAMPLE_RATE']
    MIN_AUDIO_DURATION = config.get('AUDIO')['MIN_AUDIO_DURATION']
    MAX_AUDIO_DURATION = config.get('AUDIO')['MAX_AUDIO_DURATION']
    MAX_SILENCE_SEGMENT = config.get('AUDIO')['MAX_SILENCE_SEGMENT']
    
    # 1. CHARGEMENT DES MODÈLES (UNE SEULE FOIS HORS DE LA BOUCLE DATASETS)
    print("Chargement des modèles en mémoire (VAD + CTC)...")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    language = "urd" 

    vad_model = load_silero_vad()
    alignment_model, alignment_tokenizer = load_alignment_model(
        device,
        dtype=torch.float16 if device == "cuda" else torch.float32,
    )

    for dataset in DATASETS:
        metadata = os.path.join(DATASET_PATH, f"metadata_{dataset}.csv")
        
        if not os.path.exists(metadata):
            print(f"Fichier introuvable : {metadata}. Ignoré.")
            continue

        print(f"\n--- Traitement du dataset : {dataset} ---")
        df = pd.read_csv(metadata)

        # Mode test & sous-échantillonnage
        MODE_TEST = False  # Passer à False pour la production
        
        #df = df.iloc[:10000]    # <---- test sur 10000

        all_segmented_rows = []

        # ==========================================
        # 2. BOUCLE DE TRAITEMENT AVEC BARRE TQDM
        # ==========================================
        # disable=MODE_TEST désactive la barre pendant le debug pour éviter de polluer l'affichage
        pbar = tqdm(
            df.iterrows(), 
            total=len(df), 
            desc=f"[{dataset}] Audio", 
            disable=MODE_TEST,
            unit="fichier"
        )

        for index, row in pbar:
            reco_id = row.get('reco_id', f'audio_{index}')
            audio_path = row.get('path', '')
            transcription = row.get('transcription', '')

            # En mode test, on garde le print explicite
            if MODE_TEST:
                print(f"\n[{index+1}/{len(df)}] Traitement de {reco_id}...")

            try:
                # VAD
                wav = read_audio(audio_path)
                duration = len(wav) / SAMPLE_RATE

                # --- AUDIOS DE MOINS DE 10 SECONDES : CONSERVÉS TELS QUELS ---
                if duration < MAX_AUDIO_DURATION:
                    start_ms = 0
                    end_ms = int(duration * 100)
                    utt_id = f"{reco_id}_{start_ms:06d}_{end_ms:06d}"

                    all_segmented_rows.append({
                        'utt_id': utt_id,
                        'reco_id': reco_id,
                        'start': 0.0,
                        'end': round(duration, 3),
                        'duration': round(duration, 3),
                        'transcription': transcription,
                        'path': audio_path,
                        'audio_category': row.get('audio_category', ''),
                        'audio_clip': row.get('audio_clip', ''),
                        'path_exists': row.get('path_exists', ''),
                        'split': row.get('split', '')
                    })

                    if MODE_TEST:
                        print(f"⚡ {reco_id} ({duration:.2f}s) : Conservé tel quel sans découpe.")
                    else:
                        pbar.set_postfix({"Segments générés": len(all_segmented_rows)})

                    continue  # Passe au fichier suivant sans exécuter le VAD et le CTC

                speech_timestamps = get_speech_timestamps(wav, vad_model, return_seconds=False)

                if not speech_timestamps:
                    if MODE_TEST:
                        print(f"⚠️ Aucune parole détectée dans {reco_id}.")
                    continue

                # CTC Alignment
                audio_waveform = load_audio(audio_path, alignment_model.dtype, alignment_model.device)
                emissions, stride = generate_emissions(alignment_model, audio_waveform, batch_size=16)
                
                tokens_starred, text_starred = preprocess_text(transcription, romanize=True, language=language)
                segments, scores, blank_token = get_alignments(emissions, tokens_starred, alignment_tokenizer)
                
                spans = get_spans(tokens_starred, segments, blank_token)
                word_timestamps = postprocess_results(text_starred, spans, stride, scores)

                if MODE_TEST:
                    afficher_vad_et_transcription(speech_timestamps, word_timestamps)

                # Segmentation
                segments_extraits = preparer_donnees_espnet(
                    vad_timestamps=speech_timestamps, 
                    ctc_timestamps=word_timestamps, 
                    row=row,
                    sample_rate=SAMPLE_RATE,
                    max_duration=MAX_AUDIO_DURATION, 
                    min_duration=MIN_AUDIO_DURATION, 
                    max_gap_silence=MAX_SILENCE_SEGMENT,
                    debug=MODE_TEST,
                )
                
                all_segmented_rows.extend(segments_extraits)

                if MODE_TEST:
                    print(f"Bilan pour {reco_id} : {len(segments_extraits)} segments valides sauvegardés.")
                    reponse = input("\nContinuer avec le fichier suivant ? (o/n) : ")
                    if reponse.lower() != 'o':
                        break
                else:
                    # Met à jour un compteur dynamique à droite de la barre
                    pbar.set_postfix({"Segments générés": len(all_segmented_rows)})

            except Exception as e:
                err_msg = f"❌ Erreur sur {reco_id} : {e}"
                if MODE_TEST:
                    print(err_msg)
                else:
                    # tqdm.write évite de casser la barre de progression en cas d'erreur
                    tqdm.write(err_msg)

        # ==========================================
        # 3. CRÉATION ET SAUVEGARDE DU CSV
        # ==========================================
        df = pd.DataFrame(all_segmented_rows)
        print(f"✅ Traitement terminé pour {dataset} : {len(df)} segments générés au total.")

        if not df.empty:
            df.to_csv(metadata, index=False)
            print(f"💾 Fichier sauvegardé sous : {metadata}")