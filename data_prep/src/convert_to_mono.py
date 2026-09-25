import os
from pathlib import Path
import torchaudio
import pandas as pd
from tqdm import tqdm

def convert(audio_path, sample_rate_target):
    try:
        info = torchaudio.info(audio_path)
        
        # Vérifie si le fichier nécessite une conversion (stéréo ou rate != sample_rate_target)
        if info.num_channels > 1 or info.sample_rate != sample_rate_target:
            waveform, sample_rate = torchaudio.load(audio_path)
            
            # Conversion en mono si nécessaire
            if info.num_channels > 1:
                waveform = waveform.mean(dim=0, keepdim=True)
            
            # Resampling à 16kHz si nécessaire
            if sample_rate != sample_rate_target:
                resampler = torchaudio.transforms.Resample(orig_freq=sample_rate, new_freq=sample_rate_target)
                waveform = resampler(waveform)
            
            # Écriture du fichier corrigé
            torchaudio.save(audio_path, waveform, sample_rate_target)
            return True
    except Exception as e:
        print(f"Erreur sur {audio_path}: {e}")
    return False

def convert_to_mono(config:dict):
    DATASET_PATH = Path(config.get("DATASET_PATH", "."))
    SAMPLE_RATE = config.get("AUDIO", {}).get("SAMPLE_RATE", 16000)

    df = pd.read_csv(os.path.join(DATASET_PATH, 'metadata.csv'))
    converted_count = 0
    nb_files = len(df['path'])
# Enveloppement de la boucle avec tqdm
    for file in tqdm(df['path'], desc="Traitement des audios", unit="fichier"):
        if str(file).endswith((".wav", ".flac", ".mp3")):
            if convert(file, SAMPLE_RATE):
                converted_count += 1

    print(f"Terminé ! {converted_count} fichiers ont été convertis.")