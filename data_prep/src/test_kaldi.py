"""Validation des données Kaldi produites pour ESPnet.

Usage :
    import yaml
    from validate_kaldi import test_kaldi

    with open("config.yaml") as f:
        config = yaml.safe_load(f)
    ok = test_kaldi(config)   # True si aucun contrôle n'est en erreur

Clés de configuration utilisées :
    ESPNET_DATASET_PATH   dossier contenant train/ valid/ test/
    TRAIN, VALID, TEST    nom du dataset associé à chaque split (les splits absents sont ignorés)
    DATASETS              (optionnel) liste des datasets, pour vérifier la cohérence de la config
    AUDIO.SAMPLE_RATE, AUDIO.MIN_AUDIO_DURATION, AUDIO.MAX_AUDIO_DURATION   (optionnels)
"""
import math
import re
import unicodedata
import wave
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import soundfile as sf


REQUIRED = ('wav.scp', 'segments', 'text', 'utt2spk', 'spk2utt')
SPLIT_KEYS = (('train', 'TRAIN'), ('valid', 'VALID'), ('test', 'TEST'))
BAD_TEXT = {'nan', 'NaN', 'None'}  # artefacts typiques de str(NaN) avec pandas
INVISIBLE = set('\u200b\u200e\u200f\ufeff\u202a\u202b\u202c\u202d\u202e')
SEP = re.compile(r'[ \t]+')  # Kaldi ne coupe que sur espace/tabulation ASCII


@dataclass
class Params:
    sample_rate: int = None   # Hz
    min_dur: float = None     # s
    max_dur: float = None     # s
    tol: float = 0.05         # tolérance sur les durées (s)
    max_examples: int = 5     # exemples affichés par problème


class Report:
    def __init__(self, max_examples=5):
        self.max = max_examples
        self.items = {'ERREUR': defaultdict(list), 'AVERT': defaultdict(list)}

    def error(self, check, msg):
        self.items['ERREUR'][check].append(msg)

    def warn(self, check, msg):
        self.items['AVERT'][check].append(msg)

    def count(self, level):
        return len(self.items[level])

    def show(self):
        for level in ('ERREUR', 'AVERT'):
            for check, msgs in self.items[level].items():
                print(f'  [{level}] {check} ({len(msgs)})')
                for m in msgs[:self.max]:
                    print(f'      - {m}')
                if len(msgs) > self.max:
                    print(f'      ... +{len(msgs) - self.max} autre(s)')

    def summary(self):
        n_err, n_warn = self.count('ERREUR'), self.count('AVERT')
        print(f'  -> {"OK" if not n_err else "ÉCHEC"} : {n_err} contrôle(s) en erreur, {n_warn} avertissement(s)')
        return n_err


# --------------------------------------------------------------------------- #
# Lecture des fichiers
# --------------------------------------------------------------------------- #
def read_lines(path: Path, rep: Report):
    """Lit un fichier texte, contrôle l'encodage et le format des lignes.
    Retourne une liste de (numéro de ligne, ligne)."""
    name = path.name
    raw = path.read_bytes()
    if raw.startswith(b'\xef\xbb\xbf'):
        rep.error(f'{name}: encodage', 'BOM UTF-8 présent')
    if b'\r' in raw:
        rep.error(f'{name}: fins de ligne', 'retours chariot Windows (\\r) présents')
    if b'\x00' in raw:
        rep.error(f'{name}: encodage', 'octets NUL présents')
    try:
        content = raw.decode('utf-8-sig')
    except UnicodeDecodeError as e:
        rep.error(f'{name}: encodage', f'UTF-8 invalide ({e})')
        content = raw.decode('utf-8', errors='replace')
    content = content.replace('\r', '')

    if content and not content.endswith('\n'):
        rep.warn(f'{name}: fin de fichier', 'pas de retour à la ligne final')
    lines = content.split('\n')
    if lines and lines[-1] == '':
        lines.pop()

    out = []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            rep.error(f'{name}: ligne vide', f'ligne {n}')
            continue
        if line != line.strip():
            rep.error(f'{name}: espaces en début/fin de ligne', f'ligne {n}')
        elif '\t' in line:
            rep.error(f'{name}: tabulation', f'ligne {n}')
        out.append((n, line.strip()))
    return out


