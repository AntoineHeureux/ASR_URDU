import json
import os
from pathlib import Path
import pandas as pd
from librosa import get_duration 
from typing import List

COLUMNS = ['speaker_id', 'audio_category', 'audio_clip', 'duration', 'duration_type','transcription', 'path', 'audio_id', 'dataset', 'split']

def standardize_speaker_ids(df: pd.DataFrame, col_name: str = 'speaker_id', target_dataset='cv') -> pd.DataFrame:
    """
    Harmonise la colonne speaker_id au format 'SPEAKER_CV_xxxx' 
    uniquement pour les lignes où la colonne `dataset` vaut `dataset`.
    """
    cv_speakers = set()

    # 1. Collecter les speaker_id uniques UNIQUEMENT là où data == 'cv'
    if col_name in df.columns and 'dataset' in df.columns:
        # Masque de filtrage (tolérant aux majuscules/espaces)
        mask = df['dataset'].astype(str).str.strip().str.lower() == target_dataset.lower()
        cv_speakers.update(df.loc[mask, col_name].dropna().unique())

    # Tri pour garantir un ordre déterministe
    sorted_speakers = sorted(list(cv_speakers))

    # 2. Créer le dictionnaire de mapping pour les locuteurs 'cv'
    mapping = {
        old_id: f"SPEAKER_CV_{i:04d}"
        for i, old_id in enumerate(sorted_speakers)
    }

    # 3. Appliquer le renommage uniquement sur les lignes cibles
    if col_name in df.columns and 'dataset' in df.columns:
        mask = df['dataset'].astype(str).str.strip().str.lower() == target_dataset.lower()
        
        # Utilisation de .loc pour modifier seulement la sélection
        df.loc[mask, col_name] = df.loc[mask, col_name].map(mapping)

    return df

def remove_missing_files(df):
    """Data cleaning to remove missing files from the dataset based on the metadata CSV file."""

    df['path_exists'] = df.apply(lambda row: os.path.exists(row['path']), axis=1)
    print("Missing files:", df['path_exists'].value_counts().get(False, 0) / len(df) * 100, "%")

    df = df[df['path_exists'] == True]
    return df

def remove_short_audio(df, min_duration):
    ''' delete from df audios shorter than min_duration'''
    
    df['short_audio'] = df.apply(lambda row: row['duration'] < min_duration, axis=1)
    print("Shorts audios:", df['short_audio'].value_counts().get(True, 0) / len(df) * 100, "%")

    df = df[df['short_audio'] == False]
    return df

def normalize_metadata(df):
    if 'path_exists' in df.columns:
        df['path_exists'] = df['path_exists'].astype(str).str.strip().str.lower() == 'true'
    else:
        df['path_exists'] = df['path'].apply(lambda x: os.path.exists(str(x)))
    if 'split' in df.columns:
        df['split'] = df['split'].astype(str).str.strip().str.lower()
    return df

def generate_metadata_urdu_speech(config: dict):
    DATASETS = config.get("DATASETS", [])
    DATASET_PATH = Path(config.get("DATASET_PATH", "."))

    for dataset in DATASETS:
        data = []
        # Parcous corpus/benchmark
        ROOT_DATASET = Path(DATASET_PATH, dataset)

        if not ROOT_DATASET.exists():
            print(f"Le dossier {ROOT_DATASET} n'existe pas. Skip.")
            continue

        # Recherche des fichiers de transcription
        for root, _, files in os.walk(ROOT_DATASET):
            root_path = Path(root)
            for file in files:
                if file.endswith("transcription.jsonl"):
                    jsonl_path = Path(root_path, file)

                    with open(jsonl_path, "r", encoding="utf-8") as f:
                        for line_num, line in enumerate(f, 1):
                            try:
                                json_line = json.loads(line)

                                # Récupération du champ Audio_Clip (attention à la casse dans ton JSONL)
                                audio_clip = json_line.get(
                                    "Audio_Clip", json_line.get("audio_clip", "")
                                )

                                json_line["Path"] = Path(root_path, 'audio', audio_clip)

                                if dataset == "benchmark":
                                    json_line["Transcription"] = (
                                        json_line.get(
                                            "ground_truth",
                                            json_line.get("Transcription", ""),
                                        )
                                    )

                                data.append(json_line)

                            except json.JSONDecodeError:
                                print(
                                    f"Erreur de lecture JSON dans {jsonl_path} à la ligne {line_num}"
                                )

        # 3. Conversion en Pandas et Statistiques
        if data:
            df = pd.DataFrame(data)
            df = df.drop(columns = ["Duration_seconds", "Word_count", "Character_count"])

            # Nettoyage des doublons (si les colonnes existent)
            if "Audio_Clip" in df.columns:
                df = df.drop_duplicates(subset=["Audio_Clip"], keep="first")
            if "Transcription" in df.columns:
                df = df.drop_duplicates(subset=["Transcription"])

            # Ajoute du dataset
            df['dataset'] = dataset
            df['split'] = df['dataset'].apply(lambda x: 'tbd' if x == 'corpus' else 'test')
            df['audio_id'] = df['Audio_Clip'].apply(lambda x : x.split('.')[0])

            # Passage nom des colonnes en lowercase
            df.columns = map(str.lower, df.columns)

            ### TEST
            print(df.iloc[0])

            # clean metadata
            df = remove_missing_files(df)
            MIN_AUDIO_DURATION = config.get('AUDIO')['MIN_AUDIO_DURATION']
            df['duration'] = df['path'].apply(lambda x: round(get_duration(path=x), 2))
            df['duration_type'] = df['duration'].apply(lambda x: 'short' if x < 10 else 'long')
            df = remove_short_audio(df, min_duration=MIN_AUDIO_DURATION)
            df = normalize_metadata(df)
            df = df[COLUMNS]

            # Sauvegarde du fichier
            metadata_file = DATASET_PATH / f"metadata_{dataset}.csv"
            df.to_csv(metadata_file, index = False)
            
            print(f"Fichier CSV généré avec succès : {metadata_file}")
        else:
            print(f"Aucune donnée trouvée pour le dataset : {dataset}")

