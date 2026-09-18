import pandas as pd
import re
import sentencepiece as spm

# 1. Charger le modèle SentencePiece entraîné à la Step 5
# Remplacez le chemin par le fichier .model généré dans votre dossier exp/
sp = spm.SentencePieceProcessor()
sp.load("/workspace/espnet/egs2/urdu_dataset/asr1/data/ur_token_list/bpe_bpe_ur3000_en1000/bpe.model")  # ex: data/token_list/bpe_unigram3000/bpe.model


def analyser_fertilite_ligne(transcription: str, sp_model) -> pd.Series:
    """
    Analyse une transcription et compte les mots, tokens BPE et fertilité
    séparément pour l'Urdu et l'Anglais.
    """
    pattern_urdu = re.compile(r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]')
    pattern_english = re.compile(r'[a-zA-Z]')

    mots = str(transcription).strip().split()
    
    mots_urdu, tokens_urdu = 0, 0
    mots_en, tokens_en = 0, 0
    mots_autres, tokens_autres = 0, 0

    for mot in mots:
        mot_nettoye = re.sub(r'[^\w\s]', '', mot, flags=re.UNICODE)
        if not mot_nettoye:
            continue

        # Découpage du mot par le modèle BPE
        sub_tokens = sp_model.encode(mot_nettoye, out_type=str)
        nb_sub_tokens = len(sub_tokens)

        est_urdu = bool(pattern_urdu.search(mot_nettoye))
        est_english = bool(pattern_english.search(mot_nettoye))

        if est_urdu and not est_english:
            mots_urdu += 1
            tokens_urdu += nb_sub_tokens
        elif est_english and not est_urdu:
            mots_en += 1
            tokens_en += nb_sub_tokens
        else:
            mots_autres += 1
            tokens_autres += nb_sub_tokens

    mots_total = mots_urdu + mots_en + mots_autres
    tokens_total = tokens_urdu + tokens_en + tokens_autres

    return pd.Series({
        'mots_urdu': mots_urdu,
        'tokens_bpe_urdu': tokens_urdu,
        'mots_en': mots_en,
        'tokens_bpe_en': tokens_en,
        'mots_total': mots_total,
        'tokens_bpe_total': tokens_total
    })


def calculer_fertilite_corpus(df: pd.DataFrame, col_transcription: str = 'transcription', sp_model=sp) -> dict:
    """
    Calcule les statistiques et ratios de fertilité globaux sur tout le DataFrame.
    """
    # Analyse de chaque ligne
    res_df = df[col_transcription].apply(lambda text: analyser_fertilite_ligne(text, sp_model))
    
    # Somme sur l'ensemble du corpus
    totaux = res_df.sum()

    # Calcul des fertilités (tokens / mots)
    fertilit_urdu = totaux['tokens_bpe_urdu'] / totaux['mots_urdu'] if totaux['mots_urdu'] > 0 else 0.0
    fertilit_en = totaux['tokens_bpe_en'] / totaux['mots_en'] if totaux['mots_en'] > 0 else 0.0
    fertilit_globale = totaux['tokens_bpe_total'] / totaux['mots_total'] if totaux['mots_total'] > 0 else 0.0

    return {
        'fertilite_globale': round(fertilit_globale, 3),
        'fertilite_urdu': round(fertilit_urdu, 3),
        'fertilite_english': round(fertilit_en, 3),
        'details_corpus': totaux.to_dict()
    }


# ==========================================
# Exemple d'utilisation :
# ==========================================
data = {
    'utt_id': ['utt_001', 'utt_002'],
    'transcription': [
        "I am going to market drop kar dunga میں بازار جا رہا ہوں",
        "please call me back مہربانی فرما کر"
    ]
}
df = pd.read_csv('/workspace/data/metadata_benchmark.csv')

# Calcul sur le corpus
rapport = calculer_fertilite_corpus(df, col_transcription='transcription', sp_model=sp)

print("--- RAPPORT DE FERTILITÉ BPE ---")
print(f"Fertilité Globale  : {rapport['fertilite_globale']} tokens/mot")
print(f"Fertilité Urdu     : {rapport['fertilite_urdu']} tokens/mot")
print(f"Fertilité Anglais  : {rapport['fertilite_english']} tokens/mot")