def load_table(path: Path, rep: Report, nfields=None, min_fields=2):
    """Charge un fichier 'clé valeur...' en dict {clé: valeur (str)}.
    Vérifie le nombre de champs, l'unicité des clés et le tri (ordre des octets)."""
    name = path.name
    table, prev = {}, None
    expected = nfields if nfields else f'>= {min_fields}'
    for n, line in read_lines(path, rep):
        parts = SEP.split(line)
        if (nfields and len(parts) != nfields) or len(parts) < min_fields:
            rep.error(f'{name}: nombre de champs',
                      f'ligne {n}: {len(parts)} champ(s) au lieu de {expected} -> {line[:60]!r}')
            continue
        key = parts[0]
        if key in table:
            rep.error(f'{name}: clés dupliquées', f'ligne {n}: {key}')
            continue
        if prev is not None and key < prev:
            rep.error(f'{name}: fichier non trié (ordre C requis)', f'ligne {n}: {key!r} après {prev!r}')
        table[key] = line[len(key):].lstrip(' \t')
        prev = key
    return table


# --------------------------------------------------------------------------- #
# Audio
# --------------------------------------------------------------------------- #
def audio_info(path: Path):
    """Retourne (fréquence, durée en s, nombre de canaux)."""
    if sf is not None:
        info = sf.info(str(path))
        return info.samplerate, info.duration, info.channels
    with wave.open(str(path), 'rb') as w:
        return w.getframerate(), w.getnframes() / w.getframerate(), w.getnchannels()


def check_audio(wav: dict, rep: Report, p: Params):
    """Vérifie chaque fichier de wav.scp. Retourne {reco_id: (fréquence, durée, canaux)}."""
    audio, seen, n_cmd = {}, defaultdict(list), 0
    for reco, value in wav.items():
        if value.endswith('|'):  # commande (sox, ffmpeg...) : non vérifiable
            n_cmd += 1
            continue
        path = Path(value)
        seen[str(path)].append(reco)
        if not path.is_absolute():
            rep.warn('wav.scp: chemin relatif', f'{reco}: {value}')
        if not path.is_file():
            rep.error('wav.scp: fichier audio introuvable', f'{reco}: {value}')
            continue
        if path.stat().st_size == 0:
            rep.error('wav.scp: fichier audio vide', f'{reco}: {value}')
            continue
        try:
            audio[reco] = audio_info(path)
        except Exception as e:
            rep.error('wav.scp: fichier audio illisible', f'{reco}: {value} ({e})')

    if n_cmd:
        rep.warn('wav.scp: entrées avec commande (pipe)', f'{n_cmd} entrée(s) non vérifiée(s)')
    for path, recos in seen.items():
        if len(recos) > 1:
            rep.warn('wav.scp: même fichier pour plusieurs reco_id', f'{path}: {recos}')

    if p.sample_rate:
        for reco, (sr, _, _) in audio.items():
            if sr != p.sample_rate:
                rep.error(f'audio: fréquence d\'échantillonnage != {p.sample_rate} Hz', f'{reco}: {sr} Hz')
    else:
        rates = Counter(a[0] for a in audio.values())
        if len(rates) > 1:
            rep.warn('audio: fréquences d\'échantillonnage différentes', str(dict(rates)))
    chans = Counter(a[2] for a in audio.values())
    if chans and set(chans) != {1}:
        rep.warn('audio: nombre de canaux != 1', str(dict(chans)))
    return audio


# --------------------------------------------------------------------------- #
# Validation d'un dossier (un split)
# --------------------------------------------------------------------------- #
def compare_keys(rep, name_a, a, name_b, b):
    label = f'utt_id: {name_a} vs {name_b}'
    for u in sorted(set(a) - set(b)):
        rep.error(label, f'{u} dans {name_a} mais pas dans {name_b}')
    for u in sorted(set(b) - set(a)):
        rep.error(label, f'{u} dans {name_b} mais pas dans {name_a}')


