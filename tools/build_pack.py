#!/usr/bin/env python3
"""Convert a Samples From Mars pack into Digitakt (original) ready material.

Usage: python3 tools/build_pack.py "808 From Mars" [--out out] [--jobs 8]

Produces out/<Pack>/
  samples/Kits/<NN Kit>/<TT Sample>.wav   48 kHz / 16-bit / mono, track-ordered
  samples/Hits/<Instrument>/...           every individual hit, same format
  pack.json                               kits -> sounds (name, tags, sample)
  KITS.md                                 printable kit sheet
The source pack is only read, never modified.
"""
import argparse, json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

NAME_MAX = 15  # Digitakt sound name length

# filename prefix -> (short code, Digitakt sound tag name). List order is also
# the track order used for kits that have no SFZ mapping. Specific before generic.
P, FX = "PERCUSSION", "SOUND FX"
INSTRUMENTS = [
    (r"^BD\b", "BD", "KICK"), (r"^SD\b", "SD", "SNARE"),
    (r"^Clap\b", "CP", "CLAP"), (r"^Rim\b", "RS", "RIMSHOT"),
    (r"^Tom Low?\b", "LT", "TOM"), (r"^Tom Mid\b", "MT", "TOM"),
    (r"^Tom Hi\b", "HT", "TOM"), (r"^Tom\b", "TM", "TOM"),
    (r"^CH\b", "CH", "HI-HAT"), (r"^HH\b(?=.*\bCH\b)", "CH", "HI-HAT"),
    (r"^OH\b", "OH", "HI-HAT"), (r"^HH\b(?=.*\bOH\b)", "OH", "HI-HAT"),
    (r"^HH\b", "HH", "HI-HAT"),
    (r"^Cym(bal)?\b", "CY", "CYMBAL"), (r"^Ride\b", "RD", "CYMBAL"),
    (r"^Crash\b", "CR", "CYMBAL"),
    (r"^Cowbell\b", "CB", "COWBELL"),
    (r"^Conga Low\b", "LC", P), (r"^Conga Mid\b", "MC", P), (r"^Conga Hi\b", "HC", P),
    (r"^Conga\b", "CG", P), (r"^Bongo\b", "BG", P),
    (r"^Claves?\b", "CL", P), (r"^Maracas\b", "MA", P), (r"^Shaker\b", "SH", P),
    (r"^Cabasa\b", "CA", P), (r"^Tamb\b", "TB", P), (r"^Triangle\b", "TR", P),
    (r"^Guiro\b", "GU", P), (r"^Block\b", "BL", P), (r"^Bell\b", "BE", P),
    (r"^Click\b", "CK", P), (r"^Smack\b", "SM", P),
    (r"^Laser\b", "LZ", FX), (r"^Blip\b", "BP", FX), (r"^Stun\b", "ST", FX),
    (r"^Rip\b", "RP", FX), (r"^Echo\b", "EC", FX), (r"^Duck\b", "DK", FX),
    (r"^FX\b", "FX", FX),
]
ABBREV = [(r"\bDecay\b", "D"), (r"\bTone\b", "T"), (r"\bTape\b", "Tp"),
          (r"\bSaturated\b|\bSat\b", "St"), (r"\bCombo\b", "Cmb"),
          (r"\bShot\b", ""), (r"\bMPC60\b", "M60"), (r"\bNoise\b", "Nz"),
          (r"\bClick\b", "Clk"),
          # added for 909 / Vinyl packs
          (r"\bStandard\b", "Std"), (r"\bVarious\b", "Var"), (r"\bMedium\b", "Med"),
          (r"\bColor\b", "Col"), (r"\bClean\b", "Cln"), (r"\bShort\b", "Sht"),
          (r"\bDelay\b", "Dly"), (r"\bVerb\b", "Vb"), (r"\bFlange\b", "Flg"),
          (r"\bPhase\b", "Ph"), (r"\bCrunch\b", "Cr"), (r"\bLite\b", "Lt"),
          (r"\bSharp\b", "Shp"), (r"\bHeavy\b", "Hvy"), (r"\bCrackle\b", "Crk"),
          (r"\bDrumulator\b", "Drmu"), (r"\bMachinedrum\b", "MD"),
          (r"\bMonomachine\b", "MnM"), (r"\bLindrum\b", "Lind"), (r"\bMinipops\b", "Mpop"),
          (r"\bPerkons\b", "Perk"), (r"\bModular\b", "Mod"), (r"\bClaptrap\b", "CTrp")]


def strip_num(name):
    return re.sub(r"^\d+\.\s*", "", name)


def classify(stem):
    for rank, (pat, code, tag) in enumerate(INSTRUMENTS):
        m = re.match(pat, stem, re.I)
        if m:
            rest = stem[m.end():]
            if stem[:2].upper() == "HH" and code in ("CH", "OH"):
                rest = re.sub(rf"\b{code}\b", "", rest)
            return code, tag, rest, rank
    return "XX", "PERCUSSION", " " + stem, len(INSTRUMENTS)


