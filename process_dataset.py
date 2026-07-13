import os
from tqdm import tqdm
import pandas as pd

# Configuration for datasets. SPLITS are the target Kaldi subfolders (lowercase)
DATASETS = {
    'corpus': {
        'OUTPUT_DIR': r'kaldi',
        'METADATA': 'metadata_corpus.csv',
        'SPLITS': ['train', 'valid'],
    },
    'benchmark': {
        'OUTPUT_DIR': r'kaldi',
        'METADATA': 'metadata_benchmark.csv',
        'SPLITS': ['test'],
    },
}

def create_kaldi_files(entries, output_dir):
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


def process_data(metadata, output_dir, splits):
    """Process the given metadata DataFrame and write Kaldi files into
    subdirectories named by `splits` (e.g. 'train', 'test', 'valid').
    If the metadata contains a `Split` column, matching is case-insensitive.
    """
    if not splits:
        return

    for current_split in splits:
        # If metadata contains a Split column, filter rows for the current split (case-insensitive)
        if 'Split' in metadata.columns:
            mask = metadata['Split'].astype(str).str.strip().str.lower() == str(current_split).lower()
        else:
            # If there's no Split column, process the entire metadata for the first split only
            mask = slice(None)

        split_df = metadata[mask].copy()
        if split_df.empty:
            # still ensure the directory exists (empty split)
            output_subdir = os.path.join(output_dir, current_split)
            os.makedirs(output_subdir, exist_ok=True)
            continue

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


if __name__ == '__main__':
    for dataset in ['corpus', 'benchmark']:
        cfg = DATASETS[dataset]
        output_dir = cfg['OUTPUT_DIR']
        metadata_path = cfg['METADATA']
        splits = cfg.get('SPLITS', []) or []

        # Ensure base output dir and the standard kaldi subdirs exist
        os.makedirs(output_dir, exist_ok=True)
        for sub in ['train', 'test', 'valid']:
            os.makedirs(os.path.join(output_dir, sub), exist_ok=True)

        print(f'Processing dataset for output directory: {output_dir}')

        try:
            df = pd.read_csv(metadata_path, dtype=str)
        except FileNotFoundError:
            print(f"Metadata file not found: {metadata_path}. Skipping {dataset}.")
            continue

        process_data(metadata=df, output_dir=output_dir, splits=splits)
