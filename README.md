# Samples From Mars → Digitakt sound banks

These tools turn the Samples From Mars drum-machine packs into ready-to-use **Sounds** for an original Elektron Digitakt (OS 1.54), with one +Drive sound bank per pack. A printable kit map shows where each sound lives.

| Pack | Kits | Sounds | Bank |
|---|---|---|---|
| 808 From Mars | 12 | 192 | B |
| 909 From Mars | 6 | 96 | C |
| Vinyl Drum Machines From Mars | 25 | 400 (399 imported) | D (kits 1–12), E (13–25) |

The kit map is `out/digitakt-kit-map.html` (published as the "Digitakt Kit Map" artifact). Open the local file in a browser to print it (A4).

## How it works
- **Source:** each pack ships in many formats (Kontakt, EXS, Battery, MPC, SFZ…), but they all point at the same WAVs. A Digitakt sound plays one sample, so the **WAV folder is the audio source**. The SFZ kit files, where they exist, give the track order. Nothing else in the other formats carries over:
  - The SFZ settings are converter defaults.
  - The MPC programs only add choke groups, which the original Digitakt doesn't have.
- **Kits become Sounds:** only the curated kits (16 samples each) become Sounds. All individual hits are converted too, so they can be uploaded and browsed as plain samples.
- **Sample hash:** a Sound points at its sample by a hash that only the Digitakt computes. Building a pack's Sounds therefore takes two steps:
  1. Upload the kit samples.
  2. Read their hash and ID back over USB, then generate the `.dtsnd` files.

## Requirements
- macOS with `sox` (`brew install sox`) and Python 3.
- A Python environment for the USB tools:
  ```
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
  ```
- Digitakt connected over USB. **Quit Elektron Transfer before running the USB tools**: the Digitakt doesn't answer other apps while Transfer is connected.

## Adding a pack
1. **Copy** the pack folder (the one containing `WAV/`) into this directory.
2. **Convert and name:**
   ```
   python3 tools/build_pack.py "<Pack>"
   ```
   This writes `out/<Pack>/`:
   - `samples/Kits/NN Kit/TT Sample.wav` and `samples/Hits/...`: 48 kHz / 16-bit / mono (stereo is mixed down), no normalisation, clip-guarded.
   - `pack.json`: kits, sound names (15 characters or fewer, e.g. `K03 BD 808 St 2`), tags and sources.
   - `KITS.md`: kit sheet with each sound name next to its full source file name.
3. **Upload samples:** drag the `out/<Pack>/samples/Kits/*` folders to the +Drive root with Transfer. If folder names clash with another pack, use a subfolder and pass `--device-root`.
4. **Quit Transfer**, then generate the Sounds:
   ```
   .venv/bin/python tools/make_sounds.py "<Pack>" [--device-root /] [--kits 1,2]
   ```
   This writes `out/<Pack>/sounds/NN Kit/TT Name.dtsnd` and `device_samples.json`.
5. **Import** the `.dtsnd` files into an empty bank with Transfer. The Digitakt copies each sample to `/sounds/<sound name>/`, so the kit folders from step 3 can be deleted afterwards.
6. **Refresh the kit map** (Transfer closed):
   ```
   .venv/bin/python tools/kit_map.py --bank "808 From Mars=B" --bank "909 From Mars=C" \
       --bank "Vinyl Drum Machines From Mars=D,E" --bank "<Pack>=F"
   ```

### Naming and tags
- **Name format:** `K<kit> <instrument code> <details> <take>`, e.g. `K16 OH DMX Std`. The instrument codes and abbreviations are listed in `INSTRUMENTS` and `ABBREV` in `tools/build_pack.py` and in the kit map legend.
- **Names never change once assigned:** `build_pack.py` reuses the names already in `pack.json`, because they become sound names on the device.
- **Unknown instruments:** file names that match no rule get code `XX` and tag PERCUSSION. Add a rule to `INSTRUMENTS` before generating.
- **Tags:** each Sound gets one tag (KICK, SNARE, CLAP, RIMSHOT, TOM, HI-HAT, CYMBAL, COWBELL, PERCUSSION, SOUND FX). All 32 Digitakt tags are in `TAG_NAMES` in `tools/make_sounds.py`.
- **Track order:** kits with SFZ files use the SFZ key order. Otherwise kits are ordered by instrument (kicks, snares, claps, rims, toms, hats, cymbals, percussion, FX). Transfer doesn't keep this order inside a bank; the kit map shows the real slots.

## Tools
| File | What it does |
|---|---|
| `tools/build_pack.py` | Converts a pack's WAVs, assigns kit sound names and tags, and writes `pack.json` and `KITS.md` |
| `tools/make_sounds.py` | Builds `.dtsnd` files from `pack.json` plus the sample hash and ID read from the Digitakt |
| `tools/dt_query.py` | Read-only USB SysEx client. Commands: `version`, `ls` (+Drive samples), `info` (size, hash, ID), `scan` (recursive), `dls` (data dirs such as `/soundbanks/B`) |
| `tools/kit_map.py` | Reads bank slots from the Digitakt and writes the printable kit map |
| `tools/DTSND_FORMAT.md` | Reverse-engineered `.dtsnd` format and SysEx details |

`dt_query.py` only sends read-only requests (`0x02`, `0x10`, `0x22`, `0x28`, `0x53`) and refuses anything else. Nothing in this project writes to the Digitakt; uploads and imports go through Transfer.

## Known limitations
- **Default parameters:** every generated Sound uses the parameters of one exported template sound (filter open, default envelope and so on). Only name, tags and sample are set per sound. Per-sound settings need each parameter's offset to be found first: export a sound with one parameter changed and diff it (see `DTSND_FORMAT.md`).
- **No choke groups:** the original Digitakt can't choke one track with another. For 808-style closed/open hats, put both on one track and use sample locks.
- **Mono mixdown:** stereo sources (most of the Vinyl pack) are mixed to mono for the original Digitakt.
- **Missing Vinyl sound:** `K01 BD 606 St 2` is not imported. Slot D013 holds the 808 test sound `K01 SD CTA05` instead. Re-import `out/Vinyl Drum Machines From Mars/sounds/01 606 Standard Kit/02 K01 BD 606 St 2.dtsnd`.

## Project layout
```
<Pack>/                       original Samples From Mars packs (read only)
out/<Pack>/                   generated: samples/, sounds/, pack.json, KITS.md, device_samples.json
out/digitakt-kit-map.html     printable kit map
tools/                        scripts and format notes
reference/*.dtsnd             (not in git) sounds exported from the Digitakt, used to work out the format
                              (B001/B002 = template, "(2)" = filter changed, CTA05 = all tags)
requirements.txt              Python packages for the USB tools
```
