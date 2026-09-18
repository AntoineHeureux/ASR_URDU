from src.utils import load_config
from src.download_dataset import download_dataset
# from src.generate_metadata import generate_metadata
# from src.normalize_transcript import normalize_transcript
# from src.clean_dataset import clean_dataset
# from src.segment_audio import segment_audio
# from src.make_kaldi import make_kaldi

def run_pipeline(config: dict):
    generate_metadata(config)
    normalize_transcript(config)
    clean_dataset(config)
    segment_audio(config)
    make_kaldi(config)

if __name__ == "__main__":
    config_path = "/workspace/data_prep/config/config.yaml"
    config = load_config(config_path)
    download_dataset(config, urdu_speech = False)