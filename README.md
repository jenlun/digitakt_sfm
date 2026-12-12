# Digitakt sound bank builder

Turn folders of drum-kit WAVs into ready-to-use **Sounds** (`.dtsnd`) for the original Elektron Digitakt (OS 1.54). Each kit becomes a set of named, tagged Sounds that you import into a +Drive sound bank. A printable kit map then shows which slot each sound ended up in.

It was built for the Samples From Mars drum-machine packs (808, 909, Vinyl Drum Machines), but it works with any WAVs arranged in the layout described under [Using your own samples](#using-your-own-samples).

**No audio is included.** You need to supply your own samples. The `pack.json` and `KITS.md` files under `out/` are the author's kit lists, kept so that sound names stay the same between runs.

> Unofficial tool, not affiliated with Elektron or Samples From Mars. The `.dtsnd` format was reverse-engineered (see [`tools/DTSND_FORMAT.md`](tools/DTSND_FORMAT.md)). Back up your +Drive before importing.

## How it works
1. `build_pack.py` converts every kit sample to 48 kHz / 16-bit / mono. It also gives each sound a name of 15 characters or fewer and an instrument tag.
2. You upload the converted kit samples to the Digitakt with Elektron Transfer.
3. `make_sounds.py` reads each uploaded sample's hash and ID back over USB, then writes the `.dtsnd` files. A Sound refers to its sample by a hash that only the Digitakt computes, so the samples have to be uploaded first.
4. You import the `.dtsnd` files into a sound bank with Transfer.
5. Optionally, `kit_map.py` reads the bank slots from the device and writes a printable kit map.

Nothing in this project writes to the Digitakt. `dt_query.py` only sends read-only SysEx requests (`0x02`, `0x10`, `0x22`, `0x28`, `0x53`) and refuses anything else. All uploads and imports go through Transfer.

## Requirements
- macOS or Linux with Python 3 and [`sox`](https://sox.sourceforge.net/) (`brew install sox` or `apt install sox`)
- [Elektron Transfer](https://www.elektron.se/support-downloads/transfer)
- A Python environment for the USB tools:
  ```
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
  ```
- A Digitakt connected over USB. **Quit Transfer before running `make_sounds.py`, `dt_query.py` or `kit_map.py`.** While Transfer is connected, the Digitakt doesn't answer other apps.

## Using your own samples
Put each pack in its own folder under `packs/`, which git ignores:

```
packs/
  My Kits/                       pack name; the first word ("My") is removed from sound names
    WAV/
      Kits/                      any folder whose name ends in "Kits"
        01. Dusty Kit/           one folder per kit; "NN. " sets the order and is stripped
          BD Dusty 01.wav
          SD Dusty Snappy.wav
          CH Dusty.wav
          OH Dusty.wav
          ...
        02. Bright Kit/
          ...
      Individual Hits/           optional: converted too, for browsing as plain samples
        Kicks/...
    SFZ/                         optional: <kit name>.sfz files set the track order
```

- **Every WAV in a kit folder becomes one Sound.** Any sample rate, bit depth or channel count works: stereo is mixed down to mono, nothing is normalised, and the gain is reduced if needed to prevent clipping. A sound bank has 128 slots, so 8 or 16 sounds per kit fits well.
- **Start file names with an instrument prefix** so the name and tag come out right: `BD`, `SD`, `Clap`, `Rim`, `Tom Low/Mid/Hi`, `CH`, `OH`, `HH`, `Cym`, `Ride`, `Crash`, `Cowbell`, `Conga`, `Bongo`, `Clave`, `Shaker`, `Tamb`, `FX` and more. The full list is `INSTRUMENTS` in [`tools/build_pack.py`](tools/build_pack.py). A file that matches no prefix gets the code `XX` and the tag PERCUSSION. To handle it properly, add a rule to `INSTRUMENTS`.
- **Track order:** if an SFZ file matches the kit name, its key order is used. Otherwise sounds are ordered by instrument: kicks, snares, claps, rims, toms, hats, cymbals, percussion, then FX.

Samples From Mars packs already use this layout. Copy the pack folder (the one that contains `WAV/`) into `packs/` as it is.

## Building a pack
1. **Convert and name:**
   ```
   python3 tools/build_pack.py "packs/My Kits"
   ```
   This writes `out/My Kits/`:
   - `samples/Kits/NN Kit/TT Sample.wav`: the converted kit samples, numbered by track
   - `samples/Hits/...`: the converted individual hits, if the pack has any
   - `pack.json`: kits, sound names, tags and source files
   - `KITS.md`: a kit sheet listing each sound name next to its source file name

   Check `KITS.md`. If you don't like a name, edit it in `pack.json` before step 3. Names already in `pack.json` are kept on every rebuild, because once a sound is imported, its name is what the Digitakt shows.
2. **Upload the samples:** in Transfer, drag the `out/My Kits/samples/Kits/*` folders to the root of the +Drive. If a folder name clashes with one that's already there, upload into a subfolder and pass `--device-root /that/subfolder` in the next step.
3. **Quit Transfer**, then generate the Sounds:
   ```
   .venv/bin/python tools/make_sounds.py "My Kits" [--device-root /] [--kits 1,2]
   ```
   The argument is the pack name (the folder name under `out/`), not a path. This writes `out/My Kits/sounds/NN Kit/TT Name.dtsnd` and `device_samples.json`, which records the hash and ID read from the device.
4. **Import:** in Transfer, drag the `.dtsnd` files into an empty sound bank. The Digitakt copies each sample to `/sounds/<sound name>/`, so you can delete the kit folders from step 2 afterwards.
5. **Kit map (optional, Transfer closed):**
   ```
   .venv/bin/python tools/kit_map.py --bank "My Kits=F"
   ```
   Use `--bank "Pack=D,E"` for a pack that spans two banks, and repeat `--bank` for each pack. This writes `out/digitakt-kit-map.html`. Open it in a browser and print it (A4, one page per pack).

To check the USB connection: `.venv/bin/python tools/dt_query.py version`.

## Naming and tags
- **Name format:** `K<kit> <instrument code> <details> <take>`, for example `K03 BD 808 St 2`. The pack's first word is removed from the details, and long words are shortened using `ABBREV` in `tools/build_pack.py`. Model names such as `606` or `DMX` are kept.
- **Tags:** each Sound gets one tag: KICK, SNARE, CLAP, RIMSHOT, TOM, HI-HAT, CYMBAL, COWBELL, PERCUSSION or SOUND FX. You can add more tags per sound in `pack.json`. All 32 Digitakt tags are listed in `TAG_NAMES` in `tools/make_sounds.py`.
- **Slot order:** Transfer doesn't always keep the file order when it imports into a bank. The kit map shows the real slots.

## Tools
| File | What it does |
|---|---|
| `tools/build_pack.py` | Converts a pack's WAVs, assigns sound names and tags, and writes `pack.json` and `KITS.md` |
| `tools/make_sounds.py` | Builds `.dtsnd` files from `pack.json` and the sample hash and ID read from the Digitakt |
| `tools/dt_query.py` | Read-only USB SysEx client. Commands: `version`, `ls` (+Drive samples), `info` (size, hash, ID), `scan` (recursive), `dls` (data folders such as `/soundbanks/B`) |
| `tools/kit_map.py` | Reads bank slots from the Digitakt and writes the printable kit map |
| `tools/DTSND_FORMAT.md` | Notes on the reverse-engineered `.dtsnd` format and the SysEx protocol |

## Known limitations
- **Only tested on the original Digitakt, OS 1.54.** Digitakt II is not supported.
- **Default parameters:** every generated Sound uses the settings of one template Sound (filter open, default envelope and so on). Only the name, tags and sample are set per sound. To set other parameters per sound, each parameter's offset has to be found first: export a Sound with one parameter changed and compare the two files (see `DTSND_FORMAT.md`).
- **Partly understood format:** some fields in a Sound aren't decoded yet and are copied from the template unchanged.
- **No choke groups:** the original Digitakt can't choke one track with another. For 808-style closed and open hi-hats, put both on one track and use sample locks.
- **Mono only:** stereo sources are mixed to mono.

## The author's setup
The files under `out/` are the kit lists for the author's own Samples From Mars banks:

| Pack | Kits | Sounds | Bank |
|---|---|---|---|
| 808 From Mars | 12 | 192 | B |
| 909 From Mars | 6 | 96 | C |
| Vinyl Drum Machines From Mars | 25 | 400 | D (kits 1–12), E (kits 13–25) |

If you own these packs, copy them into `packs/` and run the steps above. You'll get the same sound names. To start from scratch, delete the matching `out/<Pack>/` folder first.

## Project layout
```
packs/<Pack>/                 your source samples (ignored by git, only read)
out/<Pack>/pack.json, KITS.md kit lists and sound names (committed)
out/<Pack>/samples/, sounds/  generated audio and .dtsnd files (ignored by git)
out/digitakt-kit-map.html     printable kit map
tools/                        scripts and format notes
reference/                    sounds exported from the Digitakt, used to work out the format (ignored by git)
```

## Credits
The SysEx protocol follows [Elektroid](https://github.com/dagargo/elektroid) by David García Goñi.

## License
[MIT](LICENSE)
