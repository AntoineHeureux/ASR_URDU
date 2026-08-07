# src/utils.py
import yaml
from pathlib import Path

def load_config(config_path: str) -> dict:
    """Charge un fichier YAML de manière sécurisée et robuste."""
    path = Path(config_path)
    
    if not path.exists():
        raise FileNotFoundError(f"Le fichier de configuration introuvable à ce chemin : {path.resolve()}")
        
    with open(path, "r", encoding="utf-8") as stream:
        try:
            # safe_load empêche l'exécution de code arbitraire caché dans le YAML
            config = yaml.safe_load(stream)
            return config
        except yaml.YAMLError as exc:
            raise RuntimeError(f"Erreur lors de la lecture du fichier YAML : {exc}")