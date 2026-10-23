#!/usr/bin/env python3
"""
data_augmentation.py : simulation de dégradations "radio" (filtrage, bande
étroite, compression dynamique, codecs avec perte) sur un répertoire Kaldi.

Entrée  : data_in/{wav.scp,text,utt2spk[,segments]}
Sortie  : data_out/{wav.scp,text,utt2spk,spk2utt,augment_log.tsv} + wav 16 kHz mono

- Reproductible : un générateur aléatoire par énoncé, dérivé de (seed, uttid).
  Même graine + mêmes entrées => mêmes paramètres de dégradation, quel que
  soit l'ordre de traitement ou le nombre de jobs.
- Gère wav.scp avec chemins simples OU pipes Kaldi ("sox ... speed 0.9 |"),
  avec ou sans fichier `segments`.
- Contrôle de la part de données : --fraction ou --clean-ratio.

Exemple :
    python data_augmentation.py data/train_sp data/train_sp_radio /chemin/wav_radio \
        --seed 42 --clean-ratio 0.6 --jobs 16
"""
import argparse
import hashlib
import os
import random
import shlex
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


# --------------------------------------------------------------------------
# Chaînes de dégradation. Chaque fonction tire ses paramètres avec `rng`.
# Retour : (nom, filtre ffmpeg, options de codec, extension, encodeur requis)
# --------------------------------------------------------------------------
def chain_mp3(rng):      # webradio : bande réduite + MP3 bas débit
    lp = rng.randint(3500, 8000)
    br = rng.randint(24, 96)
    return ("mp3", f"highpass=f=100,lowpass=f={lp}",
            ["-c:a", "libmp3lame", "-b:a", f"{br}k"], "mp3", "libmp3lame")


def chain_phone(rng):    # téléphone / AM : 300-3400 Hz, 8 kHz, G.711 µ-law
    return ("phone", "highpass=f=300,lowpass=f=3400",
            ["-ar", "8000", "-c:a", "pcm_mulaw"], "wav", None)


def chain_aac(rng):      # DAB+ / streaming : compresseur + limiteur + AAC
    thr = rng.randint(-26, -16)
    ratio = rng.randint(3, 8)
    br = rng.randint(32, 80)
    return ("aac",
            f"acompressor=threshold={thr}dB:ratio={ratio},alimiter=limit=0.9",
            ["-c:a", "aac", "-b:a", f"{br}k"], "m4a", "aac")


def chain_opus(rng):     # voix bas débit
    hp = rng.randint(80, 200)
    br = rng.randint(12, 32)
    return ("opus", f"highpass=f={hp}",
            ["-c:a", "libopus", "-application", "voip", "-b:a", f"{br}k"],
            "opus", "libopus")


CHAINS = {"mp3": chain_mp3, "phone": chain_phone, "aac": chain_aac, "opus": chain_opus}


# --------------------------------------------------------------------------
# Utilitaires
# --------------------------------------------------------------------------
def read_scp(path):
    """Lit un fichier Kaldi 'clé valeur' (la valeur peut contenir des espaces)."""
    d = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            k, _, v = line.partition(" ")
            d[k] = v
    return d


def utt_rng(seed, uttid):
    h = hashlib.sha256(f"{seed}:{uttid}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(h[:8], "big"))


def available_encoders(ffmpeg):
    out = subprocess.run([ffmpeg, "-hide_banner", "-encoders"],
                         capture_output=True, text=True, check=True).stdout
    names = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].startswith(("A", "V", "S")) and len(parts[0]) == 6:
            names.add(parts[1])
    return names


class StepError(Exception):
    pass


def run_step(cmd, shell):
    """Lance une commande, renvoie (code retour, stderr). stderr est capturé :
    il n'apparaît que dans le message d'échec (plus de bruit 'sox WARN')."""
    r = subprocess.run(cmd, shell=shell, executable="/bin/bash" if shell else None,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.PIPE, text=True, errors="replace")
    return r.returncode, r.stderr.strip()


