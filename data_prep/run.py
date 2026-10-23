from src.utils import load_config
#from src.download_dataset import download_dataset
#from src.generate_metadata import generate_metadata
#from src.split_dataset import split_dataset
#from src.normalize_transcript import normalize_transcript
#from src.segment_audio import segment_audio
from src.data_augmentation import augment_data
#from src.make_kaldi import make_kaldi
#from src.test_kaldi import test_kaldi

def run_pipeline(config: dict):
    generate_metadata(config)
    normalize_transcript(config)
    split_dataset(config)
    segment_audio(config)
    make_kaldi(config)

if __name__ == "__main__":
    config_path = "/workspace/data_prep/config/config.yaml"
    config = load_config(config_path)
    #download_dataset(config, urdu_speech = False)
    #generate_metadata(config)
    #split_dataset(config)
    #normalize_transcript(config)
    #segment_audio(config)
    augment_data(config)
    #make_kaldi(config)
    #test_kaldi(config)