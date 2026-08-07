import os
import subprocess
import shutil

def download_dataset(config: dict):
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
