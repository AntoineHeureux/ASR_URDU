import os
from librosa import get_duration 
import pandas as pd
from sklearn.model_selection import train_test_split

def remove_missing_files(df):
    """Data cleaning to remove missing files from the dataset based on the metadata CSV file."""

    df['path_exists'] = df.apply(lambda row: os.path.exists(row['path']), axis=1)
    print("Missing files:", df['path_exists'].value_counts().get(False, 0) / len(df) * 100, "%")

    df = df[df['path_exists'] == True]
    return df

def remove_short_audio(df, min_duration):
    ''' delete from df audios shorter than min_duration'''
    
    df['short_audio'] = df.apply(lambda row: get_duration(path=row['path']) < min_duration, axis=1)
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

import re
import pandas as pd

def remove_bracket_transcriptions(df: pd.DataFrame) -> pd.DataFrame:
    """
    Supprime du DataFrame les entrées contenant des descriptions non-verbales entre crochets [...]
    
    Parameters:
    -----------
    df : pd.DataFrame
        Le DataFrame contenant les métadonnées audio.
    """

    # Sécurisation du type string et gestion des NaN
    df['transcription'] = df['transcription'].fillna('').astype(str)

    # Masque : ne conserve que les lignes SANS crochets [...]
    mask = ~df['transcription'].str.contains(r'\[.*?\]', regex=True)

    initial_count = len(df)
    df = df[mask].reset_index(drop=True)
    removed_count = initial_count - len(df)
    
    print(f"Transcriptions supprimées : {removed_count} sur {initial_count} ({removed_count/initial_count*100:.2f}%)")
    return df

def clean_speaker_ids(df: pd.DataFrame) -> pd.DataFrame:
    """
    Nettoie et harmonise les identifiants des locuteurs (speaker_id).
    
    Source de vérité : Le nom du fichier dans 'audio_clip' commence par l'identifiant 
    du locuteur (ex: 'SPEAKER_0123_clip1.wav' -> 'SPEAKER_0123').
    """
    # Étape 1 : S'assurer que les colonnes clés sont bien des chaînes de caractères
    df["audio_clip"] = df["audio_clip"].astype(str)
    
    # Étape 2 : Extraction du speaker_id directement depuis 'audio_clip'
    # On cherche le pattern 'SPEAKER_' suivi de chiffres (ex: SPEAKER_001)
    extracted_speakers = df["audio_clip"].str.extract(r"(SPEAKER_\d+)")
    
    # Si le format attendu est trouvé dans le nom du fichier, on met à jour le speaker_id
    if not extracted_speakers.isna().all()[0]:
        df["speaker_id"] = extracted_speakers[0]
    else:
        # Fallback au cas où le nom du fichier n'a pas le préfixe : nettoyage basique
        df["speaker_id"] = df["speaker_id"].astype(str).str.strip()

    # Étape 3 : Nettoyage et mise à jour de la colonne 'path' (sans renommer le fichier physique)
    # On reconstruit dynamiquement le chemin si le speaker_id original était faux
    # (Évite les plantages liés à os.rename)
    if "path" in df.columns:
        df["path"] = df.apply(
            lambda row: row["path"].replace(str(row["speaker_id"]), row["speaker_id"]) 
            if str(row["speaker_id"]) in row["path"] else row["path"], 
            axis=1
        )

    # Étape 4 : Tri pour uniformiser la structure finale du DataFrame
    return df.sort_values(by=["speaker_id", "audio_clip"]).reset_index(drop=True)


def get_mode(x: pd.Series) -> object:
    """Récupère la valeur la plus fréquente (mode) d'une série sans crasher."""
    mode_res = x.mode(dropna=True)
    return mode_res.iloc[0] if not mode_res.empty else x.iloc[0]


