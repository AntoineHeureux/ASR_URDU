import os
import pandas as pd
from sklearn.model_selection import train_test_split


def clean_speaker_ids_urdu_speech(df: pd.DataFrame) -> pd.DataFrame:
    """
    UrduSpeech: Nettoie et harmonise les identifiants des locuteurs (speaker_id).
    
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
                "duration_type": get_mode
            }
        )
        .reset_index()
    )

    # 2. Création d'une clé combinée pour équilibrer le split (stratification multicritère)
    speaker_data["stratify_key"] = (
        speaker_data["audio_category"].astype(str) + "_" + speaker_data["duration_type"].astype(str)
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
    output_df = output_df.set_index("audio_id", drop=False)

    # 5. Affichage des statistiques de répartition
    print("\n================ STATISTIQUES DES splitS ================")
    for split_name in ["train", "valid"]:
        current_df = output_df[output_df["split"] == split_name]
        clips_pct = (len(current_df) / len(output_df)) * 100 if len(output_df) > 0 else 0
        num_speakers = current_df["speaker_id"].nunique()
        print(f"{split_name:<12}: {len(current_df):>6} clips (durée: {current_df['duration'].sum() / 3600:>6.2f} h) | {num_speakers:>4} locuteurs")
    print("=========================================================\n")

    return output_df

def split_dataset(config: dict):
    """Fonction principale : Charge les métadonnées, applique les nettoyages et sauvegarde."""
    DATASETS = config.get("DATASETS")
    DATASET_path = config.get("DATASET_PATH")
    VAL_SIZE = config.get("VAL_SIZE")
    RANDOM_STATE = config.get("RANDOM_STATE")

    # Split corpus datset en train/valid
    metadata = os.path.join(DATASET_path, f"metadata.csv")
    
    if not os.path.exists(metadata):
        print(f"Fichier introuvable : {metadata}. Ignoré.")

    df = pd.read_csv(metadata, dtype={'audio_category': str})
    df = df.set_index('audio_id', drop=False)

    df_split = df[df['split'] == 'tbd']
    df_split = train_val_split_dataset(df_split, VAL_SIZE, RANDOM_STATE)
    
    # Mise à jour du DataFrame original avec les splits calculés
    df.update(df_split)
    
    # Sauvegarde finale
    df.to_csv(metadata, index=False)