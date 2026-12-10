#!/usr/bin/env python3
"""Build a printable map of the generated kits as they sit in the Digitakt's
+Drive sound banks (real slot numbers, read from the device; read-only).

  .venv/bin/python tools/kit_map.py \
      --bank "808 From Mars=B" --bank "909 From Mars=C" \
      --bank "Vinyl Drum Machines From Mars=D,E"

Writes out/digitakt-kit-map.html. Transfer must be closed while it runs.
"""
import argparse, html, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from dt_query import Digitakt  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--bank", action="append", required=True, metavar="PACK=B[,C]",
                help="pack folder name and the sound bank(s) it was imported into")
ap.add_argument("--out", default="out")
a = ap.parse_args()

dt = Digitakt()
assign = {}
for spec in a.bank:
    pack, banks = spec.rsplit("=", 1)
    assign[pack] = [b.strip().upper() for b in banks.split(",")]
slots = {b: {i["name"]: i["slot"] for i in dt.dls(f"/soundbanks/{b}") if i["type"] == "F"}
         for bs in assign.values() for b in bs}

data, missing = [], []
for pack, banks in assign.items():
    pj = json.loads((Path(a.out) / pack / "pack.json").read_text())
    kits = []
    for k in pj["kits"]:
        snds = []
        for s in k["sounds"]:
            loc = [(b, slots[b][s["name"]]) for b in banks if s["name"] in slots[b]]
            b, slot = loc[0] if loc else ("?", 0)
            if not loc:
                missing.append(f'{pack}: {s["name"]}')
            snds.append({"t": s["track"], "n": s["name"], "tag": s["tags"][0],
                         "src": Path(s["source"]).stem, "b": b, "s": slot})
        kits.append({"no": k["no"], "name": k["name"], "sounds": snds})
    data.append({"pack": pack, "kits": kits})

bank_of = {p: " · ".join(b) for p, b in assign.items()}
short = {p: p.split()[0] for p in assign}
OUT = str(Path(a.out) / "digitakt-kit-map.html")
e = html.escape
total = sum(len(k["sounds"]) for pk in data for k in pk["kits"])
TAGCLS = {"KICK": "k", "SNARE": "s", "CLAP": "c", "RIMSHOT": "r", "TOM": "t", "HI-HAT": "h",
          "CYMBAL": "y", "COWBELL": "p", "PERCUSSION": "p", "SOUND FX": "f"}

def kit_card(k):
    rows = sorted(k["sounds"], key=lambda x: (x["b"] == "?", x["b"], x["s"]))
    placed = [x for x in rows if x["b"] != "?"]
    rng = f'{placed[0]["b"]}{placed[0]["s"]:03d}–{placed[-1]["b"]}{placed[-1]["s"]:03d}' if placed else ""
    out = [f'<article class="kit"><header><span class="kno">K{k["no"]:02d}</span>'
           f'<h3>{e(k["name"])}</h3><span class="rng">{rng}</span></header><ol>']
    for x in rows:
        slot = f'{x["b"]}{x["s"]:03d}' if x["b"] != "?" else "——"
        miss = ' class="miss"' if x["b"] == "?" else ""
        name = x["n"][4:]  # drop the "Kxx " prefix; the card header carries it
        out.append(f'<li{miss} title="{e(x["src"])}"><span class="slot">{slot}</span>'
                   f'<i class="dot {TAGCLS.get(x["tag"], "p")}"></i><span class="nm">{e(name)}</span></li>')
    out.append("</ol>")
    if any(x["b"] == "?" for x in rows):
        gone = ", ".join(x["n"] for x in rows if x["b"] == "?")
        out.append(f'<p class="note">—— not found in the bank: {e(gone)}. Import it again.</p>')
    out.append("</article>")
    return "".join(out)

sections = []
for pk in data:
    p = pk["pack"]; n = sum(len(k["sounds"]) for k in pk["kits"])
    sec = [f'<section class="pack"><div class="phead"><div class="bank">{bank_of[p]}</div>'
           f'<div><h2>{e(p)}</h2><p>{len(pk["kits"])} kits · {n} sounds · bank {bank_of[p]}'
           + '</p></div></div><div class="grid">']
    sec += [kit_card(k) for k in pk["kits"]]
    sec.append("</div></section>")
    sections.append("".join(sec))

