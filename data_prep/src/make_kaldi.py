import os
from tqdm import tqdm
import pandas as pd
from pathlib import Path


def get_transcriptions_by_language(transcription: str):
    ur, en = [], []
    for word in transcription.split():
        if any('\u0600' <= char <= '\u06FF' for char in word):
            ur.append(word)
        else:
            en.append(word)
    return " ".join(ur), " ".join(en)

def create_kaldi_files(entries: dict, output_dir: str):
    """Create Kaldi files (wav.scp, segments, text, utt2spk, utt2dur) in the specified output directory."""
    os.makedirs(output_dir, exist_ok=True)

    filenames = ['wav.scp', 'segments', 'text', 'utt2spk', 'spk2utt', 'utt2dur', 'train_bpe_ur', 'train_bpe_en']

    for filename in filenames:
        if filename not in entries or not entries[filename]:
            continue
            
        filepath = os.path.join(output_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            if filename in ['train_bpe_ur', 'train_bpe_en']:
                for transcription in entries[filename]:
                    f.write(f'{transcription}\n')
            else:
                for utt_id, value in entries[filename].items():
                    # Formate correctement les tuples (reco_id, start, end) pour le fichier segments
                    if isinstance(value, tuple):
                        value_str = " ".join(map(str, value))
                        f.write(f'{utt_id} {value_str}\n')
                    else:
                        f.write(f'{utt_id} {value}\n')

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

        if split_df.empty:
            output_subdir = os.path.join(output_dir, current_split)
            os.makedirs(output_subdir, exist_ok=True)
            continue

        if 'audio_clip' in split_df.columns:
            split_df.sort_values(by='audio_clip', inplace=True)

        output_subdir = os.path.join(output_dir, current_split)
        os.makedirs(output_subdir, exist_ok=True)

        # Correction de la structure du dictionnaire entries
        entries = {
            'wav.scp': {},
            'segments': {},
            'text': {},
            'utt2spk': {},
            'spk2utt': {},
            'utt2dur': {},
            'train_bpe_ur': [],
            'train_bpe_en': []
        }

        for _, row in tqdm(split_df.iterrows(), total=split_df.shape[0], desc=f'Processing {current_split}', leave=False):
            utt_id = str(row.get('audio_clip', '')).rsplit('.', 1)[0]
            audio_path = str(row.get('path', ''))
            transcription = str(row.get('transcription', ''))
            speaker_id = str(row.get('reco_id', ''))
            duration = str(row.get('duration', ''))
            start = str(row.get('start', ''))
            end = str(row.get('end', ''))
            transcription_ur, transcription_en = get_transcriptions_by_language(transcription)

            if not utt_id:
                continue

            entries['wav.scp'][speaker_id] = audio_path
            entries['segments'][utt_id] = (speaker_id, start, end)
            entries['text'][utt_id] = transcription
            entries['utt2spk'][utt_id] = speaker_id
            entries['spk2utt'][speaker_id] = utt_id
            entries['utt2dur'][utt_id] = duration

            if transcription_ur.strip():
                entries['train_bpe_ur'].append(transcription_ur)
            if transcription_en.strip():
                entries['train_bpe_en'].append(transcription_en)

        create_kaldi_files(entries, output_subdir)
        print(f'Created files in {output_subdir} ({len(entries["segments"])} utterances)')


def make_kaldi(config: dict):
    # Correction dataset
    if os.path.exists('/workspace/data/benchmark/US-benchmark-Std/short/FILM/audio/SPEAKER_03_FILM_0148.WAV'):
        os.rename('/workspace/data/benchmark/US-benchmark-Std/short/FILM/audio/SPEAKER_03_FILM_0148.WAV',
                  '/workspace/data/benchmark/US-benchmark-Std/short/FILM/audio/SPEAKER_999_FILM_0148.WAV')

    DATASETS = config.get("DATASETS", [])
    DATASET_PATH = Path(config.get("DATASET_PATH", "."))

    TRAIN = str(config.get("TRAIN", "."))
    VALID = str(config.get("VALID", "."))
    TEST = str(config.get("TEST", "."))

    SPLITS = {dataset: [] for dataset in DATASETS}

    for dataset in DATASETS:
        if dataset == TRAIN:
            SPLITS[dataset].append('train')
        if dataset == VALID:
            SPLITS[dataset].append('valid')
        if dataset == TEST:
            SPLITS[dataset].append('test')

    ESPNET_DATASET_PATH = config.get("ESPNET_DATASET_PATH")

    for dataset in DATASETS:
        splits = SPLITS[dataset]

        os.makedirs(ESPNET_DATASET_PATH, exist_ok=True)
        for sub in splits:
            os.makedirs(os.path.join(ESPNET_DATASET_PATH, sub), exist_ok=True)

        print(f'Processing dataset for output directory: {ESPNET_DATASET_PATH}')

        metadata_file = os.path.join(DATASET_PATH, f"metadata_{dataset}.csv")
        
        if not os.path.exists(metadata_file):
            print(f"Fichier introuvable : {metadata_file}. Ignoré.")
            continue
            
        try:
            df = pd.read_csv(metadata_file)
        except FileNotFoundError:
            print(f"Metadata file not found: {metadata_file}. Skipping {dataset}.")
            continue
        
        process_data(metadata=df, output_dir=ESPNET_DATASET_PATH, splits=splits)