def train_val_split_dataset(df: pd.DataFrame, val_size: float, random_state: int) -> pd.DataFrame:
    """
    Sépare le dataset en Train et Validation.
    Garantit qu'un locuteur (speaker_id) ne se trouve PAS à la fois dans Train et Validation
    (évite les fuites de données en reconnaissance vocale).
    """
    # 1. Regroupement par locuteur pour obtenir leurs propriétés globales (stratification)
    speaker_data = (
        df.groupby("speaker_id", dropna=False)
        .agg(
            {
                "audio_category": get_mode,
                "audio_format": get_mode,
                "data": get_mode,
                "duration_seconds": "sum",
            }
        )
        .reset_index()
    )

    # 2. Création d'une clé combinée pour équilibrer le split (stratification multicritère)
    speaker_data["stratify_key"] = (
        speaker_data["audio_category"].astype(str)
        + "||"
        + speaker_data["audio_format"].astype(str)
        + "||"
        + speaker_data["data"].astype(str)
    )

    # N'appliquer la stratification que s'il y a plus d'une classe et assez de représentants
    min_classes = speaker_data["stratify_key"].value_counts().min()
    stratify_param = speaker_data["stratify_key"] if (speaker_data["stratify_key"].nunique() > 1 and min_classes > 1) else None

    # 3. Séparation des identifiants des locuteurs
    try:
        train_speakers, val_speakers = train_test_split(
            speaker_data["speaker_id"],
            test_size=val_size,
            random_state=random_state,
            stratify=stratify_param,
        )
    except ValueError:
        print("🚨 Warning: Stratification impossible (classes trop petites). Repli sur un split simple.")
        train_speakers, val_speakers = train_test_split(
            speaker_data["speaker_id"],
            test_size=val_size,
            random_state=random_state,
            stratify=None,
        )

    # 4. Mappage des locuteurs vers leur split respectif
    split_map = {
        **{sp: "train" for sp in train_speakers},
        **{sp: "valid" for sp in val_speakers},
    }

    output_df = df.copy()
    output_df["split"] = output_df["speaker_id"].map(split_map)

    # 5. Affichage des statistiques de répartition
    print("\n================ STATISTIQUES DES splitS ================")
    for split_name in ["train", "valid"]:
        current_df = output_df[output_df["split"] == split_name]
        total_hours = current_df["duration_seconds"].sum() / 3600
        clips_pct = (len(current_df) / len(output_df)) * 100 if len(output_df) > 0 else 0
        num_speakers = current_df["speaker_id"].nunique()
        print(f"{split_name:<12}: {len(current_df):>6} clips ({total_hours:>6.2f} heures, {clips_pct:>5.1f}%) | {num_speakers:>4} locuteurs")
    print("=========================================================\n")

    return output_df


def clean_dataset(config: dict):
    """Fonction principale : Charge les métadonnées, applique les nettoyages et sauvegarde."""
    DATASETS = config.get("DATASETS")
    DATASET_path = config.get("DATASET_PATH")
    VAL_SIZE = config.get("VAL_SIZE")
    RANDOM_STATE = config.get("RANDOM_STATE")

    MIN_AUDIO_DURATION = config.get('AUDIO')['MIN_AUDIO_DURATION']

    DATASET_TEST = set([config.get("TEST")])
    DATASET_TRAIN_VALID = set([config.get("TRAIN"), config.get("VALID")])

    for dataset in DATASET_TEST:
        metadata = os.path.join(DATASET_path, f"metadata_{dataset}.csv")
        
        if not os.path.exists(metadata):
            print(f"Fichier introuvable : {metadata}. Ignoré.")
            continue

        print(f"Processing dataset : {dataset}...")
        df = pd.read_csv(metadata)
        
        # Application des fonctions de nettoyage
        df = remove_missing_files(df)
        df = remove_short_audio(df, min_duration=MIN_AUDIO_DURATION)
        df = normalize_metadata(df)
        df = remove_bracket_transcriptions(df)
        df = clean_speaker_ids(df)
        df['split'] = 'test'  # Tous les échantillons de test sont marqués comme 'test'
        
        # Sauvegarde finale
        print(f"✓ Dataset de test {dataset} nettoyé et sauvegardé.\n")
        df.to_csv(metadata, index=False)


    for dataset in DATASET_TRAIN_VALID:
        metadata = os.path.join(DATASET_path, f"metadata_{dataset}.csv")
        
        if not os.path.exists(metadata):
            print(f"Fichier introuvable : {metadata}. Ignoré.")
            continue

        print(f"Processing dataset : {dataset}...")
        df = pd.read_csv(metadata)
        
        # Application des fonctions de nettoyage et de split
        df = remove_missing_files(df)
        df = remove_short_audio(df, min_duration=MIN_AUDIO_DURATION)
        df = normalize_metadata(df)
        df = remove_bracket_transcriptions(df)
        df = clean_speaker_ids(df)
        df = train_val_split_dataset(df, VAL_SIZE, RANDOM_STATE)
        
        # Sauvegarde finale
        
        print(f"✓ Dataset {dataset} nettoyé et sauvegardé.\n")
        df.to_csv(metadata, index=False)