#!/usr/bin/env python3
"""Map the game addresses the port uses from the edition it was made for to another edition of the game.

Every hook and fix names game code and data by its address in default.xex. Another edition of the game (another
region's disc, a later build) has the same functions elsewhere: a little apart, or (the Russian disc, linked again a
month later) in other runs. This finds each address the sources use in the other edition and says how sure it is.
Made for Quantum of Solace's Italian disc (007qol), moved here with the faster alignment below.

Inputs are the decrypted, unpacked executables (PE images loaded at 0x82000000), not the .xex files: decrypt them
with any XEX tool first. Nothing from the game is written to the output, only addresses.

    edition_map.py --sp REF.img NEW.img --repo . --out-dir editions/ru

Writes into the edition's folder:
- sp.map: every address written in code (not only in comments), old -> new, one pair a line. The build reads
  these (cmake/edition.cmake) to compile the sources for that edition.
- addresses.tsv, for checking: one line per place an address is written in the files the game is built from (the
  .cpp files CMakeLists.txt lists, the headers beside them, the function lists the manifest includes; code and
  comments), tab separated: program, file, line, in (code / comment), address, new address, how, check. "check" is
  empty when the result is certain; otherwise it says what to look at by hand.
- manual.map (read, not written; optional): decisions made by hand, over the results here: "old new" or "old -" (no
  counterpart in this edition), one a line, # comments. Kept across reruns. In the maps "-" means: a function list
  entry naming it is left out, a 0x constant naming it becomes 0 (cmake/edition.cmake).

How addresses are matched:
- code in a function listed in .pdata: the function's match in the other build (the two lists of functions are
  lined up by their code with branch targets and address halves masked: Mapper.align), plus the same offset; the
  instruction there is compared too.
- code outside .pdata (thunks, jump-table targets, function starts found by our scans): the masked code around it is
  searched for in the other build; several hits are decided by the shift of the nearest matched function.
- data and strings: through the code that uses them: lis/addi (or load/store) pairs at the same place in matched
  functions give old -> new for every address the code names; an address no code names directly gets the shift of
  the nearest ones that do (exact when the shifts on both sides agree). Strings are compared too.
"""
import argparse
import bisect
import collections
import difflib
import pathlib
import re
import struct

BASE = 0x82000000
NONE = -1  # manual.map's "-": no counterpart in this edition
# Opcodes whose low 16 bits are an address half or offset (masked when comparing code between builds).
IMM_OPS = {14, 15, 24, 25, 32, 34, 36, 38, 40, 42, 44, 48, 50, 52, 54, 58, 62}
REF_OPS = {14, 24, 32, 34, 36, 38, 40, 42, 44, 48, 50, 52, 54, 58, 62}