def degrade(args, uttid, src, seg, wdir, chain_names):
    rng = utt_rng(args.seed, uttid)
    name = chain_names[rng.randrange(len(chain_names))]
    cname, af, codec, ext, _ = CHAINS[name](rng)
    out = wdir / f"{args.prefix}{uttid}.wav"

    # "-ss 0.0" sur une entrée non seekable (pipe) fait échouer ffmpeg ("could not seek to
    # position 0.000") : il produit alors un fichier vide. On n'émet -ss que si début > 0.
    cut = ""
    if seg:
        cut = (f"-ss {seg[0]} " if seg[0] > 0 else "") + f"-to {seg[1]}"
    src = src.strip()
    if src.endswith("|"):                    # pipe Kaldi
        producer, inp = src[:-1].strip() + " | ", "pipe:0"
    else:                                    # simple chemin
        producer, inp = "", shlex.quote(src)

    with tempfile.TemporaryDirectory(dir=args.tmp_dir) as td:
        tmp = os.path.join(td, f"t.{ext}")
        enc = " ".join(shlex.quote(c) for c in codec)
        # Pas de "set -o pipefail" : avec -to, ffmpeg s'arrête et ferme le pipe, ce qui
        # tue sox/ffmpeg amont par SIGPIPE (code 141). Ce n'est pas une erreur ; le code
        # retour du pipeline est donc celui de la dernière commande (ffmpeg).
        cmd1 = (f"{producer}{shlex.quote(args.ffmpeg)} -loglevel error -y "
                f"{cut} -i {inp} -af {shlex.quote(af)} {enc} {shlex.quote(tmp)}")
        rc1, err1 = run_step(cmd1, True)
        size = os.path.getsize(tmp) if os.path.exists(tmp) else 0
        rc2, err2 = None, ""
        if rc1 == 0 and size > 0:
            cmd2 = [args.ffmpeg, "-loglevel", "error", "-y", "-i", tmp,
                    "-ar", "16000", "-ac", "1", str(out)]
            rc2, err2 = run_step(cmd2, False)
        failed = rc1 != 0 or size == 0 or rc2 != 0
        if failed and args.debug_dir:
            d = Path(args.debug_dir)
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{uttid}.cmd.txt").write_text(
                f"cmd1: {cmd1}\nrc1={rc1} taille_temp={size} rc2={rc2}\n"
                f"stderr1: {err1}\nstderr2: {err2}\n", encoding="utf-8")
            if size > 0:
                shutil.copy(tmp, d / f"{uttid}.{ext}")
        if failed:
            raise StepError(f"[{cname}] encodage rc={rc1}, fichier temp={size} octets, "
                            f"décodage rc={rc2} | {(err1 or err2)[:300]}")
    if not out.exists() or out.stat().st_size <= 44:
        raise StepError(f"[{cname}] wav de sortie vide")
    desc = f"{cname}\t{af}\t{' '.join(codec)}"
    return str(out), desc


