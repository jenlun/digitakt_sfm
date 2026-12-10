#!/usr/bin/env python3
"""Read-only Digitakt +Drive sample query over USB MIDI SysEx.

Protocol per Elektroid (dagargo/elektroid, src/connectors/elektron.c).
Only these READ-ONLY requests are ever sent:
  0x02 software version, 0x10 list sample dir, 0x22 file info, 0x28 file hash,
  0x53 list data dir (e.g. /soundbanks/B).

Usage (Transfer must be closed so it doesn't hold the port):
  .venv/bin/python tools/dt_query.py version
  .venv/bin/python tools/dt_query.py ls /some/dir
  .venv/bin/python tools/dt_query.py info /some/dir/file
  .venv/bin/python tools/dt_query.py scan /some/dir  [-o samples.json]   # recursive
"""
import argparse, json, struct, sys, time
import mido

HDR = bytes([0x00, 0x20, 0x3C, 0x10, 0x00])  # after F0
READ_ONLY = {0x02, 0x10, 0x22, 0x28, 0x53}


def enc7(src):
    out = bytearray()
    for j in range(0, len(src), 7):
        blk = src[j:j + 7]
        acc = 0
        for k in range(7):
            acc <<= 1
            if k < len(blk) and blk[k] & 0x80:
                acc |= 1
        out.append(acc)
        out += bytes(b & 0x7F for b in blk)
    return bytes(out)


def dec7(src):
    out = bytearray()
    for i in range(0, len(src), 8):
        hi = src[i]
        for k, b in enumerate(src[i + 1:i + 8]):
            out.append(b | (0x80 if hi & (0x40 >> k) else 0))
    return bytes(out)


class Digitakt:
    def __init__(self, name_hint="Digitakt", timeout=3.0):
        mido.set_backend("mido.backends.rtmidi")
        iname = next((n for n in mido.get_input_names() if name_hint in n), None)
        oname = next((n for n in mido.get_output_names() if name_hint in n), None)
        if not iname or not oname:
            sys.exit(f"no MIDI port matching {name_hint!r}")
        self.inp = mido.open_input(iname)
        self.out = mido.open_output(oname)
        self.seq = 0
        self.timeout = timeout

    def request(self, cmd, payload=b""):
        assert cmd in READ_ONLY, "refusing non read-only request"
        msg = struct.pack(">H", self.seq) + b"\0\0" + bytes([cmd]) + payload
        seq = self.seq
        self.seq = (self.seq + 1) & 0xFFFF
        for _ in self.inp.iter_pending():
            pass
        self.out.send(mido.Message("sysex", data=HDR + enc7(msg)))
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            m = self.inp.poll()
            if m is None:
                time.sleep(0.002)
                continue
            if m.type != "sysex" or bytes(m.data[:5]) != HDR:
                continue
            r = dec7(bytes(m.data[5:]))
            # reply: [device seq u16][echo of our seq u16][type|0x80]...
            if len(r) < 5 or struct.unpack(">H", r[2:4])[0] != seq:
                continue
            if r[4] != (cmd | 0x80):
                raise IOError(f"unexpected response type {r[4]:#x}")
            return r
        raise TimeoutError(f"no response to {cmd:#x}")

    @staticmethod
    def _path(p):
        return p.encode("cp1252") + b"\0"

    def version(self):
        r = self.request(0x02)
        return r.hex()

    def ls(self, path):
        r = self.request(0x10, self._path(path))
        pos, items = 5, []
        while pos < len(r):
            h, size = struct.unpack(">II", r[pos:pos + 8]); pos += 8
            wp, typ = r[pos], chr(r[pos + 1]); pos += 2
            end = r.index(b"\0", pos)
            name = r[pos:end].decode("cp1252"); pos = end + 1
            items.append({"name": name, "type": typ, "size": size, "hash": h, "wp": wp})
        return items

    def dls(self, path):
        """List a data dir such as /soundbanks/B: slot number -> sound name."""
        r = self.request(0x53, self._path(path) + struct.pack(">IIB", 0, 0, 1))
        pos, items = 18, []
        while pos < len(r):
            end = r.index(b"\0", pos)
            name = r[pos:end].decode("cp1252"); pos = end + 1
            has_children, typ = r[pos], r[pos + 1]; pos += 2
            if typ == 1:
                pos += 4
                items.append({"name": name, "type": "D"})
            else:
                sid, size = struct.unpack(">iI", r[pos:pos + 8]); pos += 8
                ops = struct.unpack(">H", r[pos:pos + 2])[0]; pos += 2
                valid, meta = r[pos], r[pos + 1]; pos += 2
                items.append({"name": name, "type": "D" if has_children else "F", "slot": sid,
                              "size": size, "ops": ops, "valid": valid, "meta": meta})
        return items

    def info(self, path):
        a = self.request(0x22, self._path(path))
        b = self.request(0x28, self._path(path))
        res = {"info_raw": a[5:].hex(), "hash_raw": b[5:].hex(), "status": a[5]}
        if a[5] == 1 and len(a) >= 14:
            res["info_u32"] = struct.unpack(">II", a[6:14])
        if b[5] == 1 and len(b) >= 14:
            res["hash_size"], res["hash"] = struct.unpack(">II", b[6:14])
        return res

    def scan(self, path, with_info=True):
        out = {}
        for it in self.ls(path):
            full = path.rstrip("/") + "/" + it["name"]
            if it["type"] == "D":
                out.update(self.scan(full, with_info))
            else:
                e = {"size": it["size"], "hash": it["hash"]}
                if with_info:
                    e.update(self.info(full))
                out[full] = e
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["version", "ls", "dls", "info", "scan"])
    ap.add_argument("path", nargs="?", default="/")
    ap.add_argument("-o", "--out")
    a = ap.parse_args()
    dt = Digitakt()
    if a.cmd == "version":
        res = dt.version()
    elif a.cmd == "ls":
        res = dt.ls(a.path)
    elif a.cmd == "dls":
        res = dt.dls(a.path)
    elif a.cmd == "info":
        res = dt.info(a.path)
    else:
        res = dt.scan(a.path)
    text = json.dumps(res, indent=2, default=lambda x: list(x) if isinstance(x, tuple) else str(x))
    if a.out:
        open(a.out, "w").write(text)
        print(f"wrote {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
