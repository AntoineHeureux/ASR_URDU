import os
import re
import pandas as pd
from pathlib import Path
from .character import normalize
import unicodedata


def is_cs_char(char: str) -> bool:
    # Check if the character is in the Urdu or Latin Unicode range
    return "\u0600" <= char <= "\u06FF" or "\u0000" <= char <= "\u007F"


def sentence_contains_cs(text: str) -> bool:
    # Check if all characters in the sentence are code-switching characters
    return all(is_cs_char(char) for char in text)


def clean_contractions(text: str) -> str:
    """Nettoie et uniformise les contractions anglaises."""
    if pd.isna(text) or not isinstance(text, str):
        return ""
    text = text.lower()

    # --- ÉTAPE 1 : Corriger les fautes d'espaces ("it s" -> "it's") ---
    contraction_typos = r"\b(it|i|don|can|won|wasn|isn|aren|havent|hasn|you|we|they|he|she|who|what|where|how)\s+(s|m|t|re|ve|ll|d)\b"
    text = re.sub(contraction_typos, r"\1'\2", text)

    # --- ÉTAPE 2 : Appliquer la politique d'uniformisation ---
    contractions_map = {
        r"\bit's\b": "it is",
        r"\bi'm\b": "i am",
        r"\bdon't\b": "do not",
        r"\bcan't\b": "cannot",
        r"\bwon't\b": "will not",
        r"\byou're\b": "you are",
        r"\bwe're\b": "we are",
        r"\bthey're\b": "they are",
        r"\bi've\b": "i have",
        r"\bhe's\b": "he is",
        r"\bshe's\b": "she is",
        r"\bwhat's\b": "what is",
        r"\bi'll\b": "i will",
        r"\byou'll\b": "you will",
        r"\bthere's\b": "there is",
    }
    for contraction, expanded in contractions_map.items():
        text = re.sub(contraction, expanded, text)

    return text.strip()

def remove_bracket_transcription(text: str) -> bool:
    if not isinstance(text, str):
        return True
    # search renvoie None s'il n'y a pas de crochets, donc not None == True
    return re.search(r'\[.*?\]', text) is None

def normalize_english(texte: str) -> str:
    """
    Normalise uniquement les mots/caractères en script latin (anglais) :
    - Passage des lettres latines en minuscules
    - Suppression des accents uniquement sur les lettres latines
    - Conservation intacte du script urdu (persano-arabe), des chiffres et des espaces
    """
    if not isinstance(texte, str):
        return ""
    
    # Expression régulière couvrant le script persano-arabe (Urdu)
    pattern_urdu = re.compile(r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]')
    
    # 1. Décomposition NFD pour séparer lettres et accents
    texte_nfd = unicodedata.normalize('NFD', texte)
    
    res = []
    for char in texte_nfd:
        # Si le caractère est un accent (diacritique non-espacé)
        if unicodedata.category(char) == 'Mn':
            continue
            
        # Si c'est un caractère latin, on le passe en minuscule
        if 'LATIN' in unicodedata.name(char, ''):
            res.append(char.lower())
        else:
            # Conserve l'Urdu, les chiffres, la ponctuation et les espaces tels quels
            res.append(char)
            
    texte_clean = ''.join(res)
    
    # 2. Recomposition en NFC pour restituer correctement les caractères Urdu
    texte_clean = unicodedata.normalize('NFC', texte_clean)
    
    # 3. Harmonisation des espaces
    return re.sub(r'\s+', ' ', texte_clean).strip()


def normalize_text(text: str) -> str:
    """Nettoie et normalise le texte mixte Ourdou / Anglais (post-contractions)."""
    if pd.isna(text) or not isinstance(text, str):
        return ""

    # 1. Remplacer les retours à la ligne et tabulations par un espace ordinaire
    text = text.replace("\n", " ").replace("\r", " ").replace("\t", " ")

    # 2. Normaliser les caractères urdu via ton module
    text = normalize(text)

    # 3. Normaliser l'anglais
    text = normalize_english(text)

    # 3. Supprimer la ponctuation standard ET spécifique à l'ourdou/arabe
    # /!\ Attention : On retire l'apostrophe ici car les contractions ont déjà été traitées
    punctuation_pattern = r"[.,\/#!$%\^&\*;:{}=\-_`~()?\"\'\۔،؟—–•’«»]"
    text = re.sub(punctuation_pattern, " ", text)

    # 4. remplacer les caractères invisibles
    text = (
        text.replace("\u200e", "")
        .replace("\u200f", "")
        .replace("\u200c", "")
    )

    # 5. Nettoyer les espaces multiples résiduels
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def normalize_transcript(config: dict):
    """Lit le fichier pandas, normalise le texte et met à jour le CSV."""
    DATASETS = config.get("DATASETS", [])
    DATASET_PATH = Path(config.get("DATASET_PATH", "."))

    for dataset in DATASETS:
        metadata = DATASET_PATH / f"metadata_{dataset}.csv"

        if not metadata.exists():
            print(f"Fichier introuvable : {metadata}. Passage au suivant.")
            continue

        df = pd.read_csv(metadata)

        # Si 'transcription' n'est pas dans le CSV, on ne peut rien faire
        if "transcription" not in df.columns:
            print(
                f"Pas de colonne 'transcription' dans {metadata}. Skip."
            )
            continue

        # On sauvegarde l'ancienne version si ce n'est pas déjà fait
        if "raw_transcription" not in df.columns:
            df = df.rename(columns={"transcription": "raw_transcription"})

        # 1. On traite d'abord les contractions (qui ont besoin des apostrophes et des majuscules/minuscules)
        df["transcription"] = df["raw_transcription"].apply(clean_contractions)

        # 2. On applique ensuite le nettoyage global (urdu, ponctuation, espaces) sur le résultat des contractions
        df["transcription"] = df["transcription"].apply(normalize_text)

        # 3. Supprimer les lignes vides ou uniquement composées d'espaces
        df = df[df["transcription"].str.strip() != ""]

        # 4. Supprimer les lignes contenant des caractères non-urdu et non-latin
        df = df[df["transcription"].apply(sentence_contains_cs)]

        #5. Supprime les descriptions entre crochers
        df = df[df["transcription"].apply(remove_bracket_transcription)]

        print(f"transcriptions normalisées et nettoyées : {metadata}.")

        df.to_csv(metadata, index=False)