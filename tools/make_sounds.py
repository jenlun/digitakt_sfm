#!/usr/bin/env python3
"""Generate Digitakt (OG) .dtsnd Sounds for a pack built by build_pack.py.

The kit samples must already be on the +Drive (Transfer: drag
out/<Pack>/samples/Kits/<NN Kit> folders to <device-root>). Sample size, hash
and ID are read from the device over USB (read-only, see dt_query.py) because
the hash is computed by the Digitakt and cannot be derived locally.

  .venv/bin/python tools/make_sounds.py "808 From Mars" [--device-root /] [--kits 1,2]

Format notes: tools/DTSND_FORMAT.md
"""
import argparse, json, struct, sys, zipfile, zlib
from pathlib import Path

import lz4.block

sys.path.insert(0, str(Path(__file__).parent))
from dt_query import Digitakt  # noqa: E402

# Decompressed 160-byte sound from the "B001 K01 BD ADC04" export (FW 1.54),
# default params as saved from a +Drive slot.
TEMPLATE = bytes.fromhex(
    "beefbace00000003000000014b303120424420414443303400000000000070007000040004004000400000000000"
    "000001000000000000000000400040004000030000000900000078000000640001007f00000040000000400000"
    "00400000007f000000000000007f00400000000000000040006e00000000000000000100080000000100001c7c"
    "9474ba4700016d7000001c7b0000001a001b0000bacef00c")
assert len(TEMPLATE) == 160

OFF_TAGS, OFF_NAME, OFF_ID, OFF_HASH, OFF_SIZE, OFF_ID2 = 8, 12, 132, 136, 140, 144

# Digitakt OG sound tags; list index = bit in the tag mask (verified from an
# all-tags export: manifest order matches bits 0..31).
TAG_NAMES = ["KICK", "SNARE", "RIMSHOT", "CLAP", "TOM", "PERCUSSION", "HI-HAT", "CYMBAL",
             "COWBELL", "SYNTH", "BASS", "LEAD", "PAD", "TEXTURE", "CHORD", "SOUND FX",
             "ELECTRONIC", "METALLIC", "ACOUSTIC", "ATMOSPHERIC", "NOISY", "GLITCH", "HARD",
             "SOFT", "DARK", "BRIGHT", "VINTAGE", "EPIC", "FAIL", "LOOP", "MINE", "FAVOURITE"]


def tag_mask(tags):
    unknown = [t for t in tags if t not in TAG_NAMES]
    if unknown:
        sys.exit(f"unknown Digitakt tag(s): {unknown}")
    return sum(1 << TAG_NAMES.index(t) for t in tags)


HEADER = dict(magic=0xAC11D303, version=2, family=4, device=8, os=b"0107",
              file_type=3, file_version=3)


def build_payload(name, tag_bits, sample_id, sample_hash, dev_size, index):
    raw = bytearray(TEMPLATE)
    struct.pack_into(">I", raw, OFF_TAGS, tag_bits)
    nm = name.encode("ascii", "replace")[:15]
    raw[OFF_NAME:OFF_NAME + 16] = nm + b"\0" * (16 - len(nm))
    struct.pack_into(">IIII", raw, OFF_ID, sample_id, sample_hash, dev_size + 16, sample_id - 1)
    comp = lz4.block.compress(bytes(raw), store_size=False)
    assert lz4.block.decompress(comp, uncompressed_size=160) == bytes(raw)
    content = struct.pack(">I", len(comp)) + comp + b"\0\0\0\0"
    h = HEADER
    head = struct.pack(">IBHH4sIIiIBB", h["magic"], h["version"], h["family"], h["device"], h["os"],
                       h["file_type"], h["file_version"], index, 160, 1, 12)
    assert len(head) == 31
    foot = struct.pack(">III", zlib.crc32(content, 0xFFFFFFFF), len(content), 0xAAA1DAAA)
    return head + content + foot