def validate_dir(d: Path, p: Params):
    rep = Report(p.max_examples)

    if not d.is_dir():
        rep.error('dossier absent', str(d))
        return rep, None
    missing = [f for f in REQUIRED if not (d / f).is_file()]
    if missing:
        rep.error('fichiers manquants', ', '.join(missing))
        return rep, None

    wav = load_table(d / 'wav.scp', rep)
    seg = load_table(d / 'segments', rep, nfields=4)
    text = load_table(d / 'text', rep)
    utt2spk = load_table(d / 'utt2spk', rep, nfields=2)
    spk2utt = load_table(d / 'spk2utt', rep)
    has_dur = (d / 'utt2dur').is_file()
    utt2dur = load_table(d / 'utt2dur', rep, nfields=2) if has_dur else None

    if not seg:
        rep.error('segments: vide', 'aucun énoncé')

    # --- cohérence des utt_id entre fichiers --------------------------------
    for name, tbl in (('text', text), ('utt2spk', utt2spk), ('utt2dur', utt2dur)):
        if tbl is not None:
            compare_keys(rep, 'segments', seg, name, tbl)

    # --- spk2utt <-> utt2spk -------------------------------------------------
    expected = defaultdict(list)
    for u, s in utt2spk.items():
        expected[s].append(u)
    found = {s: SEP.split(v) for s, v in spk2utt.items()}
    for s in sorted(set(expected) | set(found)):
        if s not in found:
            rep.error('spk2utt vs utt2spk', f'locuteur {s} absent de spk2utt')
        elif s not in expected:
            rep.error('spk2utt vs utt2spk', f'locuteur {s} absent de utt2spk')
        elif found[s] != sorted(expected[s]):
            rep.error('spk2utt vs utt2spk',
                      f'{s}: {len(expected[s])} énoncé(s) dans utt2spk, '
                      f'{len(found[s])} dans spk2utt (liste différente, en double ou non triée)')

    # --- ordre requis par Kaldi : tri par utt_id == tri par (speaker, utt_id) ---
    utts = list(utt2spk)
    if sorted(utts) != sorted(utts, key=lambda u: (utt2spk[u], u)):
        rep.error('ordre utt_id / speaker_id',
                  'trier par utt_id ne donne pas le même ordre que trier par speaker_id : '
                  'préfixer chaque utt_id par son speaker_id')

    # --- wav.scp / segments ---------------------------------------------------
    audio = check_audio(wav, rep, p)

    seg_dur, recos_used = {}, set()
    for utt, v in seg.items():
        reco, s, e = SEP.split(v)
        recos_used.add(reco)
        if reco not in wav:
            rep.error('segments: reco_id absent de wav.scp', f'{utt} -> {reco}')
        try:
            s, e = float(s), float(e)
        except ValueError:
            rep.error('segments: valeurs non numériques', f'{utt}: {v!r}')
            continue
        if not (math.isfinite(s) and math.isfinite(e)):
            rep.error('segments: valeurs non finies (nan/inf)', f'{utt}: {v!r}')
            continue
        if s < 0:
            rep.error('segments: début négatif', f'{utt}: {s}')
        if e != -1 and e <= s:
            rep.error('segments: fin <= début', f'{utt}: {s} -> {e}')
        end = None if e == -1 else e

        info = audio.get(reco)
        if info:
            audio_dur = info[1]
            if s >= audio_dur:
                rep.error('segments: début au-delà de la fin de l\'audio', f'{utt}: {s} >= {audio_dur:.2f}')
            elif end is not None and end > audio_dur + p.tol:
                rep.error('segments: fin au-delà de la fin de l\'audio', f'{utt}: {end} > {audio_dur:.2f}')
            if end is None:
                end = audio_dur
        seg_dur[utt] = None if end is None else end - s

    for reco in sorted(set(wav) - recos_used):
        rep.warn('wav.scp: reco_id sans segment', reco)

    # --- durées (bornes issues de la config) --------------------------------------
    for utt, dur in seg_dur.items():
        if dur is None:
            continue
        if p.min_dur is not None and dur < p.min_dur - p.tol:
            rep.error(f'énoncés plus courts que MIN_AUDIO_DURATION ({p.min_dur} s)', f'{utt}: {dur:.3f} s')
        elif p.max_dur is not None and dur > p.max_dur + p.tol:
            rep.error(f'énoncés plus longs que MAX_AUDIO_DURATION ({p.max_dur} s)', f'{utt}: {dur:.3f} s')

    if utt2dur is not None:
        for utt, v in utt2dur.items():
            try:
                dur = float(v)
            except ValueError:
                rep.error('utt2dur: valeur non numérique', f'{utt}: {v!r}')
                continue
            if not math.isfinite(dur) or dur <= 0:
                rep.error('utt2dur: durée invalide', f'{utt}: {v}')
            elif seg_dur.get(utt) is not None and abs(dur - seg_dur[utt]) > p.tol:
                rep.warn('utt2dur différent de (fin - début)', f'{utt}: {dur} vs {seg_dur[utt]:.3f}')

    # --- transcriptions -------------------------------------------------------
    for utt, t in text.items():
        if t in BAD_TEXT:
            rep.error('text: transcription invalide (NaN pandas ?)', f'{utt}: {t!r}')
        for ch in t:
            if ch in ' \t':
                continue
            if unicodedata.category(ch) == 'Cc':
                rep.error('text: caractère de contrôle', f'{utt}: U+{ord(ch):04X}')
                break
            if ch.isspace():
                rep.warn('text: espace Unicode non standard (NBSP...)', f'{utt}: U+{ord(ch):04X}')
                break
            if ch in INVISIBLE:
                rep.warn('text: caractère invisible (marque bidi, zéro-largeur...)', f'{utt}: U+{ord(ch):04X}')
                break

    # --- fichiers pour l'entraînement BPE (optionnels) --------------------------
    for name in ('train_bpe_ur', 'train_bpe_en'):
        f = d / name
        if f.is_file() and not read_lines(f, rep):
            rep.warn(f'{name}: fichier vide', 'aucune ligne')

    # --- statistiques -----------------------------------------------------------
    durs = [x for x in seg_dur.values() if x is not None]
    stats = f'{len(seg)} énoncés, {len(wav)} enregistrements, {len(spk2utt)} locuteurs'
    if durs:
        stats += (f', {sum(durs) / 3600:.2f} h '
                  f'(énoncé min/moy/max : {min(durs):.1f}/{sum(durs) / len(durs):.1f}/{max(durs):.1f} s)')
    info = {'utts': set(seg), 'recos': recos_used, 'spks': set(spk2utt), 'stats': stats}
    return rep, info


