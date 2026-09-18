import pandas as pd
import re

def analyser_transcription_ligne(transcription: str) -> pd.Series:
    """
    Analyse une seule chaîne de transcription et renvoie une Série pandas
    avec le nombre de mots par catégorie.
    """
    # Plages Unicode : Persano-Arabe pour l'Urdu, Latin pour l'Anglais
    pattern_urdu = re.compile(r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]')
    pattern_english = re.compile(r'[a-zA-Z]')

    mots = str(transcription).strip().split()
    nb_urdu = 0
    nb_english = 0
    nb_autres = 0

    for mot in mots:
        # Nettoyage des signes de ponctuation
        mot_nettoye = re.sub(r'[^\w\s]', '', mot, flags=re.UNICODE)
        
        if not mot_nettoye:
            continue

        est_urdu = bool(pattern_urdu.search(mot_nettoye))
        est_english = bool(pattern_english.search(mot_nettoye))

        if est_urdu and not est_english:
            nb_urdu += 1
        elif est_english and not est_urdu:
            nb_english += 1
        else:
            # Ponctuation seule, chiffres ou mots hybrides (code-switched dans le même mot)
            nb_autres += 1

    nb_total = nb_urdu + nb_english + nb_autres

    return pd.Series({
        'nb_mots_urdu': nb_urdu,
        'nb_mots_english': nb_english,
        'nb_mots_autres_ou_mixtes': nb_autres,
        'nb_mots_total': nb_total
    })


def ajouter_statistiques_mots_df(df: pd.DataFrame, col_transcription: str = 'transcription') -> pd.DataFrame:
    """
    Applique l'analyse sur la colonne de transcription et ajoute les nouvelles colonnes au DataFrame.
    """
    # Application de la fonction ligne par ligne via .apply()
    nouvelles_colonnes = df[col_transcription].apply(analyser_transcription_ligne)
    df = pd.concat([df, nouvelles_colonnes], axis=1)

    df['proportion_urdu'] = df['nb_mots_urdu'] / df['nb_mots_total']
    df['proportion_english'] = df['nb_mots_english'] / df['nb_mots_total']
    df['proportion_autres'] = df['nb_mots_autres_ou_mixtes'] / df['nb_mots_total']

    # Concaténation des nouvelles colonnes dans le DataFrame d'origine
    return df


# ==========================================
# Exemple d'utilisation avec un DataFrame
# ==========================================

df = pd.read_csv('/workspace/data/metadata_benchmark.csv')

# 2. Ajout des colonnes de comptage
df_analyse = ajouter_statistiques_mots_df(df, col_transcription='transcription')

# 3. Affichage du résultat
print(df_analyse[['nb_mots_urdu', 'nb_mots_english', 'nb_mots_autres_ou_mixtes', 'nb_mots_total']].describe())
print(df_analyse[['proportion_urdu', 'proportion_english', 'proportion_autres']].describe())