def generate_metadata_common_voice(config: dict):
    DATASET_PATH = Path(config.get("DATASET_PATH", "."))
    tsv_files = ['train.tsv', 'dev.tsv', 'test.tsv']
    df = pd.DataFrame(columns = COLUMNS)

    for split in tsv_files:
        tsv_path = Path(DATASET_PATH, "cv", split)
        df_cv = pd.read_csv(tsv_path, sep='\t', header=0)
        df_cv.rename(columns = {
            'client_id': 'speaker_id',
            'sentence_domain': 'audio_category',
            'path': 'audio_clip',
            'sentence': 'transcription'
            }, inplace = True)

        df_cv['path'] = df_cv['audio_clip'].apply(lambda x: Path(DATASET_PATH, 'cv', 'clips', x))
        df_cv['audio_id'] = df_cv['audio_clip'].apply(lambda x : x.split('.')[0])
        df_cv['dataset'] = 'cv'

        split = split.split('.')[0]  # 'train', 'dev', ou 'test'
        if split == 'dev':
            split = 'valid'
        df_cv['split'] = split

        df = pd.concat([df, df_cv], ignore_index=True)

    # clean metadata
    df = remove_missing_files(df)
    MIN_AUDIO_DURATION = config.get('AUDIO')['MIN_AUDIO_DURATION']
    df['duration'] = df['path'].apply(lambda x: round(get_duration(path=x), 2))
    df['duration_type'] = df['duration'].apply(lambda x: 'short' if x < 10 else 'long')
    df = remove_short_audio(df, min_duration=MIN_AUDIO_DURATION)
    df = normalize_metadata(df)
    df = df[COLUMNS]

    df.to_csv(Path(DATASET_PATH, f"metadata_cv.csv"), index=False)

def generate_metadata_ai4bharat(config: dict):
    DATASET_PATH = Path(config.get("DATASET_PATH", "."))
    df = pd.DataFrame(columns=COLUMNS)
    for split in ["train", "test"]:
        metadata_file = Path(DATASET_PATH, "ai4bharat", f"metadata_ai4bharat_{split}.csv")
        if metadata_file.exists():
            df_split = pd.read_csv(metadata_file)
            df_split['dataset'] = 'ai4bharat'
            df_split['split'] = split
            df = pd.concat([df, df_split], ignore_index=True)
        else:
            print(f"Fichier introuvable : {metadata_file}. Ignoré.")
    df.to_csv(Path(DATASET_PATH, f"metadata_ai4bharat.csv"), index=False)

def merge_metadata(config: dict):
    DATASETS = config.get("DATASETS", [])
    DATASET_PATH = Path(config.get("DATASET_PATH", "."))

    merged_df = pd.DataFrame(columns=COLUMNS)

    for dataset in DATASETS:
        metadata_file = Path(DATASET_PATH, f"metadata_{dataset}.csv")
        if metadata_file.exists():
            df = pd.read_csv(metadata_file)
            merged_df = pd.concat([merged_df, df], ignore_index=True)
        else:
            print(f"Fichier introuvable : {metadata_file}. Ignoré.")

    # Sauvegarde du fichier fusionné
    merged_metadata_file = DATASET_PATH / "metadata.csv"
    
    #generate unique speaker_id across datasets
    merged_df = standardize_speaker_ids(merged_df, col_name='speaker_id')

    merged_df.to_csv(merged_metadata_file, index=False)
    print(f"Fichier CSV fusionné généré avec succès : {merged_metadata_file}")

def generate_metadata(config: dict):
    generate_metadata_urdu_speech(config)
    generate_metadata_common_voice(config)
    generate_metadata_ai4bharat(config)
    merge_metadata(config)