import os
import tarfile
import requests
import subprocess
import shutil
from dotenv import load_dotenv
from pathlib import Path

load_dotenv('../.env')
CV_TOKEN = os.getenv('CV_TOKEN')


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
    DATASET_PATH = config.get('DATASET_PATH')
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

def download_dataset(config:dict, urdu_speech:bool=False, common_voice:bool=True):
    if urdu_speech:
        download_urdu_speech(config)
    if common_voice:
        download_cv(config)