def transfer_wav(path):
    """Re-wrap a 48k/16/mono WAV the way Transfer exports it (JUNK + fmt + smpl + data)."""
    d = path.read_bytes()
    i, ch = 12, {}
    while i < len(d):
        cid, sz = d[i:i + 4], struct.unpack("<I", d[i + 4:i + 8])[0]
        ch[cid] = d[i + 8:i + 8 + sz]; i += 8 + sz + (sz & 1)
    fmt, data = ch[b"fmt "], ch[b"data"]
    frames = len(data) // 2
    smpl = struct.pack("<9I", 0, 0, 20833, 60, 0, 0, 0, 1, 0) + struct.pack("<6I", 0, 0x7F, 0, frames - 1, 0, 0)
    body = (b"WAVE" + b"JUNK" + struct.pack("<I", 52) + b"\0" * 52 +
            b"fmt " + struct.pack("<I", len(fmt)) + fmt +
            b"smpl" + struct.pack("<I", len(smpl)) + smpl +
            b"data" + struct.pack("<I", len(data)) + data)
    return b"RIFF" + struct.pack("<I", len(body)) + body, len(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("--out", default="out")
    ap.add_argument("--device-root", default="/")
    ap.add_argument("--kits", help="comma separated kit numbers, default all")
    a = ap.parse_args()

    out = Path(a.out).resolve() / a.pack
    pack = json.loads((out / "pack.json").read_text())
    kits = pack["kits"]
    if a.kits:
        want = {int(x) for x in a.kits.split(",")}
        kits = [k for k in kits if k["no"] in want]

    dt = Digitakt()
    root = a.device_root.rstrip("/")
    cache, missing, made = {}, [], 0
    index = 0
    for k in kits:
        kit_dir = f"{root}/{k['no']:02d} {k['name']}"
        try:
            listing = {i["name"]: i for i in dt.ls(kit_dir) if i["type"] == "F"}
        except Exception as e:
            listing = {}
            print(f"! {kit_dir}: {e}")
        for s in k["sounds"]:
            fname = Path(s["sample"]).stem
            dev_path = f"{kit_dir}/{fname}"
            it = listing.get(fname)
            if not it:
                missing.append(dev_path); index += 1; continue
            info = dt.info(dev_path)
            size, sid = info["info_u32"]
            if size != it["size"] or info["hash"] != it["hash"]:
                sys.exit(f"inconsistent device info for {dev_path}: {info} vs {it}")
            wav, data_len = transfer_wav(out / s["sample"])
            if data_len + 64 != size:
                sys.exit(f"{dev_path}: device size {size} != local {data_len}+64; re-upload the sample")
            mask = tag_mask(s["tags"])
            tags = [t for t in TAG_NAMES if mask >> TAG_NAMES.index(t) & 1]  # manifest lists tags in bit order
            payload = build_payload(s["name"], mask, sid, it["hash"], size, index)
            manifest = {
                "FormatVersion": "1.0", "ProductType": ["14"], "Payload": s["name"],
                "FileType": "Sound", "FirmwareVersion": "1.54",
                "MetaInfo": {"Tags": tags},
                "Samples": [{"FileName": f"Samples{dev_path}.wav", "FileSize": size, "Hash": str(it["hash"])}],
            }
            dst = out / "sounds" / f"{k['no']:02d} {k['name']}" / f"{s['track']:02d} {s['name']}.dtsnd"
            dst.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("manifest.json", json.dumps(manifest, indent=2))
                z.writestr(f"Samples{dev_path}.wav", wav)
                z.writestr(s["name"], payload)
            cache[dev_path] = {"size": size, "hash": it["hash"], "id": sid}
            made += 1; index += 1
    (out / "device_samples.json").write_text(json.dumps(cache, indent=2))
    print(f"{made} sounds written to {out / 'sounds'}")
    if missing:
        print(f"{len(missing)} samples not found on device, e.g. {missing[0]}")

if __name__ == "__main__":
    main()