# --------------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("data_in")
    p.add_argument("data_out")
    p.add_argument("wav_dir", help="dossier où écrire les wav dégradés")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--prefix", default="rad_", help="préfixe des utt-id et spk-id")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--fraction", type=float, default=1.0,
                       help="part des énoncés à dégrader (0-1). Part de propre = 1/(1+fraction)")
    group.add_argument("--clean-ratio", type=float, default=None,
                       help="part de données propres visée dans (propre + radio), "
                            "entre 0.5 et 1 (ex. 0.6 => fraction=0.667)")
    p.add_argument("--chains", default=",".join(CHAINS),
                   help=f"chaînes à utiliser, parmi : {','.join(CHAINS)}")
    p.add_argument("--jobs", type=int, default=8)
    p.add_argument("--ffmpeg", default="ffmpeg")
    p.add_argument("--debug-dir", default=None,
                   help="en cas d'échec, y sauver la commande, le stderr et le fichier temporaire")
    p.add_argument("--limit", type=int, default=None,
                   help="ne traiter que les N premiers énoncés (pour déboguer)")
    p.add_argument("--tmp-dir", default=None,
                   help="dossier pour les fichiers temporaires (défaut : $TMPDIR ou /tmp)")
    args = p.parse_args()

    # --- fraction effective
    if args.clean_ratio is not None:
        if not 0.5 <= args.clean_ratio <= 1.0:
            sys.exit("--clean-ratio doit être entre 0.5 et 1.0 (sinon il faudrait "
                     "dupliquer des énoncés dégradés)")
        fraction = 1.0 / args.clean_ratio - 1.0
    else:
        fraction = args.fraction
    if not 0.0 < fraction <= 1.0:
        sys.exit("fraction hors de ]0, 1]")

    # --- chaînes et encodeurs
    chain_names = [c.strip() for c in args.chains.split(",") if c.strip()]
    unknown = [c for c in chain_names if c not in CHAINS]
    if unknown:
        sys.exit(f"chaînes inconnues : {unknown}")
    encs = available_encoders(args.ffmpeg)
    for c in chain_names:
        needed = CHAINS[c](random.Random(0))[4]
        if needed and needed not in encs:
            sys.exit(f"ffmpeg n'a pas l'encodeur '{needed}' (chaîne '{c}'). "
                     f"Retire-la avec --chains.")

    din, dout = Path(args.data_in), Path(args.data_out)
    wdir = Path(args.wav_dir).resolve()      # chemins absolus dans wav.scp
    for f in ("wav.scp", "text", "utt2spk"):
        if not (din / f).exists():
            sys.exit(f"fichier manquant : {din / f}")
    dout.mkdir(parents=True, exist_ok=True)
    wdir.mkdir(parents=True, exist_ok=True)
    if args.tmp_dir:
        tdir = Path(args.tmp_dir).resolve()
        if not tdir.parent.is_dir():
            sys.exit(f"--tmp-dir : le dossier parent {tdir.parent} n'existe pas "
                     f"(faute de frappe ?)")
        tdir.mkdir(exist_ok=True)
        args.tmp_dir = str(tdir)
    for label, d in (("temp", args.tmp_dir or tempfile.gettempdir()), ("wav", str(wdir))):
        free = shutil.disk_usage(d).free / 1e9
        print(f"dossier {label} : {d}  ({free:.1f} Go libres)", flush=True)

    wav = read_scp(din / "wav.scp")
    text = read_scp(din / "text")
    utt2spk = read_scp(din / "utt2spk")
    segs = {}
    if (din / "segments").exists():
        for k, v in read_scp(din / "segments").items():
            rec, s, e = v.split()
            segs[k] = (rec, float(s), float(e))

    utts = sorted(u for u in text if u in utt2spk)
    if fraction < 1.0:
        k = int(round(len(utts) * fraction))
        utts = sorted(random.Random(args.seed).sample(utts, k))
    if args.limit:
        utts = utts[:args.limit]
    print(f"{len(utts)} énoncés à dégrader (fraction={fraction:.3f}, seed={args.seed}, "
          f"chaînes={chain_names})", flush=True)

    def job(u):
        try:
            if u in segs:
                rec, s, e = segs[u]
                path, desc = degrade(args, u, wav[rec], (s, e), wdir, chain_names)
            else:
                path, desc = degrade(args, u, wav[u], None, wdir, chain_names)
            return u, path, desc
        except Exception as exc:                       # noqa: BLE001
            print(f"[ECHEC] {u}: {exc}", file=sys.stderr, flush=True)
            return u, None, None

    results = {}
    with ThreadPoolExecutor(args.jobs) as ex:
        for i, (u, path, desc) in enumerate(ex.map(job, utts), 1):
            if path:
                results[u] = (path, desc)
            if i % 1000 == 0:
                print(f"  {i}/{len(utts)}", flush=True)

    ok = [u for u in utts if u in results]
    pre = args.prefix
    with open(dout / "wav.scp", "w", encoding="utf-8") as w, \
         open(dout / "text", "w", encoding="utf-8") as t, \
         open(dout / "utt2spk", "w", encoding="utf-8") as s, \
         open(dout / "augment_log.tsv", "w", encoding="utf-8") as lg:
        for u in ok:
            w.write(f"{pre}{u} {results[u][0]}\n")
            t.write(f"{pre}{u} {text[u]}\n")
            s.write(f"{pre}{u} {pre}{utt2spk[u]}\n")
            lg.write(f"{pre}{u}\t{results[u][1]}\n")

    spk2utt = {}
    for u in ok:
        spk2utt.setdefault(f"{pre}{utt2spk[u]}", []).append(f"{pre}{u}")
    with open(dout / "spk2utt", "w", encoding="utf-8") as f:
        for spk in sorted(spk2utt):
            f.write(f"{spk} {' '.join(sorted(spk2utt[spk]))}\n")

    print(f"Terminé : {len(ok)}/{len(utts)} énoncés écrits dans {dout}")
    if len(ok) < len(utts):
        print(f"Attention : {len(utts) - len(ok)} échecs (voir stderr)", file=sys.stderr)


if __name__ == "__main__":
    main()