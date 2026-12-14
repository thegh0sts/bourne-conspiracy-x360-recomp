"""Writes src/discord_strings.h: the game's rich presence texts in each language, for Discord (src/discord_presence.cpp).

    py -3 tools/make_discord_strings.py RETAIL_DEFAULT_XEX [RUSSIAN_DEFAULT_XEX] src/discord_strings.h

From the 007 port's tool of the same name (13 Dec), reading the XEX itself (installer/xex_achievements.py decrypts
the title's XDBF). The presence modes and the contexts come from the title's XLAST (the XDBF's XSRC block, gzip'd
UTF-16 XML); their strings from the XDBF's string tables, one per language. The Russian disc's XEX adds Russian
(language 12); without it Russian shows English."""
import re
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "installer"))
import xex_achievements as xex  # noqa: E402

LANGS = [1, 3, 4, 5, 6, 12]  # English, German, French, Spanish, Italian, Russian (XLanguage)


def read(path):
    data, _ = xex.read_xdbf(path)
    if not data:
        raise SystemExit(f"{path}: no XDBF")
    return xex._xdbf_entries(data)


def main(paths, out_path):
    entries = [read(p) for p in paths]
    src = entries[0][(1, int.from_bytes(b"XSRC", "big"))]
    xml = zlib.decompressobj(31).decompress(src[src.find(b"\x1f\x8b"):]).decode("utf-16")
    modes = {int(v): int(s) for s, v in re.findall(r'<PresenceMode[^>]*stringId="(\d+)" contextValue="(\d+)"', xml)}
    contexts = {}
    for cid, body in re.findall(r'<Context [^>]*id="0x([0-9A-Fa-f]+)"[^>]*>(.*?)</Context>', xml, re.S):
        contexts[int(cid, 16)] = {int(v): int(s) for v, s in re.findall(r'value="(\d+)" stringId="(\d+)"', body)}
    tables = {}
    for lang in LANGS:
        for e in entries:  # the first XEX that has the language
            if (3, lang) in e:
                tables[lang] = xex._strings(e[(3, lang)])
                break
        else:
            tables[lang] = tables[1]

    def c_str(text):
        text = " ".join(text.split())  # one line
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'

    def array(name, what, ids):
        lines = [f"// {name}: {what}, by value; English, German, French, Spanish, Italian, Russian."]
        lines.append(f"inline constexpr Text {name}[] = {{")
        for value in range(max(ids) + 1):
            sid = ids.get(value)
            texts = [tables[lang].get(sid, tables[1].get(sid, "")) if sid is not None else "" for lang in LANGS]
            lines.append("    {" + ", ".join(c_str(t) for t in texts) + "},")
        lines.append("};")
        return "\n".join(lines)

    out = ["// Made by tools/make_discord_strings.py from the game's XLAST and string tables: don't edit by hand.",
           "#pragma once", "", "namespace tbc::discord {", "",
           "using Text = const char* const[6];  // English, German, French, Spanish, Italian, Russian", "",
           array("kPresenceModes", "the presence modes (X_CONTEXT_PRESENCE)", modes), "",
           array("kDifficulties", "context 0, GAME_DIFFICULTY ({c0})", contexts[0x0]), "",
           array("kLevels", "context 1, GAME_LEVEL ({c1})", contexts[0x1]), "",
           "}  // namespace tbc::discord", ""]
    Path(out_path).write_text("\n".join(out), encoding="utf-8", newline="\r\n")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit(__doc__)
    main(sys.argv[1:-1], sys.argv[-1])
