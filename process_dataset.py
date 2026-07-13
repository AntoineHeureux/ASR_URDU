import os
from tqdm import tqdm
import pandas as pd

input = {'corpus' : {
                    'OUTPUT_DIR' : r'kaldi\corpus',
                    'METADATA' : 'metadata_corpus.csv'
                    },
        'benchmark' : {
                    'OUTPUT_DIR' : r'kaldi\benchmark',
                    'METADATA' : 'metadata_benchmark.csv'
                    }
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

def process_data(metadata, output_dir, split=True):
    if split and 'Split' in metadata.columns:
        split_values = sorted({str(x).strip() for x in metadata['Split'].dropna() if str(x).strip()})
    elif split:
        split_values = ['Train', 'Validation']
    else:
        split_values = [None]

    sub_datasets = metadata['data'].dropna().astype(str).unique().tolist()

    for current_split in split_values:
        for sub_dataset in sub_datasets:
            mask = (metadata['data'].astype(str) == sub_dataset)
            if split and 'Split' in metadata.columns:
                mask &= (metadata['Split'].astype(str).str.strip() == str(current_split))

            sub_df = metadata[mask].copy()

            if sub_df.empty:
                continue

            output_subdir = os.path.join(output_dir, sub_dataset, str(current_split) if split else 'all')
            os.makedirs(output_subdir, exist_ok=True)
            entries = {
                'wav.scp': {},
                'text': {},
                'utt2spk': {},
                'utt2dur': {},
            }

            for _, row in tqdm(sub_df.iterrows(), total=sub_df.shape[0], desc=f'Processing {sub_dataset} - {current_split if split else "all"}', leave=False):
                utt_id = str(row['Audio_Clip']).rsplit('.', 1)[0]
                audio_path = str(row['Path'])
                transcription = str(row['Transcription'])
                speaker_id = str(row['Speaker_id'])
                duration = str(row['Duration_seconds'])

                entries['wav.scp'][utt_id] = audio_path
                entries['text'][utt_id] = transcription
                entries['utt2spk'][utt_id] = speaker_id
                entries['utt2dur'][utt_id] = duration

            create_kaldi_files(entries, output_subdir)
            print(f'Created files in {output_subdir} ({len(entries["wav.scp"])} utterances)')


if __name__ == '__main__':
    for dataset in ['corpus', 'benchmark']:
        output_dir = input[dataset]['OUTPUT_DIR']
        metadata_path = input[dataset]['METADATA']
        os.makedirs(output_dir, exist_ok=True)
        print(f'Processing dataset for output directory: {output_dir}')
        process_data(metadata=pd.read_csv(metadata_path), output_dir=output_dir, split=True)