from datasets import load_dataset
from dotenv import load_dotenv
import os

load_dotenv()  # Charge les variables depuis .env
CACHE_DIR = '/workspace/hf_cache'
hf_token = os.getenv("HF_TOKEN")

# Vérifier que /workspace/ existe et est accessible
os.makedirs("/workspace/data", exist_ok=True)

# Remplacez par votre dataset (ex: "common_voice", "librispeech", ou un dataset privé)
dataset = load_dataset("ASLP-lab/UrduSpeech", split="train", token = hf_token, cache_dir=CACHE_DIR, num_proc=1)

# Sauvegarder au format ESPnet (Kaldi-style)
dataset.save_to_disk("workspace/data")