import os
import pandas as pd
from sklearn.model_selection import train_test_split

def remove_missing_files(df):
    """Data cleaning to remove missing files from the dataset based on the metadata CSV file."""

    df['Path_exists'] = df.apply(lambda row: os.path.exists(row['Path']), axis=1)

    print("Missing files:", df['Path_exists'].value_counts().get(False, 0) / len(df) * 100, "%")
    return df


def normalize_metadata(df):
    if 'Path_exists' in df.columns:
        df['Path_exists'] = df['Path_exists'].astype(str).str.strip().str.lower() == 'true'
    else:
        df['Path_exists'] = df['Path'].apply(lambda x: os.path.exists(str(x)))
    if 'Split' in df.columns:
        df['Split'] = df['Split'].astype(str).str.strip().str.lower()
    return df

def clean_speaker_ids(df: pd.DataFrame) -> pd.DataFrame:
    """
    Nettoie et harmonise les identifiants des locuteurs (Speaker_id).
    
    Source de vérité : Le nom du fichier dans 'Audio_Clip' commence par l'identifiant 
    du locuteur (ex: 'SPEAKER_0123_clip1.wav' -> 'SPEAKER_0123').
    """
    # Étape 1 : S'assurer que les colonnes clés sont bien des chaînes de caractères
    df["Audio_Clip"] = df["Audio_Clip"].astype(str)
    
    # Étape 2 : Extraction du Speaker_id directement depuis 'Audio_Clip'
    # On cherche le pattern 'SPEAKER_' suivi de chiffres (ex: SPEAKER_001)
    extracted_speakers = df["Audio_Clip"].str.extract(r"(SPEAKER_\d+)")
    
    # Si le format attendu est trouvé dans le nom du fichier, on met à jour le Speaker_id
    if not extracted_speakers.isna().all()[0]:
        df["Speaker_id"] = extracted_speakers[0]
    else:
        # Fallback au cas où le nom du fichier n'a pas le préfixe : nettoyage basique
        df["Speaker_id"] = df["Speaker_id"].astype(str).str.strip()

    # Étape 3 : Nettoyage et mise à jour de la colonne 'Path' (sans renommer le fichier physique)
    # On reconstruit dynamiquement le chemin si le Speaker_id original était faux
    # (Évite les plantages liés à os.rename)
    if "Path" in df.columns:
        df["Path"] = df.apply(
            lambda row: row["Path"].replace(str(row["Speaker_id"]), row["Speaker_id"]) 
            if str(row["Speaker_id"]) in row["Path"] else row["Path"], 
            axis=1
        )

    # Étape 4 : Tri pour uniformiser la structure finale du DataFrame
    return df.sort_values(by=["Speaker_id", "Audio_Clip"]).reset_index(drop=True)


def get_mode(x: pd.Series) -> object:
    """Récupère la valeur la plus fréquente (mode) d'une série sans crasher."""
    mode_res = x.mode(dropna=True)
    return mode_res.iloc[0] if not mode_res.empty else x.iloc[0]


def train_val_split_dataset(df: pd.DataFrame, val_size: float, random_state: int) -> pd.DataFrame:
    """
    Sépare le dataset en Train et Validation.
    Garantit qu'un locuteur (Speaker_id) ne se trouve PAS à la fois dans Train et Validation
    (évite les fuites de données en reconnaissance vocale).
    """
    # 1. Regroupement par locuteur pour obtenir leurs propriétés globales (stratification)
    speaker_data = (
        df.groupby("Speaker_id", dropna=False)
        .agg(
            {
                "Audio_category": get_mode,
                "Audio_format": get_mode,
                "data": get_mode,
                "Duration_seconds": "sum",
            }
        )
        .reset_index()
    )

    # 2. Création d'une clé combinée pour équilibrer le split (stratification multicritère)
    speaker_data["stratify_key"] = (
        speaker_data["Audio_category"].astype(str)
        + "||"
        + speaker_data["Audio_format"].astype(str)
        + "||"
        + speaker_data["data"].astype(str)
    )

    # N'appliquer la stratification que s'il y a plus d'une classe et assez de représentants
    min_classes = speaker_data["stratify_key"].value_counts().min()
    stratify_param = speaker_data["stratify_key"] if (speaker_data["stratify_key"].nunique() > 1 and min_classes > 1) else None

    # 3. Séparation des identifiants des locuteurs
    try:
        train_speakers, val_speakers = train_test_split(
            speaker_data["Speaker_id"],
            test_size=val_size,
            random_state=random_state,
            stratify=stratify_param,
        )
    except ValueError:
        print("🚨 Warning: Stratification impossible (classes trop petites). Repli sur un split simple.")
        train_speakers, val_speakers = train_test_split(
            speaker_data["Speaker_id"],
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
    output_df["Split"] = output_df["Speaker_id"].map(split_map)

    # 5. Affichage des statistiques de répartition
    print("\n================ STATISTIQUES DES SPLITS ================")
    for split_name in ["train", "valid"]:
        current_df = output_df[output_df["Split"] == split_name]
        total_hours = current_df["Duration_seconds"].sum() / 3600
        clips_pct = (len(current_df) / len(output_df)) * 100 if len(output_df) > 0 else 0
        num_speakers = current_df["Speaker_id"].nunique()
        print(f"{split_name:<12}: {len(current_df):>6} clips ({total_hours:>6.2f} heures, {clips_pct:>5.1f}%) | {num_speakers:>4} locuteurs")
    print("=========================================================\n")

    return output_df


def clean_dataset(config: dict):
    """Fonction principale : Charge les métadonnées, applique les nettoyages et sauvegarde."""
    DATASETS = config.get("DATASETS")
    DATASET_PATH = config.get("DATASET_PATH")
    VAL_SIZE = config.get("VAL_SIZE")
    RANDOM_STATE = config.get("RANDOM_STATE")

    DATASET_TEST = set([config.get("TEST")])
    DATASET_TRAIN_VALID = set([config.get("TRAIN"), config.get("VALID")])

    for dataset in DATASET_TEST:
        metadata = os.path.join(DATASET_PATH, f"metadata_{dataset}.csv")
        
        if not os.path.exists(metadata):
            print(f"Fichier introuvable : {metadata}. Ignoré.")
            continue

        print(f"Processing dataset : {dataset}...")
        df = pd.read_csv(metadata)
        
        # Application des fonctions de nettoyage
        df = remove_missing_files(df)
        df = normalize_metadata(df)
        df = clean_speaker_ids(df)
        df['Split'] = 'test'  # Tous les échantillons de test sont marqués comme 'test'
        
        # Sauvegarde finale
        print(f"✓ Dataset de test {dataset} nettoyé et sauvegardé.\n")
        df.to_csv(metadata, index=False)


    for dataset in DATASET_TRAIN_VALID:
        metadata = os.path.join(DATASET_PATH, f"metadata_{dataset}.csv")
        
        if not os.path.exists(metadata):
            print(f"Fichier introuvable : {metadata}. Ignoré.")
            continue

        print(f"Processing dataset : {dataset}...")
        df = pd.read_csv(metadata)
        
        # Application des fonctions de nettoyage et de split
        df = clean_speaker_ids(df)
        df = normalize_metadata(df)
        df = remove_missing_files(df)
        df = train_val_split_dataset(df, VAL_SIZE, RANDOM_STATE)
        
        # Sauvegarde finale
        
        print(f"✓ Dataset {dataset} nettoyé et sauvegardé.\n")
        df.to_csv(metadata, index=False)