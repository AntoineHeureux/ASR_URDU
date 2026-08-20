import json
import os
from pathlib import Path
import pandas as pd


def generate_metadata(config: dict):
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

                                # Extraction dynamique et sécurisée des dossiers parents via pathlib
                                # jsonl_path.parts permet d'accéder aux dossiers sans splitter manuellement
                                json_line["data"] = (
                                    jsonl_path.parts[-3]
                                    if len(jsonl_path.parts) >= 3
                                    else "unknown"
                                )
                                json_line["Audio_format"] = (
                                    jsonl_path.parts[-2]
                                    if len(jsonl_path.parts) >= 2
                                    else "unknown"
                                )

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

            # Conversion numérique sécurisée
            colonnes = ["Duration_seconds", "Word_count", "Character_count"]
            # On ne convertit que les colonnes qui existent réellement dans le DataFrame
            colonnes_presentes = [c for c in colonnes if c in df.columns]
            if colonnes_presentes:
                df[colonnes_presentes] = df[colonnes_presentes].apply(
                    pd.to_numeric, errors="coerce"
                )

            # Nettoyage des doublons (si les colonnes existent)
            if "Audio_Clip" in df.columns:
                df = df.drop_duplicates(subset=["Audio_Clip"], keep="first")
            if "Transcription" in df.columns:
                df = df.drop_duplicates(subset=["Transcription"])

            # Génération du reco_id
            df['reco_id'] = df['Audio_Clip'].apply(lambda x: Path(x).stem)

            # Passage nom des colonnes en lowercase
            df.columns = map(str.lower, df.columns)

            # Sauvegarde du fichier
            metadata_file = DATASET_PATH / f"metadata_{dataset}.csv"
            df.to_csv(metadata_file, index = False)
            
            print(f"Fichier CSV généré avec succès : {metadata_file}")
        else:
            print(f"Aucune donnée trouvée pour le dataset : {dataset}")