import os
import tarfile
import requests
import subprocess
from dotenv import load_dotenv
from pathlib import Path
import csv
from datasets import load_dataset, Audio
import yaml
import soundfile as sf
import io
import librosa

load_dotenv('../.env')
CV_TOKEN = os.getenv('CV_TOKEN')

ROOT = Path("/workspace/data_prep")

def download_urdu_speech(config: dict):
    """
    Télécharge un dataset Hugging Face en utilisant Git LFS via des commandes système.
    """
    # URL de clonage Hugging Face

    REPO_ID = config.get('REPO_ID')
    repo_url = f"https://huggingface.co/datasets/{REPO_ID}"
    print(f"🚀 Initialisation du téléchargement pour : {REPO_ID}")

    DATASET_PATH = config.get('DATASET_PATH')
    
    
    # 1. Vérifier si git-lfs est disponible
    try:
        subprocess.run(["git", "lfs", "version"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("❌ Erreur : Git LFS n'est pas installé ou n'est pas dans le PATH de votre système.")
        print("Veuillez l'installer via votre gestionnaire de paquets avant de relancer le script.")
        return

    # 2. Gérer le dossier de destination
    if os.path.exists(DATASET_PATH):
        # Si le dossier existe déjà et contient un dépôt git, on prévient l'utilisateur
        if os.path.exists(os.path.join(DATASET_PATH, ".git")):
            print(f"📦 Le dépôt existe déjà dans '{DATASET_PATH}'. Tentative de mise à jour (git pull)...")
            try:
                subprocess.run(["git", "-C", DATASET_PATH, "pull"], check=True)
                subprocess.run(["git", "-C", DATASET_PATH, "lfs", "pull"], check=True)
                print("✅ Dataset mis à jour avec succès.")
                return
            except subprocess.CalledProcessError:
                print("❌ Échec de la mise à jour. Le dossier est peut-être corrompu.")
                return
        else:
            print(f"⚠️ Le dossier '{DATASET_PATH}' existe mais n'est pas un dépôt Git. Le script va écrire dedans.")

    # 3. Commande de clonage avec Git LFS
    # On active explicitement la configuration LFS pour le clonage
    clone_command = [
        "git", "clone",
        "--recurse-submodules",
        repo_url,
        DATASET_PATH
    ]
    
    try:
        print(f"📥 Clonage en cours (cela peut prendre du temps selon la taille des fichiers audio)...")
        # On force l'environnement à activer git lfs au cas où
        subprocess.run(["git", "lfs", "install"], check=True)
        
        # Lancement du clonage
        subprocess.run(clone_command, check=True)
        print(f"🎉 Félicitations ! Le dataset a été téléchargé avec succès dans : {DATASET_PATH}")
        
    except subprocess.CalledProcessError as e:
        print(
            f"❌ Une erreur est survenue lors du téléchargement.\n"
            f"Code de retour : {e.returncode}"
        )

def download_cv(config: dict):
    # 1. Créer le dossier s'il n'existe pas déjà
    DATASET_PATH = config['DATASET_PATH']
    os.makedirs(DATASET_PATH, exist_ok=True)
    
    headers = {
        "Authorization": f"Bearer {CV_TOKEN}",
        "Content-Type": "application/json"
    }
    
    # 2. Récupérer l'URL signée
    api_url = "https://mozilladatacollective.com/api/datasets/cmu5x1w3400cyo107st8cgsoq/download"
    res = requests.post(api_url, headers=headers)
    res.raise_for_status()
    
    download_url = res.json().get("downloadUrl")
    
    # 3. Spécifier le chemin complet du fichier
    filename = "common-voice-scripted-speech-27-0-urdu-19469962.tar.gz"
    filepath = os.path.join(DATASET_PATH, filename)

    '''
    
    # 4. Télécharger le fichier dans le dossier choisi
    with requests.get(download_url, stream=True) as r:
        r.raise_for_status()
        with open(filepath, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
                
    print(f"Fichier CV téléchargé : {filepath}")
    '''

    TARGET_DIR = Path(DATASET_PATH, "cv")
    os.makedirs(TARGET_DIR, exist_ok=True)

    print(f"Extraction du dataset dans {TARGET_DIR} ...")

    with tarfile.open(filepath, "r:gz") as tar:
        members = []
        prefix_to_remove = "cv-corpus-27.0-2026-09-11/ur/"

        for member in tar.getmembers():
            # Si le fichier/dossier commence par le préfixe qu'on veut supprimer
            if member.name.startswith(prefix_to_remove):
                # On retire le préfixe du chemin (ex: 'cv-corpus-27.0-2026-09-11/ur/clips' -> 'clips')
                member.name = member.name[len(prefix_to_remove):]
                if member.name:  # Évite d'ajouter la racine vide
                    members.append(member)
            elif "/" in member.name:
                # Sécurité au cas où le préfixe exact varie légèrement :
                # On supprime les 2 premiers dossiers parents (ex: 'cv-corpus-27.0-2026-09-11' et 'ur')
                parts = member.name.split("/", 2)
                if len(parts) > 2:
                    member.name = parts[2]
                    members.append(member)

        # Extraction ciblée directement dans TARGET_DIR
        if hasattr(tarfile, "data_filter"):
            tar.extractall(path=TARGET_DIR, members=members, filter="data")
        else:
            tar.extractall(path=TARGET_DIR, members=members)

    print(f"Extraction terminée ! Les fichiers et dossiers sont directement dans : {TARGET_DIR}")
    
    # 5. (Optionnel) Supprimer l'archive .tar.gz pour gagner de l'espace disque
    os.remove(filepath)




def _to_numpy_mono(audio):
    """Compatible datasets < 4 (dict) et >= 4 (AudioDecoder torchcodec)."""
    if isinstance(audio, dict):
        return audio["array"], audio["sampling_rate"]
    s = audio.get_all_samples()                    # data: (channels, samples)
    return s.data.mean(dim=0).numpy(), s.sample_rate


def download_ai4bharat(config: dict):
    DATASET_PATH = config["DATASET_PATH"]
    TARGET_DIR = os.path.join(DATASET_PATH, "ai4bharat")
    WAV_DIR = os.path.join(TARGET_DIR, "wavs")
    os.makedirs(WAV_DIR, exist_ok=True)

    REPO_ID = "ai4bharat/Rasa"

    for split in ["train", "test"]:
        rows = []
        ds = load_dataset(
            REPO_ID, "Urdu", split=split, streaming=True,
            token=os.getenv("HF_TOKEN"),
        )
        ds = ds.cast_column("audio", Audio(decode=False))

        for i, ex in enumerate(ds):
            spk = "SPEAKER_0001" if ex["gender"] == "Male" else "SPEAKER_0002"
            utt = f"{spk}-{split}-{i:07d}"
            path = os.path.abspath(os.path.join(WAV_DIR, f"{utt}.wav"))

            wav, sr = sf.read(io.BytesIO(ex["audio"]["bytes"]), dtype="float32")
            if wav.ndim > 1:
                wav = wav.mean(axis=1)  # passage en mono
            if sr != 16000:
                wav = librosa.resample(wav, orig_sr=sr, target_sr=16000)
            sf.write(path, wav, 16000, subtype="PCM_16")

            rows.append({
                "speaker_id": spk,
                "audio_category": ex["style"],
                "audio_clip": utt,
                "duration": len(wav) / 16000,
                "duration_type": "short",
                "transcription": ex["text"].strip(),
                "path": path,
                "audio_id": f"{utt}.wav",
                "dataset": "ai4bharat",
                "split": split,
            })

        if not rows:
            raise RuntimeError("Aucun exemple récupéré : vérifier config 'Urdu' / split.")

        rows.sort(key=lambda r: r["audio_clip"])
        with open(os.path.join(TARGET_DIR, f"metadata_ai4bharat_{split}.csv"), "w",
                  newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=rows[0].keys())
            w.writeheader()
            w.writerows(rows)


def download_dataset(config:dict, urdu_speech:bool=False, common_voice:bool=False, ai4bharat:bool=False):
    if urdu_speech:
        download_urdu_speech(config)
    if common_voice:
        download_cv(config)
    if ai4bharat:
        download_ai4bharat(config)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Télécharge les datasets audio pour l'ourdou.")
    parser.add_argument("--urdu_speech", action="store_true", help="Télécharger le dataset Urdu Speech.")
    parser.add_argument("--common_voice", action="store_true", help="Télécharger le dataset Common Voice.")
    parser.add_argument("--ai4bharat", action="store_true", help="Télécharger le dataset AI4Bharat.")
    parser.add_argument("--all", action="store_true", help="Télécharger tous les datasets.")
    parser.add_argument("--config", type=Path, default=ROOT / "config/config.yaml", help="Chemin vers le fichier de configuration JSON.")
    args = parser.parse_args()

    if args.all:
        args.urdu_speech = args.common_voice = args.ai4bharat = True
        
    # Charger la configuration depuis un fichier JSON ou YAML
    cfg = yaml.safe_load(args.config.read_text())

    download_dataset(cfg, urdu_speech=args.urdu_speech, common_voice=args.common_voice, ai4bharat=args.ai4bharat)