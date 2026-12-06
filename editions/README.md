# Editions of the game

Discs from different regions can hold different builds of the game. Our hooks and fixes name game code and data by
address (`sub_827C4D68`, `0x8365CE40`), so each edition needs its own addresses. The sources are written for one
edition, **int** (the retail disc the port was made with); for any other the build compiles copies of them with that
edition's addresses.

| Folder | Edition | Media ID | Region | Languages | Notes |
| --- | --- | --- | --- | --- | --- |
| `int` | Retail disc | 36BCBAA4 | FFFFFFFF (all) | English, German, French, Spanish, Italian | The addresses in the sources |
| `ru` | Russian disc | 4DE6B22E | 00FF0000 (PAL) | Russian (the disc has English too, which isn't used) | Another build (9 May 2008, a month after `int`): its code is laid out differently, so every address moved |

Keep this table and the one in the main README ("Supported discs") in step when adding an edition, and the
installer's list of discs (`SUPPORTED_DISCS` in `installer/tbc_installer.py`).

Each folder holds:

- `xex.sha256`: the SHA-256 of the edition's `default.xex`. The build picks the edition from these.
- `code.txt` (optional): another edition whose executable holds the same code (only the disc header differs), named
  on its last line. The edition is then built with that one's map and function lists, and needs none of its own.
  Check by decrypting both executables and comparing the images.
- `sp.map` (not in `int`): every address the code uses, old and new, one pair a line ("-": none in this edition),
  made by `tools/edition_map.py`.
- `manual.map` (not in `int`): decisions made by hand, which `tools/edition_map.py` puts over its own results (and
  keeps when it's run again), each with the reason. "-" there means the edition has no such code: a function list
  entry for it is left out, a `0x` constant in our code becomes 0 (a return address or flag that never matches),
  and a `sub_` name in our code stops the build (a hook on a function the edition doesn't have needs another way).
- `sp_functions.toml` (optional): codegen settings only that edition needs, added to codegen's includes after ours:
  function starts with no counterpart in `int`, from `tools/scan_uncovered.py` after the edition's first codegen.
- `addresses.tsv` (not in `int`): the mapping's report, one line per place an address is written, with how it was
  found and anything to check by hand.
- `565507D4.refs` (optional): the edition's own shader refs, if its disc files hold the shaders at other places than
  the retail disc's; the build copies it over `assets/pipelines/565507D4.refs`.

Nothing from the game is kept here: addresses and hashes only.

## How the build uses them

`cmake/edition.cmake`, called from CMakeLists.txt:

- **Which edition:** `-DTBC_EDITION=auto` (the default) looks up the SHA-256 of the `default.xex` the manifest names
  in every `xex.sha256`. An executable listed nowhere gives a warning and builds as `int`. `-DTBC_EDITION=ru` picks
  one by hand. `-DTBC_GAME_DIR=<folder>` builds from another game folder (for a test build of a second edition
  without moving the game).
- **Sources:** for an edition other than `int`, every source file of ours and the headers beside them are copied
  into the build folder (`out/build/<preset>/edition/`) with the addresses changed, and those copies are compiled.
  Edit the files in `src/` as always: a build after an edit makes the copies again. An address used in code that
  isn't in the edition's map stops the configure with its name: rerun `tools/edition_map.py`.
- **Codegen:** codegen runs on a copy of the manifest in `generated/edition/` whose function lists (function starts,
  mid-function hooks) have the edition's addresses.
- The game's log says which edition a build is for: "The Bourne Conspiracy PC ... game edition ru".

One source tree builds one edition at a time: `generated/default/` (the recompiled code) belongs to the edition last
built, and it's shared by every build folder of the tree. After building another edition in a tree, delete
`generated/default/codegen.build.stamp` before building `int` there again (or use a second worktree for the other
edition: `git worktree add ..\tbc-ru`).

## Adding an edition, or after changing the sources

After adding a hook or any new address, the maps of every edition other than `int` need it too:

1. Decrypt each executable to its PE image (based at 0x82000000): `default.xex` of `int` and of the edition. Any XEX
   tool will do; keep the images and the tool's keys out of the repository. If both images equal another edition's,
   the new one only needs `code.txt` naming it (skip to 5).
2. `python3 tools/edition_map.py --sp int.img ru.img --out-dir editions/ru` (about 5 minutes).
3. Read what it prints: every address should be mapped, and the ones it lists "to check by hand" (addresses.tsv,
   column `check`) looked at, with the decision in `manual.map`: usually code in functions that differ in that
   edition, and small stubs with several identical candidates (the class tables that point at them, or the starts
   around them, decide). Addresses that are only in comments needn't be.
4. Run codegen for the edition (a configure with `-DTBC_EDITION=<name>`, then the `tbc_codegen` target). Then
   `python tools/scan_uncovered.py <the edition's default.img> generated/default` lists code the analyzer didn't
   reach that looks like the start of a function (as `default_functions_scan.toml` was made for `int`): put them in
   the edition's `sp_functions.toml` and run codegen again. The game stopping with "Call to invalid or unregistered
   function" names one more.
5. A new edition also needs its `xex.sha256` (`sha256sum default.xex`), its line in the installer's list of discs,
   its shader refs if its disc files differ (`assets/pipelines/565507D4.refs`), and a line in the table above.

## The Russian edition (`ru`)

Mapped 5 Dec 2026. The executable is another link of the game (`BourneRUSGame`, 9 May 2008): 53,027 functions
against 53,014, 51,316 of them paired with the retail disc's, nearly all identical. Every address our code uses was
found; by hand (`manual.map`):

- `src/msaa.cpp`: this build's scene renderer doesn't resolve the scene depth a second time after the shadow mask
  (the call `--msaa_off_skip_mask_depth_resolve` skips on the retail disc is gone), so that hook has nothing to do
  here; the inner pass only changed its address constants.
- `default_functions_scan.toml`: 2,306 starts, of which a few small stubs had several identical candidates; those no
  second check confirmed are left out until `tools/scan_uncovered.py` has looked at this build's own codegen.

Language: the game picks `RUS` (`Coalesced.RUS`, the `_RUS` movies) when the console language is Russian
(`--user_language=12`), else `INT` (English); the disc has no other language files. The installer and launcher
always run it in Russian (user, 5 Dec, as Quantum of Solace's Italian disc): no Game language setting, and the
launcher is in Russian too (the game's language decides the launcher's; no English backup for now, user 6 Dec).