def fit_name(prefix, rest, limit=NAME_MAX):
    """Shorten `rest` so prefix + rest fits the Digitakt name limit, keeping a
    trailing take number (e.g. "Vinyl 04") and shortening the middle words."""
    toks = rest.split()
    tail = toks.pop() if toks and re.search(r"\d", toks[-1]) else ""

    def render():
        return " ".join([prefix] + toks + ([tail] if tail else []))

    steps = 0
    while len(render()) > limit and steps < 200:
        steps += 1
        if tail and len(tail) > 1 and tail.startswith("0"):
            tail = tail.lstrip("0") or "0"            # "04" -> "4"
            continue
        # model names like 606, LM1, DMX, CR78 are kept intact
        free = [k for k, t in enumerate(toks)
                if not (re.search(r"\d", t) or (t.isupper() and len(t) <= 4))]
        long_ = [k for k in free if len(toks[k]) > 2]
        if long_:
            i = max(long_, key=lambda k: (len(toks[k]), k))
            toks[i] = toks[i][:-1]                     # shave the longest descriptive word
        elif free:
            toks.pop(free[-1])                         # then drop descriptive words
        elif toks:
            toks.pop()
        else:
            break
    return render()[:limit].rstrip()


def sound_name(kit_no, stem, pack_tag):
    code, tag, rest, _ = classify(stem)
    rest = re.sub(rf"\b{re.escape(pack_tag)}\b", "", rest) if pack_tag else rest
    if code == "TM":  # "Tom 606 Standard Hi Vinyl 01" -> HT
        m = re.search(r"\b(Hi|Mid|Low?)\b", rest, re.I)
        if m:
            code = {"h": "HT", "m": "MT", "l": "LT"}[m.group(1)[0].lower()]
            rest = rest[:m.start()] + rest[m.end():]
    for pat, rep in ABBREV:
        rest = re.sub(pat, rep, rest)
    # "D C 04" -> "DC04": glue letter/number variant markers together
    rest = re.sub(r"\b([A-Z]) (?=[A-Z0-9])", r"\1", " ".join(rest.split()))
    rest = re.sub(r"\b([A-Z]) (?=\d)", r"\1", rest)
    return fit_name(f"K{kit_no:02d} {code}", rest), tag


def sfz_order(pack, kit_name):
    """Map sample filename -> lokey from the pack's SFZ kit file, if any."""
    for sfz in pack.glob("SFZ/**/*.sfz"):
        if strip_num(sfz.stem).split(" - ")[0].lower() == kit_name.lower():
            order = {}
            for m in re.finditer(r"sample=(.+?\.wav)\s+lokey=(\d+)", sfz.read_text(errors="replace")):
                order[m.group(1).replace("\\", "/").split("/")[-1]] = int(m.group(2))
            return order
    return {}


def convert(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return
    subprocess.run(["sox", "-q", "-G", str(src), "-b", "16", "-c", "1", str(dst),
                    "remix", "-", "rate", "-v", "48000", "dither", "-s"], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("--out", default="out")
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()

    pack = Path(a.pack).resolve()
    wav = pack / "WAV"
    if not wav.is_dir():
        sys.exit(f"no WAV folder in {pack}")
    pack_name = pack.name
    pack_tag = (re.match(r"^(\S+)", pack_name) or [None, ""])[1]  # "808"
    out = Path(a.out).resolve() / pack_name
    jobs, kits = [], []
    # Names already in pack.json are kept: they may already be sound names on the device.
    prev = {}
    if (out / "pack.json").exists():
        prev = {x["source"]: x["name"] for k in json.loads((out / "pack.json").read_text())["kits"]
                for x in k["sounds"]}

    kit_dirs = sorted(d for d in wav.glob("*Kits/*") if d.is_dir())
    for kit_no, kd in enumerate(kit_dirs, 1):
        kit_name = strip_num(kd.name)
        order = sfz_order(pack, kit_name)
        samples = sorted((p for p in kd.glob("*.wav")),
                         key=lambda p: (order.get(p.name, 999), classify(p.stem)[3], p.name))
        sounds, used = [], set()
        for track, src in enumerate(samples, 1):
            name, tag = sound_name(kit_no, src.stem, pack_tag)
            name = prev.get(str(src.relative_to(pack)), name)
            base, n = name, 2
            while name in used:
                name = f"{base[:NAME_MAX - len(str(n))]}{n}"; n += 1
            used.add(name)
            rel = Path("samples/Kits") / f"{kit_no:02d} {kit_name}" / f"{track:02d} {src.name}"
            jobs.append((src, out / rel))
            sounds.append({"track": track, "name": name, "tags": [tag],
                           "sample": str(rel), "source": str(src.relative_to(pack)),
                           "sfz_key": order.get(src.name)})
        kits.append({"no": kit_no, "name": kit_name, "sounds": sounds})

    hits_root = next((d for d in wav.glob("*Individual Hits") if d.is_dir()), None)
    n_hits = 0
    if hits_root:
        for src in sorted(hits_root.rglob("*.wav")):
            rel = Path(*[strip_num(p) for p in src.relative_to(hits_root).parts])
            jobs.append((src, out / "samples/Hits" / rel)); n_hits += 1

    with ThreadPoolExecutor(a.jobs) as ex:
        list(ex.map(lambda j: convert(*j), jobs))

    (out / "pack.json").write_text(json.dumps(
        {"pack": pack_name, "bank": pack_tag, "format": "48kHz/16bit/mono",
         "kits": kits, "hits": n_hits}, indent=2))
    lines = [f"# {pack_name} — Digitakt kits\n"]
    for k in kits:
        lines += [f"\n## K{k['no']:02d} {k['name']}\n", "| Trk | Sound name | Tag | Sample |", "|---|---|---|---|"]
        lines += [f"| {s['track']} | `{s['name']}` | {s['tags'][0]} | {Path(s['source']).name} |" for s in k["sounds"]]
    (out / "KITS.md").write_text("\n".join(lines) + "\n")
    print(f"{pack_name}: {len(kits)} kits, {sum(len(k['sounds']) for k in kits)} kit sounds, "
          f"{n_hits} hits, {len(jobs)} files -> {out}")


if __name__ == "__main__":
    main()
