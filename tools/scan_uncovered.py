#!/usr/bin/env python3
"""Find code in default.xex that codegen's analyzer didn't reach, as default_functions_scan.toml was made for the
retail disc, so it can be added as function starts.

Codegen only recompiles the functions its analyzer finds (.pdata, calls, our function lists). Code reached only
through a function pointer and not in .pdata (small virtual-call stubs, mostly) is left out, and the game stops with
"Call to invalid or unregistered function" when it's called. This reads the generated code (generated/default/
*_recomp.*.cpp: every function with its instructions, one comment each, and labels naming the addresses of branch
targets, so each function's range is known), finds the stretches of .text no function covers, and lists the starts in them: the first
word that isn't zero padding, and each word after a blr, bctr or b. Jump tables (words pointing into .text) are
skipped. Every start follows a return or jump instruction or zero padding, as in default_functions_scan.toml.

    python tools/scan_uncovered.py <default.img> generated/default [--exclude default_functions_scan.toml ...]
        [--out editions/ru/sp_functions.toml]

<default.img> is the decrypted, unpacked default.xex the code was generated from (a PE image loaded at 0x82000000;
editions/README.md). Starts already in the --exclude lists aren't listed again. Run on the retail disc's own codegen
(5 Dec 2026) it lists 266: 248 in the static initialisers at the very end of .text (from 833F5000; the C runtime's
table calls those, and the game runs without them), and 18 others: 8 pairs of a lone b stub and the code right after
it, just after a function, plus 2. The game runs without those too, and listing such a pair breaks the build (the
stub becomes a function whose branch target is another: "use of undeclared label"). So for another edition, leave
out what matches those (the Russian disc: the same 8 pairs and 2), and add the rest.
"""
import argparse
import pathlib
import re
import struct

BASE = 0x82000000
RETURNS = {0x4E800020, 0x4E800420}  # blr, bctr


def sections(data):
    o = struct.unpack_from("<I", data, 0x3C)[0]
    n = struct.unpack_from("<H", data, o + 6)[0]
    so = o + 24 + struct.unpack_from("<H", data, o + 20)[0]
    out = {}
    for i in range(n):
        name = data[so + i * 40: so + i * 40 + 8].rstrip(b"\0").decode()
        size, va = struct.unpack_from("<II", data, so + i * 40 + 8)
        out[name] = (BASE + va, size)
    return out


FUNC = re.compile(r"^DEFINE_REX_FUNC\(sub_([0-9A-F]{8})\)", re.M)
# An instruction's comment, or a branch target's label (loc_<address>:). Labels give the address back after what has
# no instruction comment (a switch's jump table inside the function).
STEP = re.compile(r"^(?:\t+// [a-z]|loc_([0-9A-F]{8}):)", re.M)


def covered(generated: pathlib.Path):
    """[(start, end)] of every generated function."""
    ranges = []
    for path in sorted(generated.glob("*_recomp.*.cpp")):
        text = path.read_text(encoding="utf-8", errors="replace")
        heads = list(FUNC.finditer(text))
        for i, m in enumerate(heads):
            body = text[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
            start = int(m.group(1), 16)
            at = end = start
            for step in STEP.finditer(body):
                if step.group(1):
                    at = int(step.group(1), 16)
                else:
                    at += 4
                    end = max(end, at)
            ranges.append((start, end))
    return sorted(ranges)


def listed(paths):
    out = set()
    for p in paths:
        out.update(int(x, 16) for x in re.findall(r"(?m)^\s*0x([0-9A-Fa-f]{8})\s*=", pathlib.Path(p).read_text()))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("image")
    p.add_argument("generated")
    p.add_argument("--exclude", nargs="*", default=[])
    p.add_argument("--out")
    args = p.parse_args()
    data = pathlib.Path(args.image).read_bytes()
    text_start, text_size = sections(data)[".text"]
    text_end = text_start + text_size
    words = struct.unpack_from(f">{text_size // 4}I", data, text_start - BASE)
    ranges = covered(pathlib.Path(args.generated))
    if not ranges:
        raise SystemExit(f"No generated functions in {args.generated}: run codegen first.")
    cover = bytearray(len(words))
    for s, e in ranges:
        for k in range(max(s, text_start) - text_start >> 2, min(e, text_end) - text_start >> 2):
            cover[k] = 1
    skip = listed(args.exclude)
    starts = []
    expect = True
    for k, w in enumerate(words):
        if cover[k]:
            expect = True  # the word after a function's end starts the next stretch
            continue
        if w == 0 or text_start <= w < text_end:  # padding, or a jump table entry
            expect = True
            continue
        if expect:
            a = text_start + 4 * k
            before = words[k - 1] if k else 0
            # Only after a return, a jump or padding: not code past a function the analyzer measured short.
            if a not in skip and (before == 0 or before in RETURNS or (before >> 26 == 18 and not before & 1)):
                starts.append(a)
            expect = False
        if w in RETURNS or (w >> 26 == 18 and not w & 1):
            expect = True
    print(f"{len(ranges)} generated functions; {len(starts)} uncovered starts")
    lines = [f'0x{a:08X} = {{ name = "sub_{a:08X}" }}' for a in starts]
    if args.out:
        pathlib.Path(args.out).write_text(
            "# Function starts only this edition needs: code its codegen's analyzer didn't reach, found by\n"
            "# tools/scan_uncovered.py in its generated code (editions/README.md).\n\n[functions]\n"
            + "".join(line + "\n" for line in lines), encoding="utf-8", newline="\n")
        print(f"Written to {args.out}")
    else:
        print("\n".join(lines))


if __name__ == "__main__":
    main()