CODES = [("BD","kick"),("SD","snare"),("CP","clap"),("RS","rimshot"),("LT · MT · HT","low · mid · hi tom"),("TM","tom"),
         ("CH","closed hat"),("OH","open hat"),("HH","hat"),("CY","cymbal"),("RD","ride"),("CR","crash"),("CB","cowbell"),
         ("LC · MC · HC","low · mid · hi conga"),("CG","conga"),("BG","bongo"),("CL","claves"),("MA","maracas"),
         ("SH","shaker"),("CA","cabasa"),("TB","tambourine"),("TR","triangle"),("GU","guiro"),("BL","block"),
         ("BE","bell"),("CK","click"),("SM","smack"),("LZ · BP · ST · RP · EC · DK · FX","laser · blip · stun · rip · echo · duck · fx")]
WORDS = [("D","decay"),("T","tone"),("Tp","tape"),("St","saturated (808) / standard (Vinyl)"),("Std","standard"),
         ("Cmb","combo"),("M60","MPC60"),("Nz","noise"),("Clk","click"),("Cln","clean"),("Col","color"),("Var","various"),
         ("Med","medium"),("Sht","short"),("Vb","verb"),("Dly","delay"),("Flg","flange"),("Ph","phase"),("Lt","lite"),
         ("Shp","sharp"),("Hvy","heavy"),("Crk","crackle"),("Drmu","Drumulator"),("Lind","Lindrum"),("MD","Machinedrum"),
         ("MnM","Monomachine"),("Mpop","Minipops"),("Perk","Perkons"),("Mod","Modular")]
TAGS = [("k","Kick"),("s","Snare"),("c","Clap"),("r","Rimshot"),("t","Tom"),("h","Hi-hat"),("y","Cymbal"),("p","Perc · cowbell"),("f","Sound FX")]
legend = ('<section class="legend"><div><h4>Instrument</h4><dl>' + "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a,b in CODES)
          + '</dl></div><div><h4>Words</h4><dl>' + "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a,b in WORDS)
          + '</dl></div><div><h4>Tag colour</h4><ul class="tags">' + "".join(f'<li><i class="dot {c}"></i>{t}</li>' for c,t in TAGS)
          + '</ul><p class="how">Rows are listed in slot order, the order you scroll in the sound browser. The kit number and a trailing take number (e.g. <b>Std 2</b> = take 02) come from the source file names. Hover a row on screen to see its full file name.</p></div></section>')