def check_splits(infos: dict, max_examples: int):
    """Détecte les recouvrements entre splits (fuite de données)."""
    rep = Report(max_examples)
    names = list(infos)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            for key, level, label in (('utts', rep.error, 'utt_id'),
                                      ('recos', rep.warn, 'reco_id'),
                                      ('spks', rep.warn, 'speaker_id')):
                common = infos[a][key] & infos[b][key]
                if common:
                    level(f'{label} partagés entre splits', f'{a}/{b}: {len(common)} (ex. {sorted(common)[:3]})')
    return rep


# --------------------------------------------------------------------------- #
# Point d'entrée
# --------------------------------------------------------------------------- #
def test_kaldi(config: dict) -> bool:
    """Exécute tous les contrôles sur les splits définis dans `config`.
    Affiche un rapport et retourne True si aucun contrôle n'est en erreur."""
    audio_cfg = config.get('AUDIO') or {}
    params = Params(sample_rate=audio_cfg.get('SAMPLE_RATE'),
                    min_dur=audio_cfg.get('MIN_AUDIO_DURATION'),
                    max_dur=audio_cfg.get('MAX_AUDIO_DURATION'))

    # --- configuration ----------------------------------------------------------
    print('=== Configuration ===')
    cfg_rep = Report(params.max_examples)
    root = Path(config['ESPNET_DATASET_PATH']) if config.get('ESPNET_DATASET_PATH') else None
    splits = [(name, config[key]) for name, key in SPLIT_KEYS if config.get(key)]

    if root is None:
        cfg_rep.error('config: ESPNET_DATASET_PATH manquant', 'clé absente ou vide')
    elif not root.is_dir():
        cfg_rep.error('config: ESPNET_DATASET_PATH introuvable', str(root))
    if not splits:
        cfg_rep.error('config: aucun split défini', 'TRAIN, VALID et TEST sont absents ou vides')
    datasets = config.get('DATASETS')
    if datasets:
        for name, ds in splits:
            if ds not in datasets:
                cfg_rep.error('config: dataset absent de DATASETS', f'{name.upper()}={ds!r} (DATASETS={datasets})')
    if sf is None:
        print('  Note : soundfile non installé, lecture audio limitée aux WAV PCM (pip install soundfile).')
    cfg_rep.show()
    total_errors = cfg_rep.summary()
    if root is None or not root.is_dir() or not splits:
        print('\nRésultat global : ÉCHEC')
        return False

    # --- un rapport par split -----------------------------------------------------
    infos = {}
    for name, dataset in splits:
        d = root / name
        print(f'\n=== {name} (dataset "{dataset}") : {d} ===')
        rep, info = validate_dir(d, params)
        if info:
            infos[name] = info
            print(f'  {info["stats"]}')
        rep.show()
        total_errors += rep.summary()

    # --- recouvrements entre splits -------------------------------------------------
    if len(infos) > 1:
        print('\n=== Entre splits ===')
        rep = check_splits(infos, params.max_examples)
        rep.show()
        total_errors += rep.summary()

    ok = total_errors == 0
    print('\nRésultat global :', 'OK' if ok else 'ÉCHEC')
    return ok