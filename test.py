import pandas as pd


df = pd.read_csv('/workspace/data/metadata_corpus.csv')
df['type'] = df['path'].apply(lambda x: x.split('/')[4])
df['duration'] = df['duration'] / 3600

df = df[['type', 'duration']].groupby('type').sum().sort_values(by='duration', ascending=False)

print(df)