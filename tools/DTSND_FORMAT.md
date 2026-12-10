# Digitakt (OG) `.dtsnd` format — findings

These findings come from sounds exported via Transfer on firmware 1.54, kept locally in `reference/` (not committed, since they contain Samples From Mars audio):
- `B001 K01 BD ADC04`, `B002 K01 BD BDC02`: saved from +Drive slots. B001 is the parameter template in `make_sounds.py`.
- `K01 BD ADC04`: the same sound exported again.
- `K01 BD ADC04(2)`: the same sound with filter cutoff changed.
- `K02 CH BTP`: a hi-hat.
- `K01 SD CTA05`: every tag enabled, which gave the tag bit order.

## Container
A `.dtsnd` file is a zip (deflate) archive with three entries:
- `manifest.json`
- `Samples/<path on +Drive>.wav`: the sample, in WAV format
- `<Sound Name>`: a 184-byte binary sound payload (the `Payload` field in the manifest)

### manifest.json
```json
{"FormatVersion":"1.0","ProductType":["14"],"Payload":"<name>","FileType":"Sound",
 "FirmwareVersion":"1.54","MetaInfo":{"Tags":["KICK"]},
 "Samples":[{"FileName":"Samples/<+Drive path>.wav","FileSize":<data_bytes+64>,"Hash":"<decimal u32>"}]}
```
- `FileSize` is the PCM data length plus 64, i.e. the size of the internal +Drive file (a 64-byte Elektron sample header followed by big-endian PCM).
- `Hash` is **computed by the device** and is not a CRC or digest of the WAV or PCM. Standard CRC-32 variants, adler32, FNV, djb2 and md5/sha prefixes were all tested without a match. It can be read from the device with SysEx request `0x28` + path, which returns the size and hash (Elektroid PR #261).

### Embedded WAV
- The PCM is byte-identical to the 48 kHz/16-bit/mono output of `build_pack.py`.
- Transfer adds a `JUNK` chunk (52 bytes) before `fmt `, and a `smpl` chunk (60 bytes) with period 20833 ns, unity note 60, one loop with type 0x7f (no loop), start 0, and end = frames-1.

## Sound payload (big-endian; ~180–190 bytes)
Elektron data container (`struct elektron_data_header` / `elektron_data_footer` in Elektroid):
- **Header, 31 bytes:** magic `ac11d303`, version 2, family 4, device 8, os `"0107"`, file_type 3, file_version 3, file_index (slot: B001=`0x100`, B002=`0x101`), uncompressed size 160, is_compressed 1, footer_size 12.
- **Content:** `u32 compressed_len` + **raw LZ4 block** + `00000000`. It decompresses to 160 bytes of parameters. Elektron's encoder differs from reference lz4, but any valid LZ4 block decodes correctly.
- **Footer, 12 bytes:** `zlib.crc32(content, 0xffffffff)`, `len(content)`, magic `aaa1daaa`.

### Decompressed parameters (160 bytes)
| offset | meaning |
|---|---|
| 0–3 | magic `beefbace` |
| 4–7 | version 3 |
| 8–11 | tag bitmask: bit n = n-th tag in `TAG_NAMES` (tools/make_sounds.py), KICK=bit0 … FAVOURITE=bit31 |
| 12–27 | name, 15 chars + NUL padding |
| 68 | sample slot in the project pool (9/10/25 in the exports; context only) |
| 80 | filter cutoff (`7f` default, `41` after the user changed it) |
| 127–131 | export-context metadata (differs between +Drive slot exports and pool exports) |
| 132–135 | device sample ID (= request `0x22` reply bytes 10–13) |
| 136–139 | sample hash (= manifest Hash = `0x28` reply / dir listing) |
| 140–143 | device sample size + 16 |
| 144–147 | sample ID − 1 |
| 156–159 | `bacef00c` |

## Device queries (`tools/dt_query.py`, read-only)
- Reply framing: `[device seq u16][echo of request seq u16][type|0x80][status]...`
- `0x10 <dir>`: entries `hash u32, size u32, wp u8, type 'F'/'D', name\0` (starting at byte 5)
- `0x22 <path>`: `status, size u32, id u32`. Elektroid master's comment has size and ID swapped; PR #261 is correct.
- `0x28 <path>`: `status, size u32, hash u32`
- `0x53 <path> u32 start u32 end u8 all`: data dir listing, e.g. `/soundbanks/B`. Entries start at byte 18: `name\0, has_children u8, type u8` followed by `u32 children` (type 1, dir) or `slot i32, size u32, ops u16, valid u8, metadata u8` (type 2). Sound names map to slot numbers.
- The hash is computed by the device; size = PCM bytes + 64.
- Elektron Transfer must be closed, otherwise the Digitakt doesn't answer other clients.

## Observed device behaviour
- **Importing:** a `.dtsnd` imported via Transfer copies its sample to `/sounds/<sound name>/<file>` with the same size and hash. The uploaded kit folders can be deleted afterwards.
- **Slot order:** each 16-sound kit landed in a contiguous 16-slot block, but in a shuffled order. The `file_index` written in the header doesn't decide the slot; the user picks the target on import. Banks hold at least 208 sounds, and Elektroid uses 256 slots per bank.
- **Hash:** the hash stays the same when the device copies a sample, so it's content-derived, but the algorithm is still unknown.
- **Tested on:** Digitakt OG, firmware 1.54. Transfer must be closed for USB queries (it holds the session).
