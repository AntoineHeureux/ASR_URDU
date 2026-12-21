#!/usr/bin/env python3
"""Télécharge le modèle ASR depuis Hugging Face dans worker/model.

Usage :
    python download_model.py                  # télécharge si absent
    python download_model.py --force          # retélécharge
    python download_model.py --revision <sha> # épingle une version
"""
import argparse
import os
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

REPO_ID = os.getenv("ASR_MODEL_REPO", "antoineheureux/Urdu_ASR")
DEFAULT_DIR = Path(os.getenv("ASR_MODEL_DIR", "/app/model"))


def ensure_model(dest=DEFAULT_DIR, repo=REPO_ID, revision=None, force=False) -> bool:
    """Garantit la présence du modèle. Retourne True si le modèle est utilisable."""
    dest = Path(dest)
    marker = dest / ".download_complete"

    if marker.exists() and not force:
        print(f"Modèle déjà présent dans {dest}, rien à faire (--force pour retélécharger).")
        return True

    dest.mkdir(parents=True, exist_ok=True)
    if not os.access(dest, os.W_OK):
        print(
            f"Échec : {dest} n'est pas inscriptible par l'utilisateur courant "
            f"(uid {os.getuid()}). Sur l'hôte : "
            f"sudo chown -R 1000:1000 <chemin_hôte_monté_sur_{dest}>",
            file=sys.stderr,
        )
        return False
    print(f"Téléchargement de {repo} vers {dest} ...")

    try:
        snapshot_download(
            repo_id=repo,
            revision=revision,
            local_dir=dest,
            token=os.getenv("HF_TOKEN") or None,  # utile seulement si le repo est privé
            force_download=force,
            ignore_patterns=[".gitattributes", "README.md"],
        )
    except Exception as exc:
        print(f"Échec du téléchargement : {exc}", file=sys.stderr)
        return False

    marker.touch()
    print("Terminé.")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=REPO_ID)
    parser.add_argument("--dest", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--revision", default=os.getenv("ASR_MODEL_REVISION"),
                        help="branche, tag ou commit")
    parser.add_argument("--force", action="store_true",
                        help="retélécharge même si le dossier existe")
    args = parser.parse_args()

    ok = ensure_model(dest=args.dest, repo=args.repo,
                      revision=args.revision, force=args.force)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())