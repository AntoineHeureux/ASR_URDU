import os
from tqdm import tqdm
import pandas as pd
from pathlib import Path



def create_kaldi_files(entries: dict, output_dir: str):
    """Create Kaldi files (wav.scp, text, utt2spk, utt2dur) in the specified output directory."""
    os.makedirs(output_dir, exist_ok=True)

    for filename, values in {
        'wav.scp': entries['wav.scp'],
        'text': entries['text'],
        'utt2spk': entries['utt2spk'],
        'utt2dur': entries['utt2dur'],
    }.items():
        with open(os.path.join(output_dir, filename), 'w', encoding='utf-8') as f:
            for utt_id, value in values.items():
                f.write(f'{utt_id} {value}\n')


def process_data(metadata: pd.DataFrame, output_dir: str, splits: list):
    """Process the given metadata DataFrame and write Kaldi files into
    subdirectories named by `splits` (e.g. 'train', 'test', 'valid').
    If the metadata contains a `Split` column, matching is case-insensitive.
    """
    if not splits:
        return

    for current_split in splits:
        # If metadata contains a Split column, filter rows for the current split (case-insensitive)
        if 'Split' in metadata.columns:
            if 'Path_exists' in metadata.columns:
                mask = (metadata['Split'] == current_split.lower()) & (metadata['Path_exists'] == True)
            else:
                mask = (metadata['Split'] == current_split.lower())
            split_df = metadata[mask].copy()
        else:
            # If there's no Split column, process the entire metadata for the first split only
            split_df = metadata.copy()

        if split_df.empty:
            # still ensure the directory exists (empty split)
            output_subdir = os.path.join(output_dir, current_split)
            os.makedirs(output_subdir, exist_ok=True)
            continue

        # order ids by Audio_Clip to ensure consistent ordering
        split_df.sort_values(by='Audio_Clip', inplace=True)

        output_subdir = os.path.join(output_dir, current_split)
        os.makedirs(output_subdir, exist_ok=True)
        entries = {
            'wav.scp': {},
            'text': {},
            'utt2spk': {},
            'utt2dur': {},
        }

        for _, row in tqdm(split_df.iterrows(), total=split_df.shape[0], desc=f'Processing {current_split}', leave=False):
            utt_id = str(row.get('Audio_Clip', '')).rsplit('.', 1)[0]
            audio_path = str(row.get('Path', ''))
            transcription = str(row.get('Transcription', ''))
            speaker_id = str(row.get('Speaker_id', ''))
            duration = str(row.get('Duration_seconds', ''))

            if not utt_id:
                continue

            entries['wav.scp'][utt_id] = audio_path
            entries['text'][utt_id] = transcription
            entries['utt2spk'][utt_id] = speaker_id
            entries['utt2dur'][utt_id] = duration

        create_kaldi_files(entries, output_subdir)
        print(f'Created files in {output_subdir} ({len(entries["wav.scp"])}) utterances')


def make_kaldi(config:dict):
    # correction dataset
    if os.path.exists('/workspace/data/benchmark/US-benchmark-Std/short/FILM/audio/SPEAKER_03_FILM_0148.WAV'):
        os.rename('/workspace/data/benchmark/US-benchmark-Std/short/FILM/audio/SPEAKER_03_FILM_0148.WAV',
                  '/workspace/data/benchmark/US-benchmark-Std/short/FILM/audio/SPEAKER_999_FILM_0148.WAV')

    DATASETS = config.get("DATASETS", [])
    DATASET_PATH = Path(config.get("DATASET_PATH", "."))

    # Get dataset name for each datat splits
    TRAIN = str(config.get("TRAIN", "."))
    VALID = str(config.get("VALID", "."))
    TEST = str(config.get("TEST", "."))

    SPLITS = {dataset: [] for dataset in DATASETS}

    # Remplir le dictionnaire
    for dataset in DATASETS:
        if dataset == TRAIN:
            SPLITS[dataset].append('train')
        if dataset == VALID:
            SPLITS[dataset].append('valid')
        if dataset == TEST:
            SPLITS[dataset].append('test')

    print(SPLITS)

    # Configuration for datasets. SPLITS are the target Kaldi subfolders (lowercase)
    ESPNET_DATASET_PATH = config.get("ESPNET_DATASET_PATH")

    for dataset in DATASETS:
        splits = SPLITS[dataset]

        # Ensure base output dir and the standard kaldi subdirs exist
        os.makedirs(ESPNET_DATASET_PATH, exist_ok=True)
        for sub in splits:
            os.makedirs(os.path.join(ESPNET_DATASET_PATH, sub), exist_ok=True)

        print(f'Processing dataset for output directory: {ESPNET_DATASET_PATH}')

        try:
            metadata = os.path.join(DATASET_PATH, f"metadata_{dataset}.csv")
                    
            if not os.path.exists(metadata):
                print(f"Fichier introuvable : {metadata}. Ignoré.")
                continue
            
            df = pd.read_csv(metadata)
        except FileNotFoundError:
            print(f"Metadata file not found: {metadata}. Skipping {dataset}.")
            continue
        
        process_data(metadata=df, output_dir=ESPNET_DATASET_PATH, splits=splits)
