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

load_dotenv()  # Charger les variables d'environnement depuis le fichier .env

# Fichiers de test
input_audio_path = "/workspace/data/benchmark/US-benchmark-CS/long/INTERVIEWS/audio/SPEAKER_001_INTERVIEWS_0023.WAV"
input_text_path = "/workspace/test_seg/transcript.txt"
output_srt_path = "/workspace/test_seg/test.srt"
output_vtt_path = "/workspace/test_seg/test.vtt"
reco_id = input_audio_path.split('/')[-1].rsplit('.', 1)[0]

def format_time(seconds: float) -> str:
    """Convertit des secondes en format MM:SS.ms (ex: 33.84 -> 00:33.840)"""
    minutes = int(seconds // 60)
    secs = seconds % 60
    return f"{minutes:02d}:{secs:06.3f}"

def afficher_vad_et_transcription(vad_timestamps, ctc_timestamps, sample_rate=16000):
    """
    Combine l'affichage du VAD et du CTC en imbriquant les mots dans leurs segments VAD respectifs.
    """
    if not vad_timestamps:
        print("Aucun segment VAD détecté.")
        return

    # 1. Convertir les timestamps VAD en secondes s'ils sont en samples
    vad_segments_sec = []
    is_seconds = isinstance(vad_timestamps[0]['start'], float)

    for i, seg in enumerate(vad_timestamps):
        start_sec = seg['start'] if is_seconds else seg['start'] / sample_rate
        end_sec = seg['end'] if is_seconds else seg['end'] / sample_rate
        vad_segments_sec.append({'id': i + 1, 'start': start_sec, 'end': end_sec})

    print("\n" + "="*80)
    print(" ALIGNEMENT COMBINÉ : VAD + TRANSCRIPTION (CTC)".center(80))
    print("="*80)

    # Garder une trace des mots déjà affichés pour trouver ceux qui sont "hors VAD"
    mots_assignes = set()

    for vad in vad_segments_sec:
        duree = vad['end'] - vad['start']
        print(f"\n▶ [VAD Segment {vad['id']}] {format_time(vad['start'])} --> {format_time(vad['end'])} (Durée : {duree:.2f}s)")
        print("-" * 80)
        print(f"{'Début':<12} | {'Fin':<12} | {'Score':<8} | Texte")
        print("-" * 80)

        mots_dans_segment = []
        for i, mot in enumerate(ctc_timestamps):
            # On utilise le milieu du mot pour voir s'il appartient à ce segment VAD
            # (avec une petite tolérance de 0.1s pour les limites)
            mot_mid = (mot['start'] + mot['end']) / 2
            if (vad['start'] - 0.1) <= mot_mid <= (vad['end'] + 0.1):
                if i not in mots_assignes:
                    mots_dans_segment.append(mot)
                    mots_assignes.add(i)

        if not mots_dans_segment:
            print(f"{'--:--.---':<12} | {'--:--.---':<12} | {'-':<8} | (Aucun texte aligné par le CTC ici)")
        else:
            # On affiche aussi une phrase complète reconstituée pour faciliter la lecture
            phrase = " ".join([m['text'] for m in mots_dans_segment])
            print(f"[{phrase}]\n")
            
            for mot in mots_dans_segment:
                score = mot.get('score', 0.0)
                print(f"{format_time(mot['start']):<12} | {format_time(mot['end']):<12} | {score:<8.3f} | {mot['text']}")

    # 2. Gérer les mots orphelins (alignés par CTC mais rejetés par VAD)
    mots_hors_vad = [mot for i, mot in enumerate(ctc_timestamps) if i not in mots_assignes]
    if mots_hors_vad:
        print("\n\n" + "!"*80)
        print(" ATTENTION : Mots détectés HORS des segments VAD".center(80))
        print("!"*80)
        print(f"{'Début':<12} | {'Fin':<12} | {'Score':<8} | Texte")
        print("-" * 80)
        for mot in mots_hors_vad:
            score = mot.get('score', 0.0)
            print(f"{format_time(mot['start']):<12} | {format_time(mot['end']):<12} | {score:<8.3f} | {mot['text']}")

    print("\n" + "="*80 + "\n")

def preparer_donnees_espnet(
    vad_timestamps, 
    ctc_timestamps, 
    reco_id,
    output_dir,
    max_duration=15.0, 
    min_duration=2.0, 
    max_gap_silence=1, # Silence max (en sec) autorisé pour fusionner deux segments
    pad_sec=0.15,
    min_score_threshold=-1.0, # Score négatif (log-probilité)
    sample_rate=16000):
    """
    Génère les fichiers 'segments' et 'text' pour ESPnet basés sur l'alignement VAD+CTC.
    Fusionne automatiquement les segments courts si la pause entre eux est courte.
    """
    os.makedirs(output_dir, exist_ok=True)
    
    segments_file = open(os.path.join(output_dir, "segments"), "a", encoding="utf-8")
    text_file = open(os.path.join(output_dir, "text"), "a", encoding="utf-8")
    
    is_seconds = isinstance(vad_timestamps[0]['start'], float)
    mots_assignes = set()
    
    # -------------------------------------------------------------------------
    # ÉTAPE 1 : Extraire tous les sous-chunks bruts à partir du VAD
    # -------------------------------------------------------------------------
    tous_les_chunks_bruts = []

    for vad in vad_timestamps:
        vad_start = vad['start'] if is_seconds else vad['start'] / sample_rate
        vad_end = vad['end'] if is_seconds else vad['end'] / sample_rate
        
        # Récupérer les mots appartenant à ce segment VAD
        mots_du_segment = []
        for i, mot in enumerate(ctc_timestamps):
            mot_mid = (mot['start'] + mot['end']) / 2
            if (vad_start - 0.2) <= mot_mid <= (vad_end + 0.2) and i not in mots_assignes:
                mots_du_segment.append(mot)
                mots_assignes.add(i)
                
        if not mots_du_segment:
            continue

        # Sous-segmentation si la durée dépasse max_duration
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
        print(f"⚠️ Aucun mot aligné trouvé pour {reco_id}.")
        segments_file.close()
        text_file.close()
        return

    # -------------------------------------------------------------------------
    # ÉTAPE 2 : Fusionner les chunks adjacents si le silence inter-chunk est court
    # -------------------------------------------------------------------------
    chunks_fusionnes = []
    chunk_en_cours = tous_les_chunks_bruts[0]

    for suivant in tous_les_chunks_bruts[1:]:
        debut_suivant = suivant[0]['start']
        fin_courant = chunk_en_cours[-1]['end']
        
        silence_gap = debut_suivant - fin_courant
        duree_potentielle = suivant[-1]['end'] - chunk_en_cours[0]['start']

        # Condition de fusion : silence court ET durée totale <= max_duration
        if silence_gap <= max_gap_silence and duree_potentielle <= max_duration:
            chunk_en_cours.extend(suivant) # On fusionne
        else:
            chunks_fusionnes.append(chunk_en_cours)
            chunk_en_cours = suivant

    chunks_fusionnes.append(chunk_en_cours) # Ajouter le dernier chunk

    # -------------------------------------------------------------------------
    # ÉTAPE 3 : Filtrage final (Qualité + Durée min) et Écriture
    # -------------------------------------------------------------------------
    chunk_index = 0

    for chunk in chunks_fusionnes:
        if not chunk: continue
        
        start_chunk = max(0, chunk[0]['start'] - pad_sec)
        end_chunk = chunk[-1]['end'] + pad_sec
        duree = end_chunk - start_chunk
        
        # 1. Vérification de la durée minimale (si le segment est resté isolé)
        if duree < min_duration or duree > max_duration + 1.0:
            continue
            
        # 2. Vérification de la qualité des mots (Score moyen CTC)
        scores = [m.get('score', 0) for m in chunk]
        score_moyen = sum(scores) / len(scores) if scores else 0
        
        if score_moyen < min_score_threshold:
            continue
            
        # 3. Formatage et écriture ESPnet / Kaldi
        texte_chunk = " ".join([m['text'] for m in chunk]).strip()
        
        start_ms = int(start_chunk * 100)
        end_ms = int(end_chunk * 100)
        utt_id = f"{reco_id}_{start_ms:06d}_{end_ms:06d}"
        
        segments_file.write(f"{utt_id} {reco_id} {start_chunk:.3f} {end_chunk:.3f}\n")
        text_file.write(f"{utt_id} {texte_chunk}\n")
        
        chunk_index += 1

    segments_file.close()
    text_file.close()
    print(f"✅ {chunk_index} segments de haute qualité (après fusion) générés pour {reco_id} !")

# ==========================================
# 1. EXÉCUTION DU VAD
# ==========================================
print("Chargement de Silero VAD...")
model = load_silero_vad()
wav = read_audio(input_audio_path)
speech_timestamps = get_speech_timestamps(
    wav,
    model,
    return_seconds=False,  
)

# ==========================================
# 2. EXÉCUTION DU CTC
# ==========================================
print("Chargement de CTC Forced Aligner...")
language = "urd" 
device = "cuda" if torch.cuda.is_available() else "cpu"
batch_size = 16

alignment_model, alignment_tokenizer = load_alignment_model(
    device,
    dtype=torch.float16 if device == "cuda" else torch.float32,
)

audio_waveform = load_audio(input_audio_path, alignment_model.dtype, alignment_model.device)

with open(input_text_path, "r", encoding="utf-8") as f:
    lines = f.readlines()
text = "".join(line for line in lines).replace("\n", " ").strip()

print("Génération de l'alignement...")
emissions, stride = generate_emissions(alignment_model, audio_waveform, batch_size=batch_size)

tokens_starred, text_starred = preprocess_text(text, romanize=True, language=language)

segments, scores, blank_token = get_alignments(emissions, tokens_starred, alignment_tokenizer)

spans = get_spans(tokens_starred, segments, blank_token)
word_timestamps = postprocess_results(text_starred, spans, stride, scores)

# ==========================================
# 3. AFFICHAGE COMBINÉ FINAL
# ==========================================

afficher_vad_et_transcription(speech_timestamps, word_timestamps)

# ==========================================
# 4. GENERER FICHIER KALDI
# ==========================================

preparer_donnees_espnet(
    vad_timestamps=speech_timestamps, 
    ctc_timestamps=word_timestamps, 
    reco_id=reco_id,
    output_dir="/workspace/test_seg/kaldi"
)