import pandas as pd
from collections import defaultdict

df = pd.read_csv('/workspace/data/metadata_corpus.csv')

def is_urdu(char: str) -> bool:
    return "\u0600" <= char <= "\u06FF"

def is_english(char:str) -> bool:
    return "\u0000" <= char <= "\u007F"

URDU_LETTERS = set("اآبپتٹثجچحخدڈذرڑزژسشصضطظعغفقکگلمنںوہھءیے"
                    "ئۂۓ۰۱۲۳۴۵۶۷۸۹ۃؤ")

caracter_mapping = defaultdict(int)

for transcript in df['transcription']:
    cnt = 0
    for c in transcript:
        if not is_urdu(c) and not is_english(c):
            cnt += 1
        caracter_mapping[c] += 1
    if cnt > 0:
        print(f"Non-Urdu/English characters found: {cnt} in transcript: {transcript}")

df = pd.DataFrame(list(caracter_mapping.items()), columns=['Character', 'Count'])
df = df.sort_values(by='Count', ascending=False)
df['unicode'] = df['Character'].apply(lambda x: f"U+{ord(x):04X}")
df['urdu'] = df['Character'].apply(lambda x: x in URDU_LETTERS)


df.to_csv('/workspace/tokenizer/caracter_mapping.csv', index=False)