class Image:
    def __init__(self, path):
        self.data = pathlib.Path(path).read_bytes()
        o = struct.unpack_from("<I", self.data, 0x3C)[0]
        n = struct.unpack_from("<H", self.data, o + 6)[0]
        so = o + 24 + struct.unpack_from("<H", self.data, o + 20)[0]
        self.sections = {}
        for i in range(n):
            name = self.data[so + i * 40: so + i * 40 + 8].rstrip(b"\0").decode()
            size, va = struct.unpack_from("<II", self.data, so + i * 40 + 8)
            self.sections[name] = (BASE + va, size)
        self.end = BASE + len(self.data)
        start, size = self.sections[".pdata"]
        self.funcs = []
        for i in range(size // 8):
            b, f = struct.unpack_from(">II", self.data, start - BASE + i * 8)
            if b:
                self.funcs.append((b, (f >> 8) & 0x3FFFFF))
        self.funcs.sort()
        self.starts = [b for b, _ in self.funcs]
        self.length = dict(self.funcs)
        self._index = None

    def word(self, a):
        return struct.unpack_from(">I", self.data, a - BASE)[0]

    def masked(self, a, n):
        out = []
        for k in range(n):
            if a + 4 * k + 4 > self.end:
                break
            w = self.word(a + 4 * k)
            op = w >> 26
            if op in (16, 18):
                w &= 0xFC000003
            elif op in IMM_OPS:
                w &= 0xFFFF0000
            out.append(w)
        return out

    def in_text(self, a):
        s, n = self.sections[".text"]
        return s <= a < s + n

    def function_of(self, a):
        i = bisect.bisect_right(self.starts, a) - 1
        if i >= 0 and a < self.starts[i] + self.length[self.starts[i]] * 4:
            return self.starts[i]
        return None

    def search(self, pattern):
        if self._index is None:
            s, n = self.sections[".text"]
            self._index = collections.defaultdict(list)
            words = self.masked(s, n // 4)
            for k in range(len(words) - 2):
                self._index[(words[k], words[k + 1], words[k + 2])].append(s + 4 * k)
        # Keyed on three words: one word (mflr r12 starts most functions) can have 50,000 hits.
        return [x for x in self._index.get(tuple(pattern[:3]), []) if self.masked(x, len(pattern)) == pattern]

    def refs(self, b, n):
        """{instruction index: address} for the addresses the code builds: lis rX, hi, then addi or a load/store
        through rX (and through registers set by addi from it). A linear pass: values are dropped when the register
        is written, and r0/r3-r12 at calls."""
        res, val = {}, {}
        for k in range(n):
            w = self.word(b + 4 * k)
            op, rd, ra, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
            simm = imm - 0x10000 if imm & 0x8000 else imm
            if op == 15 and ra == 0:
                val[rd] = (imm << 16) & 0xFFFFFFFF
                continue
            if op in REF_OPS and ra in val and ra != 0:
                ea = (val[ra] + (imm if op == 24 else simm)) & 0xFFFFFFFF
                res[k] = ea
                if op in (14, 24):
                    val[rd] = ea if op == 14 else (val[ra] | imm)
                    continue
            if op == 18 and w & 1:
                for r in (0, *range(3, 13)):
                    val.pop(r, None)
            elif op not in (36, 37, 38, 39, 44, 45, 52, 53, 54, 55, 62, 16, 18, 19):
                val.pop(rd, None)
                if op in (24, 25, 26, 27, 28, 29) or op == 31:
                    val.pop(ra, None)  # logical ops write rA
        return res

    def string(self, a, limit=64):
        o = a - BASE
        if not 0 <= o < len(self.data):
            return None
        e = self.data.find(b"\0", o, o + limit)
        s = self.data[o: e if e >= 0 else o + limit]
        return s if len(s) >= 3 and all(32 <= c < 127 for c in s) else None


class Mapper:
    def __init__(self, ref, new):
        self.ref, self.new = ref, new
        self._thunks = None
        sig = lambda img, b, n: hash(tuple(img.masked(b, n)))
        a = [sig(ref, b, n) for b, n in ref.funcs]
        b = [sig(new, x, n) for x, n in new.funcs]
        self.func = {}
        for i, j, same in self.align(a, b):
            self.func[ref.funcs[i][0]] = (new.funcs[j][0], same)
        self.deltas = sorted((f, t - f) for f, (t, same) in self.func.items() if same)
        # Data: old -> Counter(new) from matched, same-length functions.
        votes = collections.defaultdict(collections.Counter)
        for f, (t, _) in self.func.items():
            if new.length.get(t) == ref.length[f]:
                rn = new.refs(t, ref.length[f])
                for k, ea in ref.refs(f, ref.length[f]).items():
                    if k in rn:
                        votes[ea][rn[k]] += 1
        self.data = {}
        for ea, c in votes.items():
            (best, n), *rest = c.most_common()
            if not rest or n > 2 * sum(x for _, x in rest):
                self.data[ea] = best
        self.data_keys = sorted(self.data)

    @staticmethod
    def align(a, b):
        """Pairs (i, j, same) lining up two lists of function signatures. A relinked build (another LTCG link)
        moves whole runs of functions, which one difflib pass over 50,000 functions can't follow in reasonable
        time: functions whose code is unique in both lists are paired first (anchors), then the functions between
        two anchors that stay next to each other in both lists are lined up with difflib, as before."""
        ca, cb = collections.Counter(a), collections.Counter(b)
        jb = {h: j for j, h in enumerate(b) if cb[h] == 1}
        pairs = {i: (jb[h], True) for i, h in enumerate(a) if ca[h] == 1 and h in jb}
        anchors = sorted((i, j) for i, (j, _) in pairs.items())
        used = {j for _, (j, _) in pairs.items()}
        bounds = [(-1, -1)] + anchors + [(len(a), len(b))]
        for (i0, j0), (i1, j1) in zip(bounds, bounds[1:]):
            # Gaps whose ends are anchored next to each other in both lists (the same run): line them up.
            if i1 - i0 < 2 or j1 <= j0 or j1 - j0 < 2 or (i1 - i0) > 400 or (j1 - j0) > 400:
                continue
            ga, gb = a[i0 + 1:i1], b[j0 + 1:j1]
            for tag, x1, x2, y1, y2 in difflib.SequenceMatcher(None, ga, gb, autojunk=False).get_opcodes():
                if tag == "equal" or (tag == "replace" and x2 - x1 == y2 - y1):
                    for k in range(x2 - x1):
                        i, j = i0 + 1 + x1 + k, j0 + 1 + y1 + k
                        if i not in pairs and j not in used:
                            pairs[i] = (j, tag == "equal")
                            used.add(j)
        # Runs moved as a whole: an unpaired function right after (or before) a paired one, paired with the
        # function right after (before) its partner when that is unpaired too and its code is the same.
        for step in (1, -1):
            for i in sorted(pairs, reverse=step < 0):
                j = pairs[i][0]
                k = 1
                while 0 <= i + step * k < len(a) and 0 <= j + step * k < len(b):
                    x, y = i + step * k, j + step * k
                    if x in pairs or y in used or a[x] != b[y]:
                        break
                    pairs[x] = (y, True)
                    used.add(y)
                    k += 1
        return [(i, j, same) for i, (j, same) in pairs.items()]

    def code_delta_near(self, a):
        i = bisect.bisect_right(self.deltas, (a, 1 << 40)) - 1
        return self.deltas[i][1] if i >= 0 else None

    def branch(self, img, a):
        """The target of an unconditional b/bl at a, or None."""
        w = img.word(a)
        if w >> 26 != 18:
            return None
        d = w & 0x3FFFFFC
        return a + (d - 0x4000000 if d & 0x2000000 else d)

    def body(self, img, a, limit=16):
        """The masked code of a function from a up to its first blr, bctr or b (a few words at most)."""
        out = []
        for k in range(limit):
            w = img.word(a + 4 * k)
            out += img.masked(a + 4 * k, 1)
            if w in (0x4E800020, 0x4E800420) or (w >> 26 == 18 and not w & 1):
                break
        return out

    def pointers(self, img, value):
        """Addresses outside .text holding value (vtable slots and other tables of code pointers)."""
        pat, out = struct.pack(">I", value), []
        s, n = img.sections[".text"]
        i = img.data.find(pat)
        while i >= 0:
            x = BASE + i
            if i % 4 == 0 and not s <= x < s + n:
                out.append(x)
            i = img.data.find(pat, i + 1)
        return out

    def thunk(self, a, depth=0):
        """A this-adjust thunk (addi r3,r3,n; b target), as the class tables of them hold. These tables are
        reordered between builds, and the thunks with them, so the thunk is matched by what it is, not by place:
        the same adjustment, and a target with the same code. Several such thunks: the one the edition's tables
        point to where ours do, else the one whose target is ours mapped, else the nearest."""
        ref, new = self.ref, self.new
        w0, target = ref.word(a), self.branch(ref, a + 4)
        if w0 >> 26 != 14 or (w0 >> 16) & 31 != 3 or (w0 >> 21) & 31 != 3 or target is None or ref.word(a + 4) & 1:
            return None
        if self._thunks is None:
            s, n = new.sections[".text"]
            self._thunks = collections.defaultdict(list)
            for x in range(s, s + n - 4, 4):
                w = new.word(x)
                if w >> 26 == 14 and (w >> 16) & 31 == 3 and (w >> 21) & 31 == 3 and new.function_of(x) is None:
                    t = self.branch(new, x + 4)
                    if t is not None and not new.word(x + 4) & 1:
                        self._thunks[w].append((x, t))
        code = self.body(ref, target)
        hits = [x for x, t in self._thunks.get(w0, []) if self.body(new, t) == code]
        if len(hits) > 1:
            votes = collections.Counter()
            for p in self.pointers(ref, a):
                q = self.map(p, depth + 1)[0] if depth < 3 else None
                if q is not None and new.word(q) in hits:
                    votes[new.word(q)] += 1
            if votes:
                return votes.most_common(1)[0][0]
            mapped = self.map(target, depth + 1)[0] if depth < 3 else None
            same = [x for x in hits if self.branch(new, x + 4) == mapped]
            hits = same or hits
        if not hits:
            return None
        guess = a + (self.code_delta_near(a) or 0)
        return min(hits, key=lambda x: abs(x - guess))

    def map(self, a, depth=0):
        """(new address or None, how, check)"""
        ref, new = self.ref, self.new
        if ref.in_text(a) and ref.function_of(a) is None:
            t = self.thunk(a, depth)
            if t is not None:
                return t, "thunk (adjustment and target code)", ""
        if ref.in_text(a):
            f = ref.function_of(a)
            if f is not None and f in self.func:
                t, same = self.func[f]
                r = t + (a - f)
                if ref.masked(a, 1) == new.masked(r, 1) and new.length.get(t) == ref.length[f]:
                    return r, "function" if same else "function (changed)", "" if same else \
                        "the function's code changed: check what the hook relies on"
                if a == f:
                    return t, "function (changed)", "the function's code changed: check what the hook relies on"
            # The code around the address, from windows that start at it, end at it or straddle it.
            guess = a + (self.code_delta_near(a) or 0)
            near = []
            for before, n in ((0, 24), (12, 24), (23, 24), (0, 12), (6, 12), (11, 12), (0, 8), (4, 8), (7, 8)):
                hits = [x + 4 * before for x in new.search(ref.masked(a - 4 * before, n))]
                if len(hits) == 1:
                    shift = "" if hits[0] == guess else f", shift {hits[0] - a:+#x}, nearby {guess - a:+#x}"
                    return hits[0], f"code pattern ({n} words{shift})", ""
                if hits and not near:
                    near = hits
            if near:
                if guess in near:
                    return guess, f"code pattern ({len(near)} hits, nearby shift)", ""
                best = min(near, key=lambda x: abs(x - guess))
                return best, f"code pattern ({len(near)} hits)", "several matches: check by hand"
            return None, "not found", "code not found: find by hand"
        if a in self.data:
            r = self.data[a]
            s0, s1 = ref.string(a), new.string(r)
            if s0 and s0 != s1:
                return r, "data reference", f"string differs: {s0!r} -> {s1!r}"
            return r, "data reference", ""
        keys = self.data_keys
        j = bisect.bisect_left(keys, a)
        lo = keys[j - 1] if j > 0 else None
        hi = keys[j] if j < len(keys) else None
        dl = self.data[lo] - lo if lo is not None else None
        dh = self.data[hi] - hi if hi is not None else None
        if dl is None and dh is None:
            return None, "not found", "no data references nearby"
        d = dl if dh is None or (dl is not None and a - lo <= hi - a) else dh
        r = a + d
        s0, s1 = ref.string(a), new.string(r)
        if s0:
            return r, "string near references", "" if s0 == s1 else f"string differs: {s0!r} -> {s1!r}"
        if dl == dh:
            return r, "data between references", ""
        return r, "data near references", \
            f"shifts differ around it ({dl:+#x} below at {lo:08X}, {dh:+#x} above at {hi:08X}): check by hand"


TOKEN = re.compile(r"(?:0x|sub_|__imp__sub_)(8[0-9A-Fa-f]{7})\b")


def occurrences(repo, files):
    for path in files:
        text = (repo / path).read_text(encoding="utf-8", errors="replace")
        in_block = False
        for no, line in enumerate(text.splitlines(), 1):
            code, comment = line, ""
            if path.endswith(".toml"):
                if "#" in line:
                    code, comment = line.split("#", 1)
            else:
                if in_block:
                    end = line.find("*/")
                    code, comment = ("", line) if end < 0 else (line[end + 2:], line[:end])
                    in_block = end < 0
                if "/*" in code and "*/" not in code[code.find("/*"):]:
                    k = code.find("/*")
                    code, comment, in_block = code[:k], comment + code[k:], True
                if "//" in code:
                    k = code.find("//")
                    code, comment = code[:k], comment + code[k:]
            for part, where in ((code, "code"), (comment, "comment")):
                for m in TOKEN.finditer(part):
                    yield path, no, where, int(m.group(1), 16)


def sources(repo, cmakelists, manifest):
    """The files one program is built from: the .cpp files its CMakeLists.txt lists, every header beside them, and
    the function lists its codegen manifest includes. Paths relative to the repository."""
    text = (repo / cmakelists).read_text(encoding="utf-8")
    here = (repo / cmakelists).parent
    files = set()
    for m in re.finditer(r"(src/[\w./-]+\.cpp)", text):
        files.add(here / m.group(1))
    for folder in {f.parent for f in files}:
        files.update(folder.glob("*.h"))
    mtext = (repo / manifest).read_text(encoding="utf-8")
    inc = re.search(r"includes\s*=\s*\[([^\]]*)\]", mtext)
    for name in re.findall(r'"([^"]+)"', inc.group(1) if inc else ""):
        files.add((repo / manifest).parent / name)
    return sorted(str(f.resolve().relative_to(repo.resolve())).replace("\\", "/") for f in files)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sp", nargs=2, metavar=("REF", "NEW"), required=True,
                   help="the decrypted default.xex images: the edition the sources are written for, and the new one")
    p.add_argument("--repo", default=".")
    p.add_argument("--out-dir", required=True, help="the edition's folder (editions/<name>)")
    args = p.parse_args()
    repo = pathlib.Path(args.repo)
    out = pathlib.Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    programs = {"sp": (Mapper(Image(args.sp[0]), Image(args.sp[1])), "CMakeLists.txt", "tbc_manifest.toml")}
    manual = {}
    if (out / "manual.map").exists():
        for line in (out / "manual.map").read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].split()
            if len(line) == 2:
                manual[int(line[0], 16)] = NONE if line[1] == "-" else int(line[1], 16)
    rows, cache = [], {}
    for prog, (mapper, cmakelists, manifest) in programs.items():
        for path, no, where, a in occurrences(repo, sources(repo, cmakelists, manifest)):
            if not BASE <= a < mapper.ref.end:
                continue
            key = (prog, a)
            if key not in cache:
                if prog == "sp" and a in manual:
                    cache[key] = (manual[a], "by hand (manual.map)", "")
                else:
                    cache[key] = mapper.map(a)
            r, how, check = cache[key]
            rows.append((prog, path, no, where, a, r, how, check))
    with open(out / "addresses.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("program\tfile\tline\tin\taddress\tnew\thow\tcheck\n")
        for prog, path, no, where, a, r, how, check in rows:
            new = "none" if r == NONE else f"{r:08X}" if r is not None else "-"
            f.write(f"{prog}\t{path}\t{no}\t{where}\t{a:08X}\t{new}\t{how}\t{check}\n")
    # The maps the build uses (cmake/edition.cmake): every address written in code, old -> new. Addresses only in
    # comments aren't in them (comments naming a mapped address are rewritten too, the others stay as they are).
    for prog, (mapper, _, _) in programs.items():
        code = sorted({r[4] for r in rows if r[0] == prog and r[3] == "code"})
        missing = [a for a in code if cache[(prog, a)][0] is None]
        with open(out / f"{prog}.map", "w", encoding="utf-8", newline="\n") as f:
            f.write("# Game addresses: the edition the code was written for -> this edition. Made by "
                    "tools/edition_map.py; see addresses.tsv and manual.map. \"-\": none in this edition.\n")
            f.write(f"# range {BASE:08X} {mapper.ref.end:08X}\n")
            for a in code:
                r = cache[(prog, a)][0]
                if r == NONE:
                    f.write(f"{a:08X} -\n")
                elif r is not None:
                    f.write(f"{a:08X} {r:08X}\n")
        print(f"{prog}: {len(code)} addresses in code, {len(code) - len(missing)} mapped"
              + (f", NOT FOUND: {' '.join(f'{a:08X}' for a in missing)}" if missing else ""))
    unique = {(r[0], r[4]): r for r in rows}
    checks = sorted({(r[0], r[4]) for r in unique.values() if r[5] is None or r[7]})
    print(f"{len(rows)} places, {len(unique)} addresses; to check by hand (addresses.tsv, column check):",
          " ".join(f"{p}:{a:08X}" for p, a in checks) or "none")


if __name__ == "__main__":
    main()
