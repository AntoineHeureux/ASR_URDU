import os
from collections import defaultdict
from tqdm import tqdm
import pandas as pd
from pathlib import Path

# Fichiers indexés par une clé : écrits triés par clé (exigence de Kaldi/ESPnet)
KALDI_FILES = ['wav.scp', 'segments', 'text', 'utt2spk', 'spk2utt', 'utt2dur']
# Fichiers de texte brut pour l'entraînement BPE (une ligne = une transcription)
BPE_FILES = ['train_bpe_ur', 'train_bpe_en']


def get_transcriptions_by_language(transcription: str):
    ur, en = [], []
    for word in transcription.split():
        if any('\u0600' <= char <= '\u06FF' for char in word):
            ur.append(word)
        else:
            en.append(word)
    return " ".join(ur), " ".join(en)

def create_kaldi_files(entries: dict, output_dir: str):
    """Create Kaldi files (wav.scp, segments, text, utt2spk, spk2utt, utt2dur) in the specified output directory.
    Chaque fichier est trié par clé. Le tri des str Python suit l'ordre des points de code,
    identique à l'ordre des octets UTF-8, donc équivalent à `LC_ALL=C sort`."""
    os.makedirs(output_dir, exist_ok=True)

    for filename in KALDI_FILES:
        filepath = os.path.join(output_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            for key in sorted(entries[filename]):
                value = entries[filename][key]
                if isinstance(value, list):      # spk2utt : liste des utt_id du locuteur, triée
                    value = " ".join(sorted(value))
                elif isinstance(value, tuple):   # segments : (audio_id, start, end)
                    value = " ".join(map(str, value))
                f.write(f'{key} {value}\n')

    for filename in BPE_FILES:
        filepath = os.path.join(output_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            for transcription in entries[filename]:
                f.write(f'{transcription}\n')

def process_data(metadata: pd.DataFrame, output_dir: str, splits: list):
    """Process the given metadata DataFrame and write Kaldi files into
    subdirectories named by `splits` (e.g. 'train', 'test', 'valid').
    """
    if not splits:
        return

    for current_split in splits:
        if 'split' in metadata.columns:
            if 'path_exists' in metadata.columns:
                mask = (metadata['split'].astype(str).str.lower() == current_split.lower()) & (metadata['path_exists'] == True)
            else:
                mask = (metadata['split'].astype(str).str.lower() == current_split.lower())
            split_df = metadata[mask].copy()
        else:
            split_df = metadata.copy()

        # Ordre déterministe pour train_bpe_ur / train_bpe_en (les autres fichiers sont triés à l'écriture)
        split_df.sort_values(by='utt_id', inplace=True)

        output_subdir = os.path.join(output_dir, current_split)
        os.makedirs(output_subdir, exist_ok=True)

        entries = {
            'wav.scp': {},
            'segments': {},
            'text': {},
            'utt2spk': {},
            'spk2utt': defaultdict(list),
            'utt2dur': {},
            'train_bpe_ur': [],
            'train_bpe_en': []
        }

        for _, row in tqdm(split_df.iterrows(), total=split_df.shape[0], desc=f'Processing {current_split}', leave=False):
            audio_id = str(row.get('audio_id', ''))
            utt_id = str(row.get('utt_id', ''))
            path = str(row.get('path', ''))
            transcription = str(row.get('transcription', ''))
            speaker_id = str(row.get('speaker_id', ''))
            duration = str(row.get('duration', ''))
            start = str(row.get('start', ''))
            end = str(row.get('end', ''))
            transcription_ur, transcription_en = get_transcriptions_by_language(transcription)

            entries['wav.scp'][audio_id] = path
            entries['segments'][utt_id] = (audio_id, start, end)
            entries['text'][utt_id] = transcription
            entries['utt2spk'][utt_id] = speaker_id
            entries['spk2utt'][speaker_id].append(utt_id)  # tous les énoncés du locuteur (et non le dernier seulement)
            entries['utt2dur'][utt_id] = duration

            if transcription_ur.strip():
                entries['train_bpe_ur'].append(transcription_ur)
            if transcription_en.strip():
                entries['train_bpe_en'].append(transcription_en)

        # Kaldi exige que trier par utt_id donne le même ordre que trier par (speaker_id, utt_id).
        # Cela peut échouer si un speaker_id est le préfixe d'un autre (ex. SPK_1 et SPK_10).
        utt2spk = entries['utt2spk']
        utts = sorted(utt2spk)
        if utts != sorted(utts, key=lambda u: (utt2spk[u], u)):
            print(f'⚠️  [{current_split}] tri par utt_id différent du tri par speaker_id : '
                  f'utiliser "-" comme séparateur entre speaker_id et utt_id (au lieu de "_").')

        create_kaldi_files(entries, output_subdir)
        print(f'Created files in {output_subdir} ({len(entries["segments"])} utterances)')

def make_kaldi(config: dict):
    # Correction dataset
    if os.path.exists('/workspace/data/benchmark/US-benchmark-Std/short/FILM/audio/SPEAKER_03_FILM_0148.WAV'):
        os.rename('/workspace/data/benchmark/US-benchmark-Std/short/FILM/audio/SPEAKER_03_FILM_0148.WAV',
                  '/workspace/data/benchmark/US-benchmark-Std/short/FILM/audio/SPEAKER_999_FILM_0148.WAV')

    DATASET_PATH = Path(config.get("DATASET_PATH", "."))
    ESPNET_DATASET_PATH = config.get("ESPNET_DATASET_PATH")

    splits = ['train', 'valid', 'test']

    os.makedirs(ESPNET_DATASET_PATH, exist_ok=True)
    for sub in splits:
        os.makedirs(os.path.join(ESPNET_DATASET_PATH, sub), exist_ok=True)

    print(f'Processing dataset for output directory: {ESPNET_DATASET_PATH}')

    metadata_file = os.path.join(DATASET_PATH, "metadata.csv")

    if not os.path.exists(metadata_file):
        print(f"Fichier introuvable : {metadata_file}.")
        return

    df = pd.read_csv(metadata_file)
    process_data(metadata=df, output_dir=ESPNET_DATASET_PATH, splits=splits)