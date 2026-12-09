#!/usr/bin/env python3
"""Builds the Vox Studio 3D element library from Microsoft Fluent Emoji (MIT).

    python3 tools/build-elements.py <fluentui-emoji checkout> <cldr pt annotations.json> <cldr pt annotationsDerived.json>

Writes elements/atlas-NN.webp (8x8 cells of 256 px) and elements/index.json. A Claude artifact holds at most 512
files and its page cannot fetch images from other sites, so the ~1,600 elements travel as a few atlases that the page
loads on demand. Portuguese names and keywords come from Unicode CLDR, so "dinheiro", "balança" or "troféu" find them.
"""

import json
import sys
from pathlib import Path

from PIL import Image

CELL, COLS = 256, 8
PER_ATLAS = COLS * COLS
# Groups most used in short videos first, so the first atlases (loaded first) hold the likeliest picks.
GROUP_ORDER = ["Objects", "Symbols", "Activities", "Smileys & Emotion", "Travel & Places", "Food & Drink",
               "Animals & Nature", "People & Body", "Flags"]
GROUP_PT = {"Objects": "Objetos", "Symbols": "Símbolos", "Activities": "Atividades", "Smileys & Emotion": "Carinhas",
            "Travel & Places": "Lugares", "Food & Drink": "Comida", "Animals & Nature": "Natureza",
            "People & Body": "Pessoas", "Flags": "Bandeiras"}


def load_cldr(*paths):
    names = {}
    for path in paths:
        data = json.loads(Path(path).read_text())
        block = data.get("annotations") or data.get("annotationsDerived")
        for glyph, entry in block["annotations"].items():
            names[glyph.replace("️", "")] = (entry.get("tts", [""])[0], entry.get("default", []))
    return names


def main(fluent, cldr, cldr_derived):
    root = Path(fluent) / "assets"
    out = Path(__file__).resolve().parent.parent / "elements"
    out.mkdir(exist_ok=True)
    for old in out.glob("atlas-*.webp"):
        old.unlink()
    pt = load_cldr(cldr, cldr_derived)

    entries = []
    for folder in sorted(root.iterdir()):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text())
        pngs = sorted((folder / "3D").glob("*_3d.png")) or sorted((folder / "Default" / "3D").glob("*_3d_default.png"))
        if not pngs:
            continue
        glyph = meta.get("glyph", "")
        name_pt, keys_pt = pt.get(glyph.replace("️", ""), ("", []))
        entries.append({
            "png": pngs[0],
            "group": meta.get("group", ""),
            "en": meta.get("cldr") or folder.name,
            "pt": name_pt or meta.get("cldr") or folder.name,
            "keys": sorted(set(k.lower() for k in keys_pt + meta.get("keywords", []))),
        })
    entries.sort(key=lambda e: (GROUP_ORDER.index(e["group"]) if e["group"] in GROUP_ORDER else 99, e["en"]))

    index = []
    for start in range(0, len(entries), PER_ATLAS):
        batch = entries[start:start + PER_ATLAS]
        atlas_no = start // PER_ATLAS
        rows = (len(batch) + COLS - 1) // COLS
        sheet = Image.new("RGBA", (COLS * CELL, rows * CELL), (0, 0, 0, 0))
        for cell, entry in enumerate(batch):
            img = Image.open(entry["png"]).convert("RGBA")
            if img.size != (CELL, CELL):
                img = img.resize((CELL, CELL), Image.LANCZOS)
            sheet.paste(img, ((cell % COLS) * CELL, (cell // COLS) * CELL))
            index.append({"n": entry["pt"], "e": entry["en"], "g": GROUP_PT.get(entry["group"], entry["group"]),
                          "k": " ".join(entry["keys"]), "a": atlas_no, "c": cell})
        sheet.save(out / f"atlas-{atlas_no:02d}.webp", "WEBP", quality=82, method=6)

    (out / "index.json").write_text(json.dumps({"cell": CELL, "cols": COLS, "items": index}, ensure_ascii=False,
                                               separators=(",", ":")))
    print(f"{len(index)} elements in {(len(index) + PER_ATLAS - 1) // PER_ATLAS} atlases -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