page = f'''<title>Digitakt Kit Map</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo+Narrow:wght@500;700&family=JetBrains+Mono:wght@400;600&display=swap">
<style>
/* Layout: hardware reference card — one pack per printed page, kits as slot-range cards in a dense grid */
:root {{
  --paper: #f4f5f2; --card: #ffffff; --ink: #17191a; --muted: #6a6f6c; --rule: #d6d9d4; --accent: #e8590c;
  --k: #d63b2f; --s: #e8890c; --c: #c9a800; --r: #8a6d3b; --t: #3d9a4a; --h: #1c8fb0; --y: #3d5fc4; --p: #8b4fb3; --f: #7a7f7c;
  --display: "Archivo Narrow", "Arial Narrow", system-ui, sans-serif;
  --mono: "JetBrains Mono", ui-monospace, Menlo, monospace;
}}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{
  --paper: #141617; --card: #1c1f20; --ink: #e7e9e6; --muted: #9aa09c; --rule: #2e3335; --accent: #ff7a33; color-scheme: dark; }} }}
:root[data-theme="dark"] {{ --paper: #141617; --card: #1c1f20; --ink: #e7e9e6; --muted: #9aa09c; --rule: #2e3335; --accent: #ff7a33; color-scheme: dark; }}
* {{ box-sizing: border-box; }}
body {{ background: var(--paper); color: var(--ink); font: 13px/1.35 var(--mono);
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); padding-block: 20px 40px; }}
.top {{ display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px 24px; border-bottom: 3px solid var(--ink); padding-bottom: 8px; }}
.top h1 {{ font: 700 2.1rem/1 var(--display); letter-spacing: .01em; margin: 0; text-transform: uppercase; }}
.top p {{ margin: 0; color: var(--muted); font-size: .8rem; }}
.banks {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 18px; }}
.banks span {{ border: 1px solid var(--rule); background: var(--card); padding: 3px 8px; font-size: .78rem; }}
.banks b {{ color: var(--accent); }}
.pack {{ margin-top: 22px; }}
.phead {{ display: flex; gap: 12px; align-items: center; margin-bottom: 10px; }}
.bank {{ font: 700 1.5rem/1 var(--display); background: var(--ink); color: var(--paper); min-width: 2.6rem; padding: 6px 8px; text-align: center; white-space: nowrap; }}
.phead h2 {{ font: 700 1.35rem/1.1 var(--display); text-transform: uppercase; margin: 0; text-wrap: balance; }}
.phead p {{ margin: 2px 0 0; color: var(--muted); font-size: .78rem; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(215px, 1fr)); gap: 10px; }}
.kit {{ background: var(--card); border: 1px solid var(--rule); min-width: 0; break-inside: avoid; }}
.kit header {{ display: grid; grid-template-columns: auto 1fr; grid-template-rows: auto auto; column-gap: 8px; padding: 6px 8px 5px; border-bottom: 1px solid var(--rule); }}
.kno {{ grid-row: 1 / 3; font: 700 1.25rem/1 var(--display); color: var(--accent); align-self: center; }}
.kit h3 {{ font: 700 .95rem/1.1 var(--display); margin: 0; text-transform: uppercase; letter-spacing: .02em; overflow-wrap: anywhere; }}
.rng {{ font-size: .7rem; color: var(--muted); font-variant-numeric: tabular-nums; }}
.kit ol {{ list-style: none; margin: 0; padding: 4px 8px 6px; }}
.kit li {{ display: flex; align-items: center; gap: 6px; font-size: .74rem; line-height: 1.5; white-space: nowrap; }}
.slot {{ color: var(--muted); font-variant-numeric: tabular-nums; }}
.nm {{ font-weight: 600; overflow: hidden; text-overflow: ellipsis; }}
.miss .nm {{ text-decoration: line-through; color: var(--muted); }}
.note {{ margin: 0; padding: 0 8px 7px; font-size: .66rem; color: var(--accent); white-space: normal; }}
.dot {{ width: 7px; height: 7px; flex: none; display: inline-block; border-radius: 1px; background: var(--p); }}
.dot.k {{ background: var(--k); }} .dot.s {{ background: var(--s); }} .dot.c {{ background: var(--c); }} .dot.r {{ background: var(--r); }}
.dot.t {{ background: var(--t); }} .dot.h {{ background: var(--h); }} .dot.y {{ background: var(--y); }} .dot.p {{ background: var(--p); }} .dot.f {{ background: var(--f); }}
.legend {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px 24px; margin-top: 28px; border-top: 3px solid var(--ink); padding-top: 10px; break-inside: avoid; }}
.legend > div {{ min-width: 0; }}
.legend h4 {{ font: 700 .9rem/1 var(--display); text-transform: uppercase; letter-spacing: .06em; margin: 0 0 6px; }}
.legend dl {{ display: grid; grid-template-columns: auto 1fr; gap: 1px 10px; margin: 0; font-size: .72rem; }}
.legend dt {{ font-weight: 600; }} .legend dd {{ margin: 0; color: var(--muted); }}
.tags {{ list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: 1fr 1fr; gap: 3px 10px; font-size: .74rem; }}
.tags li {{ display: flex; align-items: center; gap: 6px; }}
.how {{ font-size: .72rem; color: var(--muted); margin: 10px 0 0; line-height: 1.45; }}
@media print {{
  @page {{ size: A4 portrait; margin: 9mm; }}
  :root {{ --paper: #fff; --card: #fff; --ink: #000; --muted: #555; --rule: #bbb; --accent: #c84a00; color-scheme: light; }}
  body {{ padding: 0; font-size: 11px; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  .pack {{ break-before: page; margin-top: 0; }}
  .grid {{ grid-template-columns: repeat(4, 1fr); gap: 6px; }}
  .kit li {{ font-size: 7.4pt; line-height: 1.38; }}
  .kit h3 {{ font-size: 8.5pt; }} .kno {{ font-size: 12pt; }}
  .legend {{ break-before: page; }}
}}
</style>
<div class="top"><h1>Digitakt Kit Map</h1><p>Samples From Mars · +Drive sound banks · {total} sounds</p></div>
<div class="banks">{"".join(f"<span><b>{e(bank_of[p])}</b> {e(p)}</span>" for p in assign)}</div>
{"".join(sections)}
{legend}
'''
open(OUT, "w").write(page)
print("wrote", OUT)
if missing:
    print(f"{len(missing)} sound(s) not found in their bank:", *missing, sep="\n  ")
