# tools/make_overlay_font.py <Inter-Regular.otf> <Inter-SemiBold.otf>: writes native-plugin/overlay_font.h, the font
# of the FPS overlay and the achievement pop-ups (native-plugin/overlay_panels.h; from the 007 port, 24 Dec). Inter is
# (c) The Inter Project Authors, SIL Open Font License 1.1 (https://github.com/rsms/inter); this keeps the letters the
# game's languages (English, French, German, Italian, Spanish and Russian) need, with the digits all as wide (its tnum
# forms), so numbers don't move while they change. Needs fonttools.
import io
import pathlib
import sys

from fontTools import subset
from fontTools.ttLib import TTFont

KEEP = (list(range(0x20, 0x7F)) + list(range(0xA0, 0x180)) + list(range(0x400, 0x460)) +
        [0x2116, 0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x201E, 0x2026, 0x20AC, 0x2122])


def cut(path):
    font = TTFont(path)
    gsub = font["GSUB"].table
    swap = {}
    for record in gsub.FeatureList.FeatureRecord:
        if record.FeatureTag == "tnum":
            for i in record.Feature.LookupListIndex:
                for table in gsub.LookupList.Lookup[i].SubTable:
                    swap.update(getattr(getattr(table, "ExtSubTable", table), "mapping", {}))
    for table in font["cmap"].tables:
        for digit in range(0x30, 0x3A):
            if digit in table.cmap:
                table.cmap[digit] = swap.get(table.cmap[digit], table.cmap[digit])
    options = subset.Options(layout_features=[], hinting=False, desubroutinize=True, name_IDs=[0, 13, 14],
                             notdef_outline=True, drop_tables=["GSUB", "GPOS", "GDEF", "DSIG", "STAT", "meta"])
    s = subset.Subsetter(options)
    s.populate(unicodes=KEEP)
    s.subset(font)
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


text = ["// Made by tools/make_overlay_font.py: don't edit. Inter (c) The Inter Project Authors,",
        "// https://github.com/rsms/inter, SIL Open Font License 1.1 (https://openfontlicense.org), cut down to the",
        "// letters the overlays need.", "#pragma once", "", "namespace tbc::overlay {"]
for name, path in (("kRegular", sys.argv[1]), ("kSemiBold", sys.argv[2])):
    data = cut(path)
    print(name, len(data), "bytes")
    text.append(f"inline constexpr unsigned char {name}[{len(data)}] = {{")
    text += ["    " + "".join(f"{b}," for b in data[i:i + 32]) for i in range(0, len(data), 32)]
    text.append("};")
text += ["}  // namespace tbc::overlay", ""]
(pathlib.Path(__file__).parent.parent / "native-plugin" / "overlay_font.h").write_text("\n".join(text))
