import pandas as pd
import re
import sentencepiece as spm

# 1. Charger le modèle SentencePiece entraîné à la Step 5
# Remplacez le chemin par le fichier .model généré dans votre dossier exp/
sp = spm.SentencePieceProcessor()
sp.load("/workspace/espnet/egs2/urdu_dataset/asr1/data/ur_token_list/bpe_bpe2000/bpe.model")  # ex: data/token_list/bpe_unigram3000/bpe.model

# Compare la fragmentation anglais vs ourdou
english_words = ["meeting", "computer", "internet"]
urdu_words = ["زندگی", "محبت", "دنیا"]  # exemples

for w in english_words + urdu_words:
    print(w, "->", sp.encode(w, out_type=str))