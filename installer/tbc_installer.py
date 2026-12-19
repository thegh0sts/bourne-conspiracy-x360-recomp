"""
The Bourne Conspiracy (Xbox 360) - PC recompilation installer.

Builds the game on the player's own PC from their own disc image:
  1. reads the Xbox 360 ISO (XDVDFS) and extracts the game files, or copies them from a folder the
     player already extracted the disc into
  2. checks default.xex is the right game (title ID 565507D4)
  3. Windows: finds or installs Visual Studio Build Tools (C++, Clang, CMake).
     Linux: pulls the build container (Podman or Docker; see LINUX_BUILD_IMAGE)
  4. downloads the ReXGlue SDK
  5. copies in the bundled project files and builds tbc.exe (Linux: tbc)
  6. creates a desktop shortcut (Linux: a .desktop entry)

No game code or data ships with this installer.
Only the Python standard library is used, so it packages with PyInstaller.
"""

import ctypes
import hashlib
import json
import os
import queue
import re
import shlex
import shutil
import struct
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import zipfile
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from launcher_text import tr

APP_NAME = "The Bourne Conspiracy"
TITLE_ID = 0x565507D4
SDK_VERSION = "0.10.1"
SDK_REPO = "rexglue/rexglue-sdk"
VS_BOOTSTRAPPER = "https://aka.ms/vs/17/release/vs_buildtools.exe"
IS_WINDOWS = os.name == "nt"
IS_LINUX = sys.platform.startswith("linux")
PRESET = "win-amd64-relwithdebinfo" if IS_WINDOWS else "linux-amd64-relwithdebinfo"
EXE_NAME = "tbc.exe" if IS_WINDOWS else "tbc"
MIN_FREE_GB = 25


def data_home() -> Path:
    """Where per-user data goes: %LOCALAPPDATA% on Windows, $XDG_DATA_HOME (~/.local/share) on Linux."""
    if IS_WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


DEFAULT_DIR = data_home() / "BourneConspiracyPC"
LAUNCHER_EXE_NAME = "BourneConspiracy"

# Linux: the game is built inside this container image (Podman, or Docker), the same Steam Runtime 3
# "sniper" environment the Linux SDK bundle is built in (tools/linux/Dockerfile, made and pushed by
# tools/linux/publish_image.sh). The game then runs on the host itself, on any distro with glibc 2.31
# or newer and on the Steam Deck, and nothing has to be installed on the system but Podman/Docker.
LINUX_BUILD_IMAGE = os.environ.get("TBC_BUILD_IMAGE", "ghcr.io/thegh0sts/tbc-build:sniper-1")

VS_COMPONENTS = [
    "Microsoft.VisualStudio.Workload.VCTools",
    "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
    "Microsoft.VisualStudio.Component.VC.Llvm.Clang",
    "Microsoft.VisualStudio.Component.VC.Llvm.ClangToolset",
    "Microsoft.VisualStudio.Component.VC.CMake.Project",
]
# Required on an existing install for us to reuse it.
VS_REQUIRED = [
    "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
    "Microsoft.VisualStudio.Component.VC.Llvm.Clang",
    "Microsoft.VisualStudio.Component.VC.CMake.Project",
]

NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def host_env(extra=None) -> dict:
    """The environment for programs we start (the game, the build tools), without what PyInstaller's
    one-file program set up for itself: on Linux its LD_LIBRARY_PATH points at its own unpacked libraries,
    which the game or Podman would otherwise load instead of the system's."""
    env = dict(os.environ)
    if IS_LINUX and getattr(sys, "frozen", False):
        orig = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if orig is not None:
            env["LD_LIBRARY_PATH"] = orig
        else:
            env.pop("LD_LIBRARY_PATH", None)
    env.update(extra or {})
    return env


def open_path(path):
    """Opens a file or folder with the system's default program."""
    if IS_WINDOWS:
        os.startfile(str(path))
    else:
        subprocess.Popen(["xdg-open", str(path)], env=host_env(), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def desktop_dir() -> Path:
    """The desktop folder (Linux: XDG_DESKTOP_DIR from user-dirs.dirs, else ~/Desktop); home if there's none.
    Windows: the folder Windows itself shows as the desktop. OneDrive's folder backup (on by default on many
    Windows 11 PCs) moves it to %USERPROFILE%\\OneDrive\\Desktop; up to 0.3.6 the shortcut and crash reports
    went to %USERPROFILE%\\Desktop regardless, where the player couldn't see them (007's installer found this)."""
    if IS_WINDOWS:
        d = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            # CSIDL_DESKTOPDIRECTORY
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:
                if Path(buf.value).is_dir():
                    d = Path(buf.value)
        except (AttributeError, OSError, ValueError):
            pass
    else:
        d = Path.home() / "Desktop"
        try:
            cfg = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "user-dirs.dirs"
            m = re.search(r'^XDG_DESKTOP_DIR="([^"]+)"', cfg.read_text(encoding="utf-8"), re.M)
            if m:
                d = Path(m.group(1).replace("$HOME", str(Path.home())))
        except OSError:
            pass
    return d if d.is_dir() else Path.home()


def shortcut_path() -> Path:
    """The desktop shortcut (Windows)."""
    return desktop_dir() / f"{APP_NAME}.lnk"


def _ps_quote(p) -> str:
    return str(p).replace("'", "''")


def write_shortcut(lnk: Path, target: Path, args: str, workdir: Path, icon: Path = None) -> bool:
    """Creates (or replaces) a Windows shortcut; True when the .lnk file is really there afterwards (PowerShell can
    exit 0 without writing it)."""
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');"
          "$s.TargetPath='{exe}';$s.Arguments='{args}';"
          "$s.WorkingDirectory='{wd}';{icon}$s.Save()").format(
        lnk=_ps_quote(lnk), exe=_ps_quote(target), args=_ps_quote(args), wd=_ps_quote(workdir),
        icon=f"$s.IconLocation='{_ps_quote(icon)},0';" if icon and Path(icon).exists() else "")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NO_WINDOW, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and lnk.is_file()


def shortcut_target(lnk: Path):
    """The program a Windows shortcut starts, or None if it can't be read."""
    ps = f"(New-Object -ComObject WScript.Shell).CreateShortcut('{_ps_quote(lnk)}').TargetPath"
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NO_WINDOW, timeout=60,
                           capture_output=True, text=True)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() or None if r.returncode == 0 else None


def extract_zip(zip_path: Path, dest: Path):
    """Unzips keeping the files' Unix permissions (the SDK's bin/rexglue must stay executable on Linux)."""
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            out = zf.extract(info, dest)
            mode = info.external_attr >> 16
            if not IS_WINDOWS and mode & 0o777:
                os.chmod(out, mode & 0o777)


def linux_distro() -> str:
    """The distro family from /etc/os-release: steamos, debian, fedora, arch, suse or ''."""
    try:
        text = Path("/etc/os-release").read_text(encoding="utf-8").lower()
    except OSError:
        return ""
    ids = " ".join(m.group(1).strip('"') for m in re.finditer(r"^(?:id|id_like)=(.*)$", text, re.M))
    for name, keys in (("steamos", ("steamos",)), ("debian", ("debian", "ubuntu")), ("fedora", ("fedora", "rhel")),
                       ("arch", ("arch",)), ("suse", ("suse",))):
        if any(k in ids for k in keys):
            return name
    return ""


def container_engine():
    """Podman (preferred: rootless, and on SteamOS) or Docker: (path, name), or None."""
    for name in ("podman", "docker"):
        exe = shutil.which(name)
        if exe:
            return exe, name
    return None


class InstallError(Exception):
    """An error with a message meant for the player."""


def resource_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def payload_dir() -> Path:
    return resource_dir() / "payload"


# --------------------------------------------------------------------------
# XDVDFS (Xbox disc filesystem) reader
# --------------------------------------------------------------------------

SECTOR = 2048
XDVDFS_MAGIC = b"MICROSOFT*XBOX*MEDIA"
# Where the game partition starts inside an ISO: plain/rebuilt, XGD2, XGD3, XGD1.
PARTITION_OFFSETS = [0, 0xFD90000, 0x2080000, 0x18300000]


class XisoReader:
    def __init__(self, path: Path):
        self.f = open(path, "rb")
        self.base = None
        for off in PARTITION_OFFSETS:
            self.f.seek(off + 32 * SECTOR)
            if self.f.read(20) == XDVDFS_MAGIC:
                self.base = off
                root_sector, root_size = struct.unpack("<II", self.f.read(8))
                self.root = (root_sector, root_size)
                break
        if self.base is None:
            self.f.close()
            raise InstallError(
                "This doesn't look like an Xbox 360 disc image.\n"
                "Choose the .iso file you made from your game disc.")

    def close(self):
        self.f.close()

    def _read(self, sector: int, size: int) -> bytes:
        self.f.seek(self.base + sector * SECTOR)
        return self.f.read(size)

    def read_file(self, name: str, limit=None):
        """A file at the disc's root (name in any case): its first `limit` bytes, or all of it; None if it isn't
        there."""
        for rel, is_dir, start, size in self.walk():
            if "/" in rel:
                continue
            if not is_dir and rel.lower() == name.lower():
                return self._read(start, size if limit is None else min(size, limit))
        return None

    def walk(self, sector=None, size=None, prefix=""):
        """Yield (relative_path, is_dir, start_sector, file_size)."""
        if sector is None:
            sector, size = self.root
        if size == 0:
            return
        table = self._read(sector, size)
        seen = set()
        stack = [0]
        out = []
        while stack:
            off = stack.pop()
            if off in seen or off + 14 > len(table):
                continue
            seen.add(off)
            left, right, start, fsize, attr, nlen = struct.unpack_from("<HHIIBB", table, off)
            if left == 0xFFFF and right == 0xFFFF:
                continue  # padding
            name = table[off + 14: off + 14 + nlen].decode("latin-1")
            out.append((name, attr, start, fsize))
            if left:
                stack.append(left * 4)
            if right:
                stack.append(right * 4)
        for name, attr, start, fsize in sorted(out):
            rel = f"{prefix}{name}"
            if attr & 0x10:
                yield rel, True, start, fsize
                yield from self.walk(start, fsize, rel + "/")
            else:
                yield rel, False, start, fsize

    def extract(self, dest: Path, progress, skip=("$SystemUpdate",), only=None):
        """Extract the disc (or, with `only`, just those relative paths) into dest."""
        entries = [e for e in self.walk() if e[0].split("/")[0] not in skip]
        if only is not None:
            entries = [e for e in entries if e[0] in only]
        total = sum(e[3] for e in entries if not e[1]) or 1
        done = 0
        for rel, is_dir, start, size in entries:
            target = dest / rel
            if is_dir:
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            self.f.seek(self.base + start * SECTOR)
            with open(target, "wb") as out:
                left = size
                while left:
                    chunk = self.f.read(min(left, 8 << 20))
                    if not chunk:
                        raise InstallError(tr("The disc image ends early while reading {file}.\n"
                                              "It may be incomplete or damaged.", file=rel))
                    out.write(chunk)
                    left -= len(chunk)
                    done += len(chunk)
                    progress(done / total, rel)
        return len(entries)


class FolderSource:
    """An already-extracted game folder (default.xex, BourneGame\\...), read like XisoReader: walk() lists it,
    extract() copies from it. For players who extracted their disc before (extract-xiso, an older install)."""

    def __init__(self, path: Path):
        self.path = path

    def close(self):
        pass

    def read_file(self, name: str, limit=None):
        """A file at the folder's root (name in any case): its first `limit` bytes, or all of it; None if it isn't
        there."""
        try:
            match = next((f for f in self.path.iterdir() if f.is_file() and f.name.lower() == name.lower()), None)
            if match is None:
                return None
            with open(match, "rb") as f:
                return f.read() if limit is None else f.read(limit)
        except OSError:
            return None

    def walk(self):
        """Yield (relative_path, is_dir, None, file_size), parents before their contents."""
        for here, dirs, files in os.walk(self.path):
            dirs.sort()
            rel_dir = Path(here).relative_to(self.path).as_posix()
            prefix = "" if rel_dir == "." else rel_dir + "/"
            for d in dirs:
                yield prefix + d, True, None, 0
            for f in sorted(files):
                yield prefix + f, False, None, (Path(here) / f).stat().st_size

    def extract(self, dest: Path, progress, skip=("$SystemUpdate",), only=None):
        """Copy the folder (or, with `only`, just those relative paths) into dest."""
        entries = [e for e in self.walk() if e[0].split("/")[0] not in skip]
        if only is not None:
            entries = [e for e in entries if e[0] in only]
        total = sum(e[3] for e in entries if not e[1]) or 1
        done = 0
        for rel, is_dir, _start, size in entries:
            target = dest / rel
            if is_dir:
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path / rel, "rb") as src, open(target, "wb") as out:
                while True:
                    chunk = src.read(8 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    progress(done / total, rel)
            if target.stat().st_size != size:
                raise InstallError(tr("Couldn't copy {file} from the game folder.", file=rel))
        return len(entries)


def game_folder(path: Path):
    """The extracted game folder a chosen path means: the folder itself when it holds default.xex, the folder of a
    chosen default.xex, or the one subfolder holding default.xex (a folder the game was extracted into). None when
    there's none."""
    if path.is_file():
        return path.parent if path.name.lower() == "default.xex" else None
    if not path.is_dir():
        return None
    if (path / "default.xex").is_file():
        return path
    try:
        inner = [d for d in path.iterdir() if d.is_dir() and (d / "default.xex").is_file()]
    except OSError:
        return None
    return inner[0] if len(inner) == 1 else None


def open_source(path: Path):
    """The game's source: a disc image (XisoReader) or an extracted game folder (FolderSource)."""
    folder = game_folder(path)
    if folder is not None:
        return FolderSource(folder)
    return XisoReader(path)


def sdk_codegen(sdk: Path):
    """The SDK's code generator: bin\\rexglue.exe from a Release build (bundles up to tbc19, the stock SDK), or
    bin\\rexgluerd.exe from the RelWithDebInfo-only builds (tbc20 on; tools\\sdk-patches\\0018). None if neither."""
    ext = ".exe" if IS_WINDOWS else ""
    for name in ("rexglue", "rexgluerd"):
        exe = sdk / "bin" / (name + ext)
        if exe.is_file():
            return exe
    return None


def xex_title_id(path: Path) -> int:
    with open(path, "rb") as f:
        return xex_ids(f.read(0x8000))[0]


def xex_ids(head: bytes):
    """(title ID, media ID) from a default.xex's first bytes: its execution info (optional header 0x40006)."""
    if head[:4] != b"XEX2":
        raise InstallError(tr("default.xex on this disc isn't a valid Xbox 360 executable."))
    count = struct.unpack(">I", head[0x14:0x18])[0]
    for i in range(count):
        key, val = struct.unpack(">II", head[24 + i * 8: 32 + i * 8])
        if key == 0x40006:
            media_id = struct.unpack(">I", head[val: val + 4])[0]
            title_id = struct.unpack(">I", head[val + 12: val + 16])[0]
            return title_id, media_id
    raise InstallError(tr("Couldn't read the title ID from default.xex."))


# The discs the port supports, by media ID (user, 5 Dec: a media ID whitelist, no file hashes): its name and the
# languages its game files have (the launcher's Game language). The recompiled code and the port's fixes are made for
# each disc's executable (editions/README.md: the build picks the disc's edition from its default.xex), so another
# disc can't be built. Known so far: the retail disc, also Pa3uk's (GitHub issue 24), and the Russian disc (another
# build of the game). The Russian disc has English too, but plays in Russian only (user, 5 Dec: as Quantum of Solace's
# Italian disc; its English is ignored, user 6 Dec). Add a disc here once its edition is in editions/.
GAME_LANGUAGES = ["English", "French", "German", "Spanish", "Italian"]  # the retail disc's (user, 6 Dec)
SUPPORTED_DISCS = {
    "36BCBAA4": ("Retail disc", GAME_LANGUAGES),
    "4DE6B22E": ("Russian disc", ["Russian"]),
}
SUPPORTED_MEDIA_IDS = set(SUPPORTED_DISCS)


# The game's languages by the suffix of their text file, BourneGame/Localization/Coalesced.<suffix> (Unreal's
# language codes: the retail disc's INT DEU FRA ESN ITA, the Russian disc's INT and RUS).
LOCALIZATION_DIR = "BourneGame/Localization/"
LANGUAGE_SUFFIXES = {"INT": "English", "DEU": "German", "FRA": "French", "ESN": "Spanish", "ITA": "Italian",
                     "RUS": "Russian"}


def found_languages(paths) -> set:
    """The game's languages whose text file (Coalesced.<suffix>) is among the paths (relative, / separated)."""
    found = set()
    for rel in paths:
        if rel.upper().startswith(LOCALIZATION_DIR.upper()):
            name = rel[len(LOCALIZATION_DIR):]
            stem, _, suffix = name.rpartition(".")
            if stem.lower() == "coalesced" and suffix.upper() in LANGUAGE_SUFFIXES:
                found.add(LANGUAGE_SUFFIXES[suffix.upper()])
    return found


class Disc:
    """The disc a chosen image or folder holds, as the install screen shows it (media_id: eight hex digits), with its
    name and languages. A listed disc's are known (SUPPORTED_DISCS: the retail disc's five, the Russian disc's Russian,
    which plays in Russian only though its files have English too). A disc that isn't listed: the ones its files have
    (found: scanned from BourneGame/Localization, user 6 Dec), else the retail disc's."""

    def __init__(self, title_id: int, media_id: int, found=None):
        self.title_id, self.media_id = title_id, f"{media_id:08X}"
        if self.media_id in SUPPORTED_DISCS:
            self.name, languages = SUPPORTED_DISCS[self.media_id]
        else:
            self.name = ""
            languages = [lang for lang in LANGUAGE_SUFFIXES.values() if lang in (found or ())] or GAME_LANGUAGES
        self.languages = list(languages)


def game_languages(game_dir) -> list:
    """The languages an installed game's disc has (its default.xex's media ID), for the launcher's Game language: the
    retail disc's five when it can't be read."""
    try:
        with open(Path(game_dir) / "default.xex", "rb") as f:
            ids = xex_ids(f.read(0x8000))
        folder = Path(game_dir) / LOCALIZATION_DIR
        found = found_languages(LOCALIZATION_DIR + p.name for p in folder.iterdir()) \
            if f"{ids[1]:08X}" not in SUPPORTED_DISCS and folder.is_dir() else None
        return Disc(*ids, found=found).languages
    except (OSError, InstallError, struct.error):
        return GAME_LANGUAGES


def read_disc(path: Path) -> Disc:
    """Which disc a chosen disc image or game folder is, read from its default.xex without extracting anything (as
    007's installer). Raises InstallError when it isn't an Xbox 360 game, is another game, or its media ID isn't
    listed (SUPPORTED_MEDIA_IDS)."""
    reader = open_source(path)
    try:
        head = reader.read_file("default.xex", limit=0x8000)
        if head is None:
            raise InstallError(tr("This disc image has no default.xex. Is it an Xbox 360 game disc?"))
        title_id, media_id = xex_ids(head)
        if title_id != TITLE_ID:
            raise InstallError(tr("This disc image is a different game (title ID {id}).\nThis installer needs The "
                                  "Bourne Conspiracy (title ID 565507D4).", id=f"{title_id:08X}"))
        # A disc that isn't listed: the languages its files have (user, 6 Dec), the localisation folder's
        # Coalesced.<language> files (a listed disc's are known).
        found = None if f"{media_id:08X}" in SUPPORTED_DISCS else \
            found_languages(rel for rel, is_dir, *_ in reader.walk() if not is_dir)
        disc = Disc(title_id, media_id, found)
        if disc.media_id not in SUPPORTED_MEDIA_IDS:
            raise InstallError(tr("This disc isn't supported yet (media ID {id}). The port is made for each disc's "
                                  "exact game files, so it can't install this one. Send us its media ID so it can be "
                                  "added.", id=disc.media_id))
        return disc
    finally:
        reader.close()


# --------------------------------------------------------------------------
# Tools: Visual Studio Build Tools, ReXGlue SDK
# --------------------------------------------------------------------------

def vswhere() -> Path:
    return Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / \
        "Microsoft Visual Studio" / "Installer" / "vswhere.exe"


# Visual Studio 2022 (17) and newer: 2019's Clang is too old for the SDK.
VS_VERSIONS = "[17.0,"


def _vswhere_paths(*extra):
    exe = vswhere()
    if not exe.exists():
        return []
    args = [str(exe), "-products", "*", "-version", VS_VERSIONS, "-sort", "-property", "installationPath", *extra]
    try:
        out = subprocess.run(args, capture_output=True, text=True, creationflags=NO_WINDOW).stdout
    except OSError:
        return []
    return [Path(line.strip()) for line in out.splitlines() if line.strip()]


def find_vs():
    # Every instance with all the parts, newest first (-latest would only look at the newest one, and miss a
    # complete Build Tools next to a newer Visual Studio without Clang).
    for path in _vswhere_paths("-requires", *VS_REQUIRED):
        vcvars = path / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
        if vcvars.exists():
            return vcvars
    return None


def find_vs_incomplete():
    """A Visual Studio 2022+ install (Build Tools, Community, ...) that has the C++ build tools' basics but not
    every part we need: the parts are added to it (setup.exe modify) instead of installing Build Tools beside it.
    Running the Build Tools bootstrapper with --add where Build Tools is already installed doesn't change that
    install, which left people with "finished installing but couldn't be found"."""
    paths = _vswhere_paths()
    with_msvc = set(_vswhere_paths("-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"))
    for path in paths:
        if path in with_msvc:
            return path
    return paths[0] if paths else None


def http_get(url: str, accept="application/octet-stream") -> urllib.request.addinfourl:
    req = urllib.request.Request(url, headers={"User-Agent": "tbc-recomp-installer", "Accept": accept})
    return urllib.request.urlopen(req, timeout=60)


def download(url: str, dest: Path, progress):
    with http_get(url) as r:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        with open(dest, "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if total:
                    progress(done / total)


def find_sdk_asset():
    api = f"https://api.github.com/repos/{SDK_REPO}/releases"
    releases = []
    for tag in (f"v{SDK_VERSION}", SDK_VERSION):
        try:
            with http_get(f"{api}/tags/{tag}", "application/vnd.github+json") as r:
                releases = [json.load(r)]
                break
        except Exception:
            continue
    if not releases:
        with http_get(f"{api}?per_page=100", "application/vnd.github+json") as r:
            releases = [x for x in json.load(r) if SDK_VERSION in (x.get("tag_name", "") + x.get("name", ""))]
    for rel in releases:
        for a in rel.get("assets", []):
            n = a["name"].lower()
            system = "win" if IS_WINDOWS else "linux"
            if (n.endswith(".zip") or n.endswith(".tar.gz")) and system in n and ("amd64" in n or "x64" in n):
                return a["browser_download_url"], a["name"]
    raise InstallError(tr("Couldn't find the ReXGlue SDK {version} for Windows on GitHub.", version=SDK_VERSION))


def bundled_sdk():
    """The SDK zip packed into this installer by build_installer.bat, if any: our own build
    with AMD FidelityFX (FSR/CAS) and Skullburglar's performance patches (tools/build_sdk.bat)."""
    folder = payload_dir() / "sdk"
    zips = sorted(folder.glob("*.zip")) if folder.is_dir() else []
    return zips[0] if zips else None


def find_sdk_root(folder: Path):
    for cfg in folder.rglob("rexglue-config.cmake"):
        # .../<root>/lib/cmake/rexglue/rexglue-config.cmake
        return cfg.parents[3]
    for cfg in folder.rglob("rexglueConfig.cmake"):
        return cfg.parents[3]
    return None


# --------------------------------------------------------------------------
# The install job (runs on a worker thread)
# --------------------------------------------------------------------------

def hardware_summary() -> str:
    """The CPU (name, cores, threads) and RAM, for install.log (and the game logs the same at start): a report from
    a slow PC then answers that without asking (GitHub issue 24: a 4-thread i5-2550K)."""
    name, cores, ram = "unknown", 0, 0.0
    threads = os.cpu_count() or 0
    try:
        if IS_WINDOWS:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                name = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
            size = ctypes.c_ulong(0)
            kernel32 = ctypes.windll.kernel32
            kernel32.GetLogicalProcessorInformationEx(0, None, ctypes.byref(size))  # 0: RelationProcessorCore
            buf = ctypes.create_string_buffer(size.value)
            if size.value and kernel32.GetLogicalProcessorInformationEx(0, buf, ctypes.byref(size)):
                offset = 0
                while offset + 8 <= size.value:
                    relationship, entry = struct.unpack_from("<II", buf.raw, offset)
                    if entry == 0:
                        break
                    cores += relationship == 0
                    offset += entry

            class MemoryStatus(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                            ("page_avail", ctypes.c_ulonglong), ("virtual_total", ctypes.c_ulonglong),
                            ("virtual_avail", ctypes.c_ulonglong), ("extended", ctypes.c_ulonglong)]
            status = MemoryStatus()
            status.length = ctypes.sizeof(MemoryStatus)
            if kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                ram = status.total / 2 ** 30
        else:
            pairs, package = set(), ""
            for line in Path("/proc/cpuinfo").read_text(errors="replace").splitlines():
                key, _, value = (part.strip() for part in line.partition(":"))
                if key == "model name" and name == "unknown":
                    name = value
                elif key == "physical id":
                    package = value
                elif key == "core id":
                    pairs.add((package, value))
            cores = len(pairs)
            ram = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2 ** 30
    except Exception:  # only for the log: never stop an install over it
        pass
    return f"{name}, {cores or '?'} cores, {threads} threads; RAM {ram:.1f} GB"


# The deepest path the Windows build writes under the install location (an object file of the recompiled code),
# beyond the location itself: CMake warns from 250 characters, and a longer path can fail the build (GitHub issue
# 24: a location of 125 characters got to 240).
BUILD_PATH_EXTRA = len(r"\project\out\build\win-amd64-relwithdebinfo\CMakeFiles\tbc_recomp.dir\generated\default"
                       r"\tbc_recomp.123.cpp.obj")
# Beside the build (out/build/<preset>): the media ID of the disc it was built for (Installer.clear_old_build).
DISC_MARKER = "tbc_disc.txt"
MAX_BUILD_PATH = 225  # with some margin: the estimate came to 235 for that location, CMake counted 240


def enclosing_install(root: Path):
    """An earlier install or build folder that `root` would be inside (GitHub issue 24: an install into another
    install's build folder put the new tbc.exe deep inside it, next to the old one), or None. `root` itself being
    an install is a reinstall: fine."""
    parts = [p.lower() for p in root.parts]
    for i in range(len(parts) - 1):
        if parts[i] == "out" and parts[i + 1] == "build":
            return Path(*root.parts[:i])
    for folder in root.parents:
        try:
            if (folder / EXE_NAME).is_file() or ((folder / "install.log").is_file() and (folder / "project").is_dir()):
                return folder
        except OSError:
            continue
    return None


class Installer:
    def __init__(self, iso: Path, root: Path, ui):
        # Missing components (Visual Studio Build Tools, the SDK when it isn't bundled) are always
        # downloaded and installed: the install screen says so before Install is clicked, and
        # Windows asks for administrator permission for the Build Tools itself.
        self.iso, self.root, self.ui = iso, root, ui
        self.game = root / "game"
        self.project = root / "project"
        self.sdk_dir = root / "rexglue-sdk"
        self.log_path = root / "install.log"
        self.exe = self.project / "out" / "build" / PRESET / EXE_NAME

    # helpers ------------------------------------------------------------
    def log(self, msg):
        line = time.strftime("[%H:%M:%S] ") + msg
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        self.ui.put(("log", line))

    def status(self, msg, frac=None):
        self.ui.put(("status", msg, frac))

    def stage(self, start, end):
        return lambda f, *a: self.ui.put(("progress", start + (end - start) * max(0.0, min(1.0, f))))

    def run_logged(self, cmd, progress=None, cwd=None):
        self.log("> " + cmd)
        env = host_env()
        env.pop("REXSDK_DIR", None)
        # Tool folders go first on PATH here, in the environment the command starts with, never as
        # `set "PATH=...;%PATH%"` in the command: cmd expands %PATH% when it reads the whole line,
        # before vcvars64.bat has run, so a second such `set` in the line threw the first away
        # (which is how CMake went missing). vcvars64.bat then adds its own in front.
        if getattr(self, "path_first", None):
            env["PATH"] = os.pathsep.join(self.path_first + [env.get("PATH", "")])
        p = subprocess.Popen(cmd, shell=True, cwd=cwd, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace",
                             creationflags=NO_WINDOW)
        tail = []
        for line in p.stdout:
            line = line.rstrip()
            if not line:
                continue
            self.log(line)
            tail = (tail + [line])[-25:]
            m = re.match(r"\[(\d+)/(\d+)\]", line)
            if m and progress:
                progress(int(m.group(1)) / int(m.group(2)))
        if p.wait() != 0:
            raise InstallError(tr("A build step failed. Click \"Open log\" for details.\n\nLast output:\n{output}",
                                  output="\n".join(tail[-8:])))

    # steps --------------------------------------------------------------
    def check_space(self):
        self.root.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(self.root).free / 1e9
        self.log(f"Free space at install location: {free:.1f} GB")
        if free < MIN_FREE_GB:
            raise InstallError(tr("Not enough free space. The install needs about {needed} GB, and the chosen drive "
                                  "has {free} GB free.", needed=MIN_FREE_GB, free=f"{free:.0f}"))

    # Files the launcher edits (settings live in the packed engine config, and the table of
    # contents records its size and MD5): checked for presence only, never restored from the disc.
    EDITED_FILES = {"bournegame/config/xenon/cooked/coalesced.ini", "bournegame/xbox360toc.txt"}

    def verify_game(self, reader):
        """Check the extracted game against the disc: every folder present (empty ones too: a
        missing game\\Engine crashed the game at startup with "Failed to enumerate directory"),
        every file present at the disc's size. Missing folders are created and missing or
        wrong-sized files extracted again; anything still wrong stops the install."""
        self.status(tr("Checking game files..."))
        entries = [e for e in reader.walk() if e[0].split("/")[0] != "$SystemUpdate"]
        bad, made = [], 0
        for rel, is_dir, _start, size in entries:
            target = self.game / rel
            if is_dir:
                if not target.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    made += 1
                    self.log(f"Created missing folder {rel}")
                continue
            if not target.is_file():
                bad.append(rel)
            elif rel.lower() not in self.EDITED_FILES and target.stat().st_size != size:
                bad.append(rel)
        if bad:
            self.log(f"{len(bad)} game file(s) missing or the wrong size, extracting them again: "
                     + ", ".join(bad[:10]) + (" ..." if len(bad) > 10 else ""))
            reader.extract(self.game, lambda frac, name: None, only=set(bad))
            still = [r for r in bad if not (self.game / r).is_file()]
            if still:
                raise InstallError(tr("Some game files couldn't be extracted from the disc image:\n{files}\nThe image "
                                      "may be incomplete or damaged.", files="\n".join(still[:10])))
        files = sum(1 for e in entries if not e[1])
        self.log(f"Game files checked: {files} files, {len(entries) - files} folders"
                 f" ({made} folder(s) created, {len(bad)} file(s) restored)")

    def source_is_install(self) -> bool:
        """Whether the chosen source is the install's own game folder (or inside it): then it must never be
        deleted and extracted again over itself."""
        folder = game_folder(self.iso)
        if folder is None:
            return False
        try:
            folder, game = folder.resolve(), self.game.resolve()
        except OSError:
            return False
        return folder == game or game in folder.parents

    def extract_game(self):
        xex = self.game / "default.xex"
        # The chosen disc must be a supported one (its media ID listed), as the install screen
        # already checked: checked again here, before anything is copied.
        disc = read_disc(self.iso)
        self.media_id = disc.media_id  # the build folder is cleared when it was built for another disc (clear_old_build)
        self.log(f"Disc: {disc.name}, media ID {disc.media_id} (supported); languages {', '.join(disc.languages)}")
        if xex.exists() and (self.game / "BourneGame").exists():
            try:
                with open(xex, "rb") as f:
                    same_game = xex_ids(f.read(0x8000)) == (TITLE_ID, int(disc.media_id, 16))
            except (OSError, InstallError):
                same_game = False
            if not same_game and not self.source_is_install():
                self.log("The install's game files aren't this disc's (or changed): extracting this disc again.")
                self.disc_changed = True
            if same_game:
                self.log("Game files already extracted, skipping.")
                if self.source_is_install():
                    return  # the install's own game folder chosen as the source: nothing to compare it with
                reader = open_source(self.iso)
                try:
                    self.verify_game(reader)
                finally:
                    reader.close()
                return
        if self.source_is_install():
            raise InstallError(tr("The chosen game folder is the install's own game folder, and it's incomplete. "
                                  "Choose your disc image or another copy of the game."))
        self.status(tr("Reading your disc image..."))
        reader = open_source(self.iso)
        try:
            names = {e[0].lower() for e in reader.walk() if "/" not in e[0]}
            if "default.xex" not in names:
                raise InstallError(tr("This disc image has no default.xex. Is it an Xbox 360 game disc?"))
            if isinstance(reader, FolderSource) and xex_title_id(reader.path / "default.xex") != TITLE_ID:
                tid = xex_title_id(reader.path / "default.xex")  # check before copying gigabytes
                raise InstallError(tr("This disc image is a different game (title ID {id}).\nThis installer needs "
                                      "The Bourne Conspiracy (title ID 565507D4).", id=f"{tid:08X}"))
            if self.game.exists():
                shutil.rmtree(self.game)
            self.status(tr("Copying game files...") if isinstance(reader, FolderSource) else
                        tr("Extracting game files..."))
            prog = self.stage(0.02, 0.30)
            last = [0.0]

            def p(frac, name):
                if frac - last[0] > 0.002:
                    last[0] = frac
                    prog(frac)
                    self.status((tr("Copying game files... {percent}%", percent=f"{frac * 100:.0f}")
                                 if isinstance(reader, FolderSource) else
                                 tr("Extracting game files... {percent}%", percent=f"{frac * 100:.0f}")))
            n = reader.extract(self.game, p)
            self.log(f"Extracted {n} entries to {self.game}")
            self.verify_game(reader)
        finally:
            reader.close()
        tid = xex_title_id(xex)
        if tid != TITLE_ID:
            raise InstallError(tr("This disc image is a different game (title ID {id}).\nThis installer needs The "
                                  "Bourne Conspiracy (title ID 565507D4).", id=f"{tid:08X}"))
        self.log("Title ID OK: 565507D4")

    def ensure_vs(self):
        self.status(tr("Looking for C++ build tools..."))
        vcvars = find_vs()
        if vcvars:
            self.log(f"Using build tools: {vcvars}")
            return vcvars
        existing = find_vs_incomplete()
        if existing:
            vcvars = self.complete_vs(existing)
            if vcvars:
                return vcvars
        self.status(tr("Downloading Visual Studio Build Tools installer..."))
        boot = self.root / "vs_buildtools.exe"
        download(VS_BOOTSTRAPPER, boot, self.stage(0.30, 0.31))
        self.status(tr("Installing Visual Studio Build Tools (several GB, this can take 10-30 minutes)..."))
        self.log("Windows will ask for administrator permission.")
        args = ["--quiet", "--wait", "--norestart", "--nocache", "--includeRecommended"]
        for c in VS_COMPONENTS:
            args += ["--add", c]
        ps = ("$p = Start-Process -FilePath '{}' -ArgumentList '{}' -Verb RunAs -Wait -PassThru; exit $p.ExitCode"
              .format(str(boot).replace("'", "''"), " ".join(args)))
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NO_WINDOW)
        self.log(f"Build Tools installer exit code: {r.returncode}")
        if r.returncode not in (0, 3010):
            raise InstallError(tr("Installing Visual Studio Build Tools failed or was cancelled (code {code}).",
                                  code=r.returncode))
        vcvars = find_vs()
        if not vcvars:
            raise InstallError(tr("Build Tools finished installing but couldn't be found. Restart your PC and run "
                                  "the installer again."))
        return vcvars

    def complete_vs(self, path: Path):
        """Adds the missing parts to the Visual Studio install at `path`. None if that didn't work out (the caller
        then installs Build Tools on its own)."""
        setup = vswhere().parent / "setup.exe"
        self.log(f"Visual Studio at {path} is missing parts we need (C++ build tools, Clang, CMake).")
        if not setup.exists():
            self.log("Visual Studio Installer (setup.exe) not found; installing Build Tools instead.")
            return None
        self.status(tr("Adding the missing C++ parts to your Visual Studio (this can take 10-30 minutes)..."))
        self.log("Windows will ask for administrator permission.")
        args = ["modify", "--installPath", f'"{path}"', "--quiet", "--norestart", "--includeRecommended"]
        for c in VS_COMPONENTS:
            args += ["--add", c]
        ps = ("$p = Start-Process -FilePath '{}' -ArgumentList '{}' -Verb RunAs -Wait -PassThru; exit $p.ExitCode"
              .format(str(setup).replace("'", "''"), " ".join(args).replace("'", "''")))
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NO_WINDOW)
        self.log(f"Visual Studio Installer (modify) exit code: {r.returncode}")
        vcvars = find_vs()
        if vcvars:
            self.log(f"Using build tools: {vcvars}")
            return vcvars
        if r.returncode in (0, 3010):
            self.log("The parts were added but the build tools still weren't found; installing Build Tools instead.")
        return None

    def ensure_sdk(self):
        root = find_sdk_root(self.sdk_dir) if self.sdk_dir.exists() else None
        bundled = bundled_sdk()
        if bundled:
            # Use the SDK packed into this installer. An install made with a different SDK
            # (the stock download, or an older bundle) is replaced; the marker file says which.
            marker = self.sdk_dir / ".tbc-sdk"
            current = marker.read_text(encoding="utf-8").strip() if marker.exists() else ""
            # Also unpacked again when its code generator is missing (an interrupted unpack, or a bundle built
            # without it, as a test build of tbc20 was).
            if root and current == bundled.name and sdk_codegen(root):
                self.log(f"ReXGlue SDK already present: {root} ({bundled.name})")
                return root
            self.status(tr("Unpacking the ReXGlue SDK..."))
            self.log(f"Unpacking bundled SDK {bundled.name}")
            if self.sdk_dir.exists():
                shutil.rmtree(self.sdk_dir)
            self.sdk_dir.mkdir(parents=True)
            extract_zip(bundled, self.sdk_dir)
            marker.write_text(bundled.name, encoding="utf-8")
            root = find_sdk_root(self.sdk_dir)
            if not root:
                raise InstallError(tr("The bundled ReXGlue SDK doesn't have the expected layout."))
            self.log(f"ReXGlue SDK: {root}")
            return root
        if root:
            self.log(f"ReXGlue SDK already present: {root}")
            return root
        self.status(tr("Downloading ReXGlue SDK {version}...", version=SDK_VERSION))
        url, name = find_sdk_asset()
        self.log(f"SDK download: {url}")
        z = self.root / name
        download(url, z, self.stage(0.40, 0.45))
        if name.lower().endswith(".zip"):
            extract_zip(z, self.sdk_dir)
        else:
            import tarfile
            with tarfile.open(z) as tf:
                tf.extractall(self.sdk_dir)
        z.unlink(missing_ok=True)
        root = find_sdk_root(self.sdk_dir)
        if not root:
            raise InstallError(tr("The downloaded ReXGlue SDK doesn't have the expected layout."))
        self.log(f"ReXGlue SDK: {root}")
        return root

    def setup_project(self):
        self.status(tr("Preparing project files..."))
        src = payload_dir() / "project"
        if not src.exists():
            raise InstallError(tr("Installer is missing its project files (payload). Re-download the installer."))
        self.project.mkdir(parents=True, exist_ok=True)
        for item in src.rglob("*"):
            if item.is_file():
                dst = self.project / item.relative_to(src)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, dst)
        # Point the manifest at the extracted game.
        man = self.project / "tbc_manifest.toml"
        text = man.read_text(encoding="utf-8")
        text = re.sub(r'(?m)^game_root\s*=.*$', 'game_root = "../game"', text)
        text = re.sub(r'(?m)^file_path\s*=.*$', 'file_path = "../game/default.xex"', text)
        # LF, as rexglue writes it back when it stamps sdk_version after codegen: with CRLF (write_text's default on
        # Windows) the manifest changed between the installer's codegen and the build's, so the build's run saw a
        # different input fingerprint and generated everything again (5.5 min on a 4-thread CPU: GitHub issue 24).
        # (open(), not write_text: write_text's newline needs Python 3.10, and the Linux build image's is 3.9.)
        with open(man, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        self.log("Project files copied; manifest points at ../game")

    def sources_digest(self):
        """The generated source list (generated/default/sources.cmake), or None before the first code generation."""
        try:
            return hashlib.sha256((self.project / "generated" / "default" / "sources.cmake").read_bytes()).hexdigest()
        except OSError:
            return None

    def cached_compiler(self):
        """The C++ compiler the build folder was configured with (CMakeCache.txt), or None if it wasn't yet."""
        try:
            text = (self.project / "out" / "build" / PRESET / "CMakeCache.txt").read_text(errors="replace")
        except OSError:
            return None
        m = re.search(r"(?m)^CMAKE_CXX_COMPILER:[A-Z]*=(.*)$", text)
        return m.group(1).strip() if m else None

    def build_dir(self) -> Path:
        return self.project / "out" / "build" / PRESET

    def clear_old_build(self):
        """The build folder is removed, so the build is set up again (a full rebuild), when it can't be reused:
        * it was made for the project somewhere else (an install folder copied or renamed, e.g. tbc4 copied to tbc1,
          user 6 Dec): CMake refuses it ("The current CMakeCache.txt directory ... is different");
        * it was built for another disc (the Russian disc installed over the retail one, user 6 Dec): the code
          generator rewrites every generated file, tbc_pch.h too, during the build, after Ninja has decided the
          precompiled header is up to date, so every generated file then failed with "tbc_pch.h has been modified
          since the precompiled header was built". The disc it was built for is kept beside it (DISC_MARKER)."""
        build = self.build_dir()
        reason = None
        try:
            text = (build / "CMakeCache.txt").read_text(errors="replace")
        except OSError:
            text = ""
        m = re.search(r"(?m)^CMAKE_HOME_DIRECTORY:[A-Z]*=(.*)$", text)
        if m:
            home = os.path.normcase(os.path.normpath(m.group(1).strip()))
            try:
                here = self.project.resolve()
            except OSError:
                here = self.project
            if home not in (os.path.normcase(os.path.normpath(str(here))),
                            os.path.normcase(os.path.normpath(str(self.project)))):
                reason = f"was set up for {m.group(1).strip()} (a copied or moved install)"
        media_id = getattr(self, "media_id", None)
        try:
            built_for = (build / DISC_MARKER).read_text(encoding="utf-8").strip()
        except OSError:
            built_for = None
        if reason is None and media_id and (built_for or text) and \
                (built_for != media_id if built_for else getattr(self, "disc_changed", False)):
            reason = f"was built for another disc ({built_for or 'the one installed before'})"
        if reason:
            self.log(f"The build folder {reason}: setting it up again from scratch.")
            shutil.rmtree(build, ignore_errors=True)
        if media_id:
            try:
                build.mkdir(parents=True, exist_ok=True)
                (build / DISC_MARKER).write_text(media_id + "\n", encoding="utf-8")
            except OSError:
                pass

    def fresh_flag(self, cxx) -> str:
        """--fresh only when the build folder was configured with another compiler: its cache would keep that one.
        Otherwise the build is incremental, so an update recompiles only what it changed (until 0.3.9 every update
        rebuilt everything: GitHub issue 24)."""
        cached = self.cached_compiler()
        if cached and cxx and os.path.normcase(os.path.normpath(cached)) != os.path.normcase(os.path.normpath(cxx)):
            self.log(f"The build folder was set up with another compiler ({cached}): configuring it from scratch.")
            return "--fresh "
        return ""

    def codegen_first(self, configure, command: str):
        """The code generation, needed here only for the first build: the project adds the generated sources to the
        build only if generated/default/sources.cmake exists. It runs as the build's own tbc_codegen target, after a
        first configure: that configure picks the disc's edition (cmake/edition.cmake: the Russian disc is another
        build of the game) and the manifest codegen runs on (for another edition a copy with its addresses), as in
        007's installer. After that the build runs it itself (generated/rexglue.cmake) when its inputs changed:
        running it here too did it twice (about 6 minutes each on a 4-thread CPU: GitHub issue 24)."""
        before = self.sources_digest()
        if before is None:
            configure()
            self.status(tr("Recompiling the game code (a few minutes, the bar won't move much)..."))
            self.run_logged(command)
            if self.sources_digest() is None:
                raise InstallError(tr("Code generation finished but produced no sources. Click \"Open log\" for "
                                      "details."))
        else:
            self.log("Generated code already present: the build updates it if needed.")
        return before

    def build_and_retry(self, before, configure, build):
        """Build; if the build's own code generation changed the list of generated files (an update can), configure
        again so CMake sees the new list, and build again."""
        try:
            build()
        except InstallError:
            if before is None or self.sources_digest() == before:
                raise
            self.log("The generated file list changed during the build: configuring again.")
            configure()
            build()
            return
        if before is not None and self.sources_digest() != before:
            self.log("The generated file list changed during the build: configuring again.")
            configure()
            build()

    def build(self, vcvars: Path, sdk: Path):
        prefix = str(sdk).replace("\\", "/")
        # Visual Studio's own Clang (the "C++ Clang tools" component the installer requires),
        # named explicitly: the preset says just "clang", and another Clang earlier on PATH (one
        # seen: a clang 22 from another recompilation tool) fails on the SDK's headers with VS's
        # library ("explicit specialization of undeclared template struct
        # 'clock_time_conversion'"). Its folder goes first on PATH for the linker too.
        llvm = vcvars.parents[2] / "Tools" / "Llvm" / "x64" / "bin"
        compilers = ""
        cxx = None
        path_first = []
        if (llvm / "clang++.exe").exists():
            fwd = str(llvm).replace("\\", "/")
            compilers = f'-DCMAKE_C_COMPILER="{fwd}/clang.exe" -DCMAKE_CXX_COMPILER="{fwd}/clang++.exe" '
            cxx = f"{fwd}/clang++.exe"
            path_first = [str(llvm)]
            self.log(f"Using Clang: {llvm}")
        # CMake and Ninja, found here: Visual Studio's "C++ CMake tools" first, then a CMake on PATH
        # or installed on its own. The build used to find cmake only through a PATH that the
        # Clang `set "PATH=...;%PATH%"` had reset to the one from before vcvars64.bat ran, so it
        # worked only while a CMake was on the system PATH anyway (run_logged now sets PATH).
        vs = vcvars.parents[3]
        cmake_dirs = [vs / "Common7" / "IDE" / "CommonExtensions" / "Microsoft" / "CMake" / "CMake" / "bin"]
        on_path = shutil.which("cmake")
        if on_path:
            cmake_dirs.append(Path(on_path).parent)
        cmake_dirs.append(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "CMake" / "bin")
        cmake_dir = next((d for d in cmake_dirs if (d / "cmake.exe").exists()), None)
        if not cmake_dir:
            raise InstallError(tr("CMake wasn't found. Open the Visual Studio Installer, click Modify on your Visual "
                                  "Studio, tick \"C++ CMake tools for Windows\" and install, then try again."))
        self.log(f"Using CMake: {cmake_dir}")
        tool_dirs = [str(cmake_dir)]
        ninja_dir = vs / "Common7" / "IDE" / "CommonExtensions" / "Microsoft" / "CMake" / "Ninja"
        if (ninja_dir / "ninja.exe").exists():
            tool_dirs.append(str(ninja_dir))
            self.log(f"Using Ninja: {ninja_dir}")
        self.path_first = path_first + tool_dirs  # Clang first, then CMake and Ninja (run_logged)
        base = f'call "{vcvars}" >nul && cd /d "{self.project}" && '
        rexglue = sdk_codegen(sdk)
        if not rexglue:
            raise InstallError(tr("The ReXGlue SDK is missing bin\\rexglue.exe."))
        self.ui.put(("progress", 0.49))
        self.clear_old_build()
        fresh = self.fresh_flag(cxx)

        def configure():
            # Always (re)configure, so a build configured before codegen picks up the sources. rexglue_DIR too: a
            # build folder configured earlier keeps its SDK location in its cache, which wins over
            # CMAKE_PREFIX_PATH, so a changed SDK would otherwise be ignored. --fresh (another compiler) only the
            # first time: later configures keep the cache.
            nonlocal fresh
            self.status(tr("Configuring the build..."))
            self.run_logged(base + f'cmake {fresh}--preset {PRESET} {compilers}-DCMAKE_PREFIX_PATH="{prefix}" '
                                   f'-Drexglue_DIR="{prefix}/lib/cmake/rexglue"')
            fresh = ""

        def build():
            self.status(tr("Building the game (compiling: this takes a while)..."))
            prog = self.stage(0.56, 0.98)

            def p(frac):
                prog(frac)
                self.status(tr("Building the game... {percent}%", percent=f"{frac * 100:.0f}"))
            self.run_logged(base + f'cmake --build out\\build\\{PRESET}', p)
        before = self.codegen_first(configure, base + f'cmake --build out\\build\\{PRESET} --target tbc_codegen')
        self.ui.put(("progress", 0.55))
        configure()  # (again, after a first codegen: now with the generated sources)
        self.build_and_retry(before, configure, build)
        if not self.exe.exists():
            raise InstallError(tr("The build finished but tbc.exe wasn't produced. Click \"Open log\" for details."))
        self.copy_plugins_and_licences(sdk)

    def copy_plugins_and_licences(self, sdk: Path):
        # The graphics plugin: Skullburglar's native Vulkan renderer, the only one the launcher starts
        # (ReXGlue's Xenos, the Direct3D 12 renderer, was the fallback until 0.3.6). The game's build
        # copies it from the SDK; this catches a build that didn't.
        name = "rexgpu-nativerd.dll" if IS_WINDOWS else "librexgpu-nativerd.so"
        plugin = self.exe.parent / name
        if not plugin.exists():
            for cand in sdk.rglob(name):
                shutil.copy2(cand, plugin)
                self.log(f"Copied graphics plugin from {cand}")
                break
        if not plugin.exists():
            self.log("The native renderer isn't in this SDK: the game can't start without it. Reinstall to get it.")
        # Third-party licences (Skullburglar's for the native renderer, among others).
        lic = payload_dir() / "licenses"
        if lic.is_dir():
            dest = self.root / "licenses"
            dest.mkdir(parents=True, exist_ok=True)
            for f in lic.glob("*.txt"):
                shutil.copy2(f, dest / f.name)

    # Linux ---------------------------------------------------------------
    def ensure_container(self):
        """Podman or Docker, and the build image pulled. Returns (engine path, engine name)."""
        self.status(tr("Looking for Podman or Docker (the build runs in a container)..."))
        engine = container_engine()
        if not engine:
            distro = linux_distro()
            command = {
                "debian": "sudo apt install podman",
                "fedora": "sudo dnf install podman",
                "arch": "sudo pacman -S podman",
                "suse": "sudo zypper install podman",
            }.get(distro, "")
            if distro == "steamos":
                raise InstallError(tr("Podman wasn't found. SteamOS 3.5 and newer include it: update SteamOS "
                                      "(Settings, System), then run the installer again."))
            raise InstallError(tr("The game is built in a container, and neither Podman nor Docker was found.\n"
                                  "Install Podman with your package manager{command}, then run the installer again.",
                                  command=f" ({command})" if command else ""))
        exe, name = engine
        self.log(f"Container engine: {exe}")
        self.status(tr("Downloading the build container (about 2 GB, first install only)..."))
        self.run_logged(f"{shlex.quote(exe)} pull {shlex.quote(LINUX_BUILD_IMAGE)}")
        return engine

    def container_command(self, engine, command: str) -> str:
        """`command` (a shell command) in the build container, with the install folder mounted at the same path,
        run as this user so the files it makes are ours."""
        exe, name = engine
        root = str(self.root.resolve())
        args = [exe, "run", "--rm", "-v", f"{root}:{root}", "-w", str(self.project.resolve()),
                "-e", "HOME=/tmp", "--security-opt", "label=disable"]
        if name == "podman":
            args += ["--userns=keep-id"]
        else:
            args += ["--user", f"{os.getuid()}:{os.getgid()}"]
        args += [LINUX_BUILD_IMAGE, "bash", "-c", command]
        return " ".join(shlex.quote(a) for a in args)

    def build_linux(self, engine, sdk: Path):
        prefix = str(sdk.resolve())
        rexglue = sdk_codegen(sdk)
        if not rexglue:
            raise InstallError(tr("The ReXGlue SDK is missing bin\\rexglue.exe."))
        q = shlex.quote
        self.ui.put(("progress", 0.49))
        self.clear_old_build()  # the project is mounted at its own path, so the cache's is comparable
        # The cache records the compiler as the path CMake found for "clang++" in the image.
        cached = self.cached_compiler()
        fresh = "--fresh " if cached and Path(cached).name not in ("clang++",) else ""
        if fresh:
            self.log(f"The build folder was set up with another compiler ({cached}): configuring it from scratch.")

        def configure():
            # The image's clang / clang++ wrappers (gcc-14's C++ headers, libstdc++ linked statically, lld), as the
            # SDK bundle was built with; the preset names clang-20, which the image doesn't have. --fresh only the
            # first time.
            nonlocal fresh
            self.status(tr("Configuring the build..."))
            self.run_logged(self.container_command(
                engine, f"cmake {fresh}--preset {PRESET} -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ "
                        f"-DCMAKE_PREFIX_PATH={q(prefix)} -Drexglue_DIR={q(prefix + '/lib/cmake/rexglue')}"))
            fresh = ""

        def build():
            self.status(tr("Building the game (compiling: this takes a while)..."))
            prog = self.stage(0.56, 0.98)

            def p(frac):
                prog(frac)
                self.status(tr("Building the game... {percent}%", percent=f"{frac * 100:.0f}"))
            self.run_logged(self.container_command(engine, f"cmake --build out/build/{PRESET}"), p)
        before = self.codegen_first(configure, self.container_command(
            engine, f"cmake --build out/build/{PRESET} --target tbc_codegen"))
        self.ui.put(("progress", 0.55))
        configure()  # (again, after a first codegen: now with the generated sources)
        self.build_and_retry(before, configure, build)
        if not self.exe.exists():
            raise InstallError(tr("The build finished but tbc.exe wasn't produced. Click \"Open log\" for details."))
        # Shared libraries the game loads from beside itself ($ORIGIN): the build copies them; this catches one
        # that didn't.
        for lib in (sdk / "lib").glob("librexruntime*.so*"):
            if not (self.exe.parent / lib.name).exists():
                shutil.copy2(lib, self.exe.parent / lib.name)
                self.log(f"Copied {lib.name} from the SDK")
        self.copy_plugins_and_licences(sdk)

    def make_launchers_linux(self):
        sh = self.root / "Play.sh"
        q = shlex.quote
        sh.write_text("#!/bin/sh\n"
                      f"cd {q(str(self.exe.parent))} && exec {q(str(self.exe))} --game_data_root {q(str(self.game))} "
                      f"--gpu_plugin {default_plugin(self.exe)} --log_file {q(str(self.root / 'game.log'))} \"$@\"\n",
                      encoding="utf-8")
        sh.chmod(0o755)
        icon = self.root / "icon.png"
        for name in ("icon.png", "icon.ico"):
            if (resource_dir() / name).exists():
                icon = self.root / name
                shutil.copy2(resource_dir() / name, icon)
                break
        info = {"root": str(self.root), "exe": str(self.exe), "game": str(self.game)}
        LAUNCHER_HOME.mkdir(parents=True, exist_ok=True)
        (LAUNCHER_HOME / "launcher.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        # The packaged launcher keeps a copy next to the game, and the menu entry starts it (settings are applied
        # every time); run from source, the entry starts the game directly.
        target = sh
        if getattr(sys, "frozen", False):
            launcher = self.root / LAUNCHER_EXE_NAME
            try:
                if Path(sys.executable).resolve() != launcher.resolve():
                    shutil.copy2(sys.executable, launcher)
                launcher.chmod(0o755)
                target = launcher
            except OSError as e:
                self.log(f"Couldn't copy the launcher next to the game: {e}")
        entry = ("[Desktop Entry]\nType=Application\n"
                 f"Name={APP_NAME}\n"
                 "Comment=Xbox 360 recompilation (built from your own disc)\n"
                 f"Exec={q(str(target))}\n"
                 f"Path={self.root}\n"
                 + (f"Icon={icon}\n" if icon.exists() else "")
                 + "Terminal=false\nCategories=Game;ActionGame;\n")
        apps = data_home() / "applications"
        for folder in (apps, desktop_dir()):
            try:
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / "bourne-conspiracy.desktop"
                path.write_text(entry, encoding="utf-8")
                path.chmod(0o755)
            except OSError as e:
                self.log(f"Couldn't write {folder}/bourne-conspiracy.desktop: {e}")
        self.log("Menu entry and desktop shortcut created.")

    def make_launchers(self):
        bat = self.root / "Play.bat"
        bat.write_text(
            "@echo off\r\n"
            f'start "" /d "{self.exe.parent}" "{self.exe}" --game_data_root "{self.game}" '
            f'--gpu_plugin {default_plugin(self.exe)} --log_file "{self.root / "game.log"}"\r\n', encoding="utf-8")
        icon = self.root / "icon.ico"
        src_icon = resource_dir() / "icon.ico"
        if src_icon.exists():
            shutil.copy2(src_icon, icon)
        # Remember the install so the launcher can find it.
        info = {"root": str(self.root), "exe": str(self.exe), "game": str(self.game)}
        LAUNCHER_HOME.mkdir(parents=True, exist_ok=True)
        (LAUNCHER_HOME / "launcher.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        # When running as the packaged launcher, keep a copy next to the game and point the shortcut at it,
        # so settings are applied every time. Otherwise the shortcut starts the game directly.
        target, args, wd = self.exe, f'--game_data_root "{self.game}" --gpu_plugin {default_plugin(self.exe)}', self.exe.parent
        if getattr(sys, "frozen", False):
            launcher = self.root / f"{LAUNCHER_EXE_NAME}.exe"
            try:
                if Path(sys.executable).resolve() != launcher.resolve():
                    shutil.copy2(sys.executable, launcher)
                target, args, wd = launcher, "", self.root
            except OSError as e:
                self.log(f"Couldn't copy the launcher next to the game: {e}")
        # The desktop Windows shows (desktop_dir: OneDrive can move it), and checked afterwards: PowerShell can
        # report success without writing the file.
        lnk = shortcut_path()
        if write_shortcut(lnk, target, args, wd, icon if icon.exists() else None):
            self.log(f"Desktop shortcut created: {lnk}")
        else:
            self.log(f"Couldn't create the desktop shortcut ({lnk}).")

    def run(self):
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            kind = "Game folder" if game_folder(self.iso) is not None else "ISO"
            self.log(f"--- Install started. {kind}: {self.iso}  Location: {self.root}")
            self.log(f"PC: {hardware_summary()}")
            self.check_space()
            self.extract_game()
            if IS_WINDOWS:
                tools = self.ensure_vs()
            else:
                tools = self.ensure_container()
            self.ui.put(("progress", 0.40))
            sdk = self.ensure_sdk()
            self.setup_project()
            self.ui.put(("progress", 0.48))
            if IS_WINDOWS:
                self.build(tools, sdk)
                self.make_launchers()
            else:
                self.build_linux(tools, sdk)
                self.make_launchers_linux()
            self.ui.put(("progress", 1.0))
            self.log("--- Install finished.")
            self.ui.put(("done", str(self.exe), str(self.game)))
        except InstallError as e:
            self.log("ERROR: " + str(e))
            self.ui.put(("error", str(e)))
        except Exception as e:  # unexpected: keep the traceback in the log
            self.log("UNEXPECTED ERROR:\n" + traceback.format_exc())
            self.ui.put(("error", tr("Something unexpected went wrong: {error}\nClick \"Open log\" for details.",
                                     error=e)))


# --------------------------------------------------------------------------
# UI
# --------------------------------------------------------------------------

# Colours, from the "Revived" key art: near-black navy, amber (the title, the left half) and electric blue (the right
# half). Amber is light, so text on it is dark (ON_ACCENT). The launcher uses the same palette.
BG, FG, DIM, ACCENT, FIELD = "#0b0f16", "#eef2f6", "#93a1b3", "#f0a00a", "#ffffff"
ACCENT_HOVER, ON_ACCENT = "#ffb52e", "#0b0f16"
FOCUS = "#1ea7e8"         # the key art's electric blue: keyboard focus outlines, links
PANEL = "#131a25"         # the panels on the window
UNLIT = "#1b2431"         # an unlit button's face, entry fields
UNLIT_HOVER = "#253042"
EDGE = "#33415a"          # borders, a disabled section's text
TROUGH = "#1b2431"        # the progress bar's trough
LOG_BG, LOG_FG = "#070a0f", "#93a1b3"  # the install log
WARN = "#ff7a4d"          # problems and warnings: an ember orange that reads on navy


LAUNCHER_HOME = DEFAULT_DIR.parent / "BourneConspiracyPC"


def start_game(args, cwd, extra_env=None):
    """Start the game fully separate from this (PyInstaller one-file) program.

    A one-file exe unpacks itself into a temporary _MEI folder and points the Windows DLL
    search path and a few environment variables at it. Child processes inherit those, so
    the game could load DLLs from that folder and keep it locked; when the launcher then
    closed, Windows showed "Failed to remove temporary directory". Clear all of that first.
    """
    env = host_env(extra_env)
    mei = getattr(sys, "_MEIPASS", None)
    if mei:
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        for k in ("TCL_LIBRARY", "TK_LIBRARY", "_MEIPASS2", "_PYI_APPLICATION_HOME_DIR",
                  "_PYI_ARCHIVE_FILE", "_PYI_PARENT_PROCESS_LEVEL", "_PYI_SPLASH_IPC"):
            env.pop(k, None)
        env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep)
                                      if p and not p.lower().startswith(mei.lower()))
    flags = 0
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        except Exception:
            pass
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    return subprocess.Popen(args, cwd=str(cwd), env=env, creationflags=flags, close_fds=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=not IS_WINDOWS)


def default_plugin(exe) -> str:
    """The graphics plugin the game starts with: always the native renderer (Xenos isn't offered since 0.3.7)."""
    return "native"


def install_info_path() -> Path:
    """Where the launcher remembers the install (always in %LOCALAPPDATA%)."""
    return LAUNCHER_HOME / "launcher.json"


def setup_style(widget):
    style = ttk.Style(widget)
    style.theme_use("clam")
    style.configure("Bar.Horizontal.TProgressbar", troughcolor=TROUGH, background=ACCENT,
                    bordercolor=BG, lightcolor=ACCENT, darkcolor=ACCENT)


# The install screen's widgets, as 007's installer (its numbered-step screen, 4 Dec), in this port's colours.

def toggle_group(parent, bg, labels, current, choose):
    """A horizontal option selector (user, 6 Dec; a toggle button group until then): one bar with the current option
    in the middle and arrows either side, wrapping round at the ends. Click an arrow, click the option for the next
    one, or Left/Right when it has focus. choose(i) picks one. A single option shows without
    arrows."""
    holder = tk.Frame(parent, bg=EDGE, padx=1, pady=1, highlightthickness=1, highlightbackground=bg,
                      highlightcolor=FOCUS, takefocus=1)
    bar = tk.Frame(holder, bg=UNLIT)
    bar.pack(fill="both", expand=True)
    bar.columnconfigure(1, weight=1)
    arrows = [tk.Label(bar, text=t, font=("Segoe UI", 12, "bold"), width=2, bg=UNLIT, fg=DIM, cursor="hand2")
              for t in ("\u2039", "\u203a")]
    value = tk.Label(bar, text="", font=("Segoe UI", 10, "bold"), bg=UNLIT, fg=FG, pady=4, cursor="hand2")
    arrows[0].grid(row=0, column=0, sticky="ns")
    value.grid(row=0, column=1, sticky="nsew")
    arrows[1].grid(row=0, column=2, sticky="ns")
    if len(labels) < 2:
        for arrow in arrows:
            arrow.grid_remove()

    def draw():
        i = current()
        value.config(text=labels[i] if 0 <= i < len(labels) else "")

    def step(delta):
        if len(labels) > 1:
            choose((max(0, current()) + delta) % len(labels))
            draw()
        holder.focus_set()
        return "break"

    def hover(widget, entering):
        widget.config(fg=ACCENT if entering else (DIM if widget in arrows else FG))

    for widget, delta in ((arrows[0], -1), (arrows[1], 1), (value, 1)):
        widget.bind("<Button-1>", lambda _, d=delta: step(d))
        widget.bind("<Enter>", lambda _, w=widget: hover(w, True))
        widget.bind("<Leave>", lambda _, w=widget: hover(w, False))
    holder.bind("<Left>", lambda _: step(-1))
    holder.bind("<Right>", lambda _: step(1))
    holder.bind("<space>", lambda _: step(1))
    draw()
    holder.redraw = draw
    return holder


def flat_button(parent, bg, text, cmd):
    """A plain button: a dark face, a thin border, a blue focus outline."""
    holder = tk.Frame(parent, bg=EDGE, padx=1, pady=1, highlightthickness=1, highlightbackground=bg,
                      highlightcolor=FOCUS, takefocus=1)
    face = tk.Label(holder, text=text, font=("Segoe UI", 9), bg=UNLIT, fg=FG, padx=12, pady=3, cursor="hand2")
    face.pack(fill="x")
    face.bind("<Enter>", lambda _: face.config(bg=UNLIT_HOVER))
    face.bind("<Leave>", lambda _: face.config(bg=UNLIT))
    face.bind("<ButtonRelease-1>", lambda _: (cmd(), "break")[1])
    for key in ("<space>", "<Return>"):
        holder.bind(key, lambda _: (cmd(), "break")[1])
    return holder


def short_path(path: str, width=70) -> str:
    """A path shortened in the middle to about width characters (Tk labels can't do it themselves)."""
    return path if len(path) <= width else path[:width // 2 - 1] + "…" + path[-(width // 2 - 1):]


class Section(tk.Frame):
    """One section of the install screen's accordion: a header row (chevron, number and name, a tick when done,
    a short summary on the right while closed) and a body shown while it's open. Clicking the header opens it."""

    def __init__(self, parent, number, title, on_open):
        super().__init__(parent, bg=PANEL)
        self.number, self.title, self.on_open = number, title, on_open
        self.is_open, self.enabled, self.done, self.summary = False, True, False, ""
        self.head = tk.Frame(self, bg=PANEL, cursor="hand2")
        self.head.pack(fill="x", pady=(11, 11))
        self.chev = tk.Label(self.head, font=("Segoe UI", 10), bg=PANEL, fg=ACCENT, width=2, anchor="w")
        self.chev.pack(side="left")
        self.name = tk.Label(self.head, font=("Segoe UI", 11, "bold"), bg=PANEL)
        self.name.pack(side="left")
        self.tick = tk.Label(self.head, font=("Segoe UI", 10), bg=PANEL, fg=ACCENT)
        self.tick.pack(side="left", padx=(8, 0))
        self.sum = tk.Label(self.head, font=("Segoe UI", 9), bg=PANEL, fg=DIM, anchor="e")
        self.sum.pack(side="right", fill="x", expand=True)
        for w in (self.head, self.chev, self.name, self.tick, self.sum):
            w.bind("<Button-1>", lambda _: self.enabled and not self.is_open and self.on_open(self))
        self.body = tk.Frame(self, bg=PANEL)
        self.draw()

    def draw(self):
        self.chev.config(text="▾" if self.is_open else "▸", fg=ACCENT if self.enabled else EDGE)
        self.name.config(text=f"{self.number} {self.title}", fg=FG if self.enabled else EDGE)
        self.tick.config(text="✓" if self.done else "")
        self.sum.config(text="" if self.is_open else self.summary)
        self.head.config(cursor="hand2" if self.enabled and not self.is_open else "")

    def set(self, is_open=None, enabled=None, done=None, summary=None):
        if is_open is not None and is_open != self.is_open:
            self.is_open = is_open
            if is_open:
                self.body.pack(fill="x", padx=(22, 0), pady=(0, 12))
            else:
                self.body.pack_forget()
        if enabled is not None:
            self.enabled = enabled
        if done is not None:
            self.done = done
        if summary is not None:
            self.summary = summary
        self.draw()


def windows_game_language():
    """Windows' display language as one of the game's languages on any disc (SUPPORTED_DISCS), or None when no disc
    has it (on Linux, the desktop's language from LANG). Whether the chosen disc has it is checked once it's read."""
    if IS_WINDOWS:
        try:
            primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        except (AttributeError, OSError):
            return None
        return {0x09: "English", 0x07: "German", 0x0C: "French", 0x0A: "Spanish", 0x10: "Italian",
                0x19: "Russian"}.get(primary)
    code = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "")[:2]
    return {"en": "English", "de": "German", "fr": "French", "es": "Spanish", "it": "Italian",
            "ru": "Russian"}.get(code)


class InstallView(tk.Frame):
    """The install screen, laid out as 007's installer: one screen, an accordion of three sections, one open at a
    time: 1 Game disc, 2 Install location, 3 Install. First start: only the disc is open (the others greyed until
    The Bourne Conspiracy's disc is read); then the install location, then Install. While installing, Install stays
    open with its log, the others locked. on_installed(exe, game, root) is called after a successful install; the
    game's language is then in self.game_language.

    Languages (user, 6 Dec): the screen is in Windows' language (the caller sets it; English when the launcher doesn't
    have it). Once the disc is read, step 1 shows its languages (SUPPORTED_DISCS) in a toggle button group, Windows'
    language picked to start with when the disc has it (else the launcher's setting on a reinstall, else the first);
    the game and the launcher are then in the one picked. Next moves on."""

    def __init__(self, master, on_installed=None, on_back=None, default_dir=None, iso="", game_language=None):
        super().__init__(master, bg=BG)
        self.on_installed, self.on_back = on_installed, on_back
        self.windows_language = windows_game_language()
        self.given_language = game_language  # the launcher's setting on a reinstall
        self.game_language = None  # set once the disc is read: its languages decide
        self.q = queue.Queue()
        self.worker = None
        self.exe = self.game = None
        self.disc = None
        self._check_after = None
        self.installing = False
        self.location_problems = []

        pad = dict(padx=28)
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", pady=(22, 0), **pad)
        tk.Label(head, text=APP_NAME.upper(), font=("Segoe UI", 26, "bold"), fg=ACCENT, bg=BG).pack(side="left")
        tk.Label(self, text=tr("Your disc. One installer. Ready to play."), font=("Segoe UI", 12),
                 fg=DIM, bg=BG).pack(anchor="w", **pad)

        self.iso_var = tk.StringVar(value=iso)
        self.dir_var = tk.StringVar(value=str(default_dir or DEFAULT_DIR))
        self.mode = "folder" if iso and Path(iso.strip('" ')).is_dir() else "iso"

        self.panel = tk.Frame(self, bg=PANEL, padx=18, pady=4)
        self.panel.pack(fill="x", pady=(14, 0), **pad)
        self.s_disc = Section(self.panel, 1, tr("Game disc"), self.open_section)
        self.s_dir = Section(self.panel, 2, tr("Install location"), self.open_section)
        self.s_inst = Section(self.panel, 3, tr("Install"), self.open_section)
        self.sections = [self.s_disc, self.s_dir, self.s_inst]
        for i, sec in enumerate(self.sections):
            sec.pack(fill="x")
            if i < len(self.sections) - 1:
                tk.Frame(self.panel, bg=UNLIT, height=1).pack(fill="x")
        self._build_disc(self.s_disc.body)
        self._build_dir(self.s_dir.body)
        self._build_install(self.s_inst.body)

        btns = tk.Frame(self, bg=BG)
        btns.pack(side="bottom", fill="x", pady=20, **pad)
        self.go_btn = tk.Button(btns, text=tr("Install"), command=self.start, font=("Segoe UI", 13, "bold"),
                                bg=ACCENT, fg=ON_ACCENT, activebackground=ACCENT_HOVER, activeforeground=ON_ACCENT,
                                disabledforeground=DIM, bd=0, padx=22, pady=8, cursor="hand2")
        # Back on the left; Open log and Install on the right, Install last.
        self.go_btn.pack(side="right")
        tk.Button(btns, text=tr("Open log"), command=self.open_log, font=("Segoe UI", 12), bd=0, padx=16, pady=8,
                  bg=UNLIT, fg=FG, activebackground=UNLIT_HOVER, activeforeground=FG, cursor="hand2"
                  ).pack(side="right", padx=10)
        if on_back:
            self.back_btn = tk.Button(btns, text=tr("Back"), command=on_back, font=("Segoe UI", 11), bd=0,
                                      padx=14, pady=6, bg=UNLIT, fg=FG, activebackground=UNLIT_HOVER,
                                      activeforeground=FG, disabledforeground=EDGE, cursor="hand2")
            self.back_btn.pack(side="left")

        self.iso_var.trace_add("write", lambda *_: self._disc_changed())
        self._dir_after = None
        self.dir_var.trace_add("write", lambda *_: self._dir_changed())
        self.check_location()
        self.update_sections()
        self.after(100, self.poll)
        if self.iso_var.get():
            self.after(50, self.read_disc)

    # sections -------------------------------------------------------------
    def _build_disc(self, body):
        self.disc_prompt = tk.Label(body, font=("Segoe UI", 9), fg=DIM, bg=PANEL, anchor="w", justify="left")
        self.disc_prompt.pack(fill="x")
        self.mode_group = toggle_group(body, PANEL, [tr("Disc image (.iso)"), tr("Extracted folder")],
                                       lambda: 0 if self.mode == "iso" else 1, self._mode_picked)
        self.mode_group.pack(fill="x", pady=(8, 8))
        row = tk.Frame(body, bg=PANEL)
        row.pack(fill="x")
        left = tk.Frame(row, bg=PANEL)
        left.pack(side="left", fill="x", expand=True)
        self.path_label = tk.Label(left, font=("Segoe UI", 10), fg=FG, bg=PANEL, anchor="w")
        self.path_label.pack(fill="x")
        self.disc_label = tk.Label(left, font=("Segoe UI", 9), fg=DIM, bg=PANEL, anchor="w", justify="left",
                                   wraplength=560)
        self.disc_label.pack(fill="x", pady=(2, 0))
        self.choose_btn = flat_button(row, PANEL, "", self.pick_source)
        self.choose_btn.pack(side="right", anchor="n", padx=(18, 0))
        self.choice_row = tk.Frame(body, bg=PANEL)  # the game's language and Next, once the disc is read
        self.choice_row.pack(fill="x", pady=(8, 0))
        self._draw_disc()

    def _build_dir(self, body):
        row = tk.Frame(body, bg=PANEL)
        row.pack(fill="x")
        # The path can be typed, or picked with Change...; checked as it's typed (check_location).
        self.dir_entry = tk.Entry(row, textvariable=self.dir_var, font=("Segoe UI", 10), fg=FG, bg=UNLIT,
                                  insertbackground=FG, disabledbackground=PANEL, disabledforeground=DIM, relief="flat",
                                  bd=4, highlightthickness=1, highlightbackground=EDGE, highlightcolor=FOCUS)
        self.dir_entry.pack(side="left", fill="x", expand=True)
        flat_button(row, PANEL, tr("Change..."), self.pick_dir).pack(side="right", padx=(18, 0))
        self.checks_label = tk.Label(body, font=("Segoe UI", 9), fg=DIM, bg=PANEL, anchor="w", justify="left",
                                     wraplength=600)
        self.checks_label.pack(fill="x", pady=(6, 0))
        self.dir_next = flat_button(body, PANEL, tr("Next"), lambda: self._next(self.s_inst))
        self.dir_next.pack(anchor="e", pady=(8, 0))

    def _build_install(self, body):
        if IS_WINDOWS:
            note = tr("The installer reads your ISO and builds the game on this PC. If this PC doesn't "
                      "have Microsoft's C++ build tools yet, it downloads and installs them first "
                      "(Visual Studio Build Tools, several GB; Windows asks for administrator "
                      "permission), so the first install can take a while.")
        else:
            note = tr("The installer reads your ISO and builds the game on this PC, inside a container (Podman or "
                      "Docker), so nothing else needs installing. The first install downloads the build container "
                      "(about 2 GB) and can take a while. The Linux version is an experimental beta.")
        self.install_note = tk.Label(body, text=note, font=("Segoe UI", 9), fg=DIM, bg=PANEL, wraplength=640,
                                     justify="left", anchor="w")
        self.install_note.pack(fill="x")
        self.status_var = tk.StringVar(value=tr("Ready: click Install."))
        tk.Label(body, textvariable=self.status_var, font=("Segoe UI", 11, "bold"), fg=FG, bg=PANEL,
                 wraplength=640, justify="left", anchor="w").pack(fill="x", pady=(10, 6))
        self.bar = ttk.Progressbar(body, style="Bar.Horizontal.TProgressbar", maximum=1.0)
        self.bar.pack(fill="x")
        self.details_open = False
        self.det_btn = tk.Label(body, text=tr("+ Installation details"), font=("Segoe UI", 9), fg=FOCUS,
                                bg=PANEL, cursor="hand2", anchor="w")
        self.det_btn.pack(fill="x", pady=(8, 0))
        self.det_btn.bind("<Button-1>", lambda _: self.toggle_details())
        self.details = tk.Text(body, height=16, bg=LOG_BG, fg=LOG_FG, font=("Consolas", 9), bd=0,
                               wrap="none", state="disabled")

    def open_section(self, section):
        for sec in self.sections:
            sec.set(is_open=sec is section)

    def update_sections(self, show=None):
        """Enables and ticks the sections from the disc and the location, and opens `show` if given. After the disc
        is read step 1 stays open for the game's language; Next (or a step's header) moves on (user, 5 Dec). Install
        opens while installing."""
        disc_ok = self.disc is not None and self.game_language in self.disc.languages  # the disc read, its language known
        dir_ok = not self.location_problems
        self.s_disc.set(enabled=not self.installing, done=disc_ok,
                        summary=f"{tr(self.disc.name)} · {tr('Media ID {id}', id=self.disc.media_id)} · "
                                f"{self._language_name(self.game_language)}" if disc_ok else "")
        self.s_dir.set(enabled=disc_ok and not self.installing, done=disc_ok and dir_ok,
                       summary=("" if dir_ok else "✗ ") + short_path(self.dir_var.get(), 60))
        self.s_inst.set(enabled=disc_ok, done=False)
        if hasattr(self, "dir_entry"):
            self.dir_entry.config(state="disabled" if self.installing else "normal")
        if not disc_ok:
            self.open_section(self.s_disc)
        elif self.installing:
            self.open_section(self.s_inst)
        elif show is not None:
            self.open_section(show)
        elif not any(sec.is_open for sec in self.sections):
            self.open_section(self.s_inst)
        ready = disc_ok and dir_ok and not self.installing
        if not self.exe:
            self.go_btn.config(state="normal" if ready else "disabled", bg=ACCENT if ready else UNLIT,
                               cursor="hand2" if ready else "")

    def _next(self, section):
        if not self.installing:
            self.update_sections(show=section)

    @staticmethod
    def _language_name(name):
        import launcher_text
        return launcher_text.NATIVE_NAMES[launcher_text.GAME_LANGUAGE_CODE[name]]

    # the disc -------------------------------------------------------------
    def _draw_disc(self):
        first = not self.iso_var.get()
        self.disc_prompt.config(text=tr("Choose your game disc image or folder") if first else
                                tr("Is your game a disc image or a folder you extracted it into?"))
        path = self.iso_var.get().strip('" ')
        self.path_label.config(text=short_path(path) if path else tr("No disc chosen yet"),
                               fg=FG if path else DIM)
        self.choose_btn.winfo_children()[0].config(
            text=tr("Choose ISO...") if self.mode == "iso" else tr("Choose folder..."))
        self.mode_group.redraw()

    def _mode_picked(self, i):
        mode = "iso" if i == 0 else "folder"
        if mode != self.mode:
            self.mode = mode
            path = Path(self.iso_var.get().strip('" ')) if self.iso_var.get() else None
            if path and path.exists() and (path.is_dir()) != (mode == "folder"):
                self.iso_var.set("")  # a path of the other kind is cleared
            self._draw_disc()

    def pick_source(self):
        if self.installing:
            return
        if self.mode == "iso":
            p = filedialog.askopenfilename(title=tr("Choose your game disc image"),
                                           filetypes=[(tr("Disc images"), "*.iso"), (tr("All files"), "*.*")])
        else:
            p = filedialog.askdirectory(title=tr("Choose the folder you extracted the game into (it has default.xex)"))
        if p:
            self.iso_var.set(str(Path(p)))

    def _disc_changed(self):
        self.disc = None
        self.disc_label.config(text="", fg=DIM)
        for w in self.choice_row.winfo_children():
            w.destroy()
        self._draw_disc()
        self.update_sections()
        if self._check_after:
            self.after_cancel(self._check_after)
        self._check_after = self.after(400, self.read_disc)

    def read_disc(self):
        """Reads the chosen disc's default.xex: shows which disc it is and blocks another game's. An unexpected
        error is shown under the disc (and printed), not lost in Tk's callback handler."""
        self._check_after = None
        try:
            return self._read_disc()
        except Exception as e:  # noqa: BLE001 - shown to the user instead of vanishing
            traceback.print_exc()
            self.disc_label.config(fg=WARN, text=f"{type(e).__name__}: {e}")

    def _read_disc(self):
        text = self.iso_var.get().strip('" ')
        if not text:
            return
        path = Path(text)
        if not path.exists():
            return
        if path.is_dir() and game_folder(path) is None:
            self.disc_label.config(fg=WARN, text=tr("This folder has no default.xex. Choose the folder you extracted "
                                                    "the game disc into (it has default.xex and BourneGame), or your "
                                                    ".iso file."))
            return
        try:
            disc = read_disc(path)
        except (InstallError, OSError) as e:
            self.disc_label.config(fg=WARN, text=str(e))
            self.update_sections()
            return
        self.disc = disc
        for w in self.choice_row.winfo_children():
            w.destroy()
        # The disc's languages in a toggle button group (user, 6 Dec), always shown once the disc is read: Windows'
        # language picked to start with when the disc has it, else the launcher's setting on a reinstall, else the
        # first. A one-language disc (the Russian disc) shows its one. Step 1 stays open; Next moves on.
        languages = disc.languages
        windows = self.windows_language if self.windows_language in languages else None
        self.game_language = windows or (self.given_language if self.given_language in languages else languages[0])
        disc_line = tr("Disc: {game} (media ID {id})", game=f"{APP_NAME}, {tr(disc.name)}", id=disc.media_id)
        self.disc_label.config(fg=DIM, text=disc_line + "\n" + tr(
            "Pick the game's language. The game and the launcher will be in it."))
        names = [self._language_name(n) for n in languages]
        toggle_group(self.choice_row, PANEL, names,
                     lambda: languages.index(self.game_language) if self.game_language in languages else -1,
                     self._game_language_picked).pack(fill="x")
        flat_button(self.choice_row, PANEL, tr("Next"), lambda: self._next(self.s_dir)).pack(anchor="e", pady=(8, 0))
        self.update_sections(show=self.s_disc)

    def _game_language_picked(self, i):
        """The game's language picked under the disc: kept for the install (the launcher's Game language)."""
        if not self.installing and self.disc is not None:
            self.game_language = self.disc.languages[i]
            self.update_sections(show=self.s_disc)

    # the location ---------------------------------------------------------
    def _dir_changed(self):
        """The path changed (typed or picked): checked once typing pauses, so every key doesn't probe the drive."""
        if self._dir_after:
            self.after_cancel(self._dir_after)
        self._dir_after = self.after(300, self.check_location)

    def check_location(self):
        """The install location's checks, shown in section 2: the characters the build tools can't take and too
        little free space stop the install; inside another install and a long path are warnings (asked again at
        Install)."""
        self._dir_after = None
        text_path = self.dir_var.get().strip('" ')
        root = Path(text_path)
        lines, problems = [], []
        if not text_path or not root.is_absolute():
            # A typed path that isn't a full one (empty, or no drive): nothing else can be checked yet.
            text = tr("Type a full path, for example {example}", example=str(DEFAULT_DIR))
            self.location_problems = [text]
            self.checks_label.config(text="✗ " + text, fg=WARN)
            if hasattr(self, "s_inst"):
                self.update_sections()
            return
        bad = sorted(set(str(root)) & set("[]*?;#$%!&^`~'"))
        if bad or not str(root).isascii():
            text = tr("The path has characters the build tools can't handle: {characters}",
                      characters=" ".join(bad) if bad else tr("non-English letters"))
            problems.append(text)
            lines.append("✗ " + text)
        else:
            lines.append("✓ " + tr("No special characters in the path"))
        outer = enclosing_install(root)
        lines.append("! " + tr("Inside another install or build folder: {outer}", outer=outer) if outer else
                     "✓ " + tr("Not inside another install or build folder"))
        long_path = IS_WINDOWS and len(str(root)) + BUILD_PATH_EXTRA > MAX_BUILD_PATH
        lines.append("! " + tr("The path is long ({length} characters): the build may fail", length=len(str(root)))
                     if long_path else "✓ " + tr("Path short enough for the build"))
        probe = root
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        try:
            free = shutil.disk_usage(probe).free / 1e9
        except OSError:
            free = None
        if free is not None and free < MIN_FREE_GB:
            text = tr("Not enough free space: about {needed} GB needed, {free} GB free", needed=MIN_FREE_GB,
                      free=f"{free:.0f}")
            problems.append(text)
            lines.append("✗ " + text)
        elif free is not None:
            lines.append("✓ " + tr("Enough free space: about {needed} GB needed, {free} GB free", needed=MIN_FREE_GB,
                                    free=f"{free:.0f}"))
        self.location_problems = problems
        self.checks_label.config(text="\n".join(lines), fg=WARN if problems or outer or long_path else DIM)
        if hasattr(self, "s_inst"):
            self.update_sections()

    def pick_dir(self):
        if self.installing:
            return
        p = filedialog.askdirectory(title=tr("Choose install location"))
        if p:
            self.dir_var.set(str(Path(p) / "BourneConspiracyPC"))

    # install --------------------------------------------------------------
    def busy(self):
        return bool(self.worker and self.worker.is_alive())

    def toggle_details(self):
        self.details_open = not self.details_open
        if self.details_open:
            self.details.pack(fill="x", pady=(6, 0))
            self.det_btn.config(text=tr("- Installation details"))
        else:
            self.details.pack_forget()
            self.det_btn.config(text=tr("+ Installation details"))

    def open_log(self):
        log = Path(self.dir_var.get().strip('" ')) / "install.log"
        if log.exists():
            try:
                open_path(log)
            except OSError as e:
                messagebox.showerror(tr("Log"), str(e))
        else:
            messagebox.showinfo(tr("Log"), tr("There's no install log yet."))

    def start(self):
        if self.exe:
            if self.on_installed:
                return self.on_installed(self.exe, self.game, self.root_dir)
            return start_game([self.exe, "--game_data_root", self.game, "--gpu_plugin", default_plugin(self.exe)],
                              Path(self.exe).parent)
        if self._dir_after:  # a path typed just now: check it before installing there
            self.after_cancel(self._dir_after)
            self.check_location()
        if self.disc is None or self.location_problems or self.busy():
            return
        iso = Path(self.iso_var.get().strip('" '))
        root = Path(self.dir_var.get().strip('" '))
        outer = enclosing_install(root)
        if outer is not None and not messagebox.askyesno(
                tr("Install location"),
                tr("This location is inside another install or build folder:\n{outer}\n\nThe game would be built "
                   "in a folder deep inside it, easy to mix up with the one already there. Install into a new, empty "
                   "folder instead, for example {folder}.\n\nInstall here anyway?", outer=outer, folder=DEFAULT_DIR)):
            return
        if IS_WINDOWS and len(str(root)) + BUILD_PATH_EXTRA > MAX_BUILD_PATH and not messagebox.askyesno(
                tr("Install location"),
                tr("This location's path is long ({length} characters). The build makes folders deep inside it, and "
                   "paths that long can make it fail. A shorter location is safer, for example {folder}.\n\nInstall "
                   "here anyway?", length=len(str(root)), folder=DEFAULT_DIR)):
            return
        self.root_dir = root
        self.installing = True
        self.go_btn.config(state="disabled", text=tr("Installing..."), bg=UNLIT, cursor="")
        if self.on_back:
            self.back_btn.config(state="disabled")
        self.update_sections()
        self.install_note.pack_forget()
        if not self.details_open:
            self.toggle_details()
        self.bar["value"] = 0
        self.worker = threading.Thread(target=Installer(iso, root, self.q).run, daemon=True)
        self.worker.start()

    def _finished(self):
        self.installing = False
        if self.on_back:
            self.back_btn.config(state="normal")
        self.update_sections()

    def poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "log":
                    self.details.config(state="normal")
                    self.details.insert("end", msg[1] + "\n")
                    lines = int(self.details.index("end-1c").split(".")[0])
                    if lines > 3000:
                        self.details.delete("1.0", f"{lines - 3000}.0")
                    self.details.see("end")
                    self.details.config(state="disabled")
                elif kind == "status":
                    self.status_var.set(msg[1])
                elif kind == "progress":
                    self.bar["value"] = msg[1]
                elif kind == "done":
                    self.exe, self.game = msg[1], msg[2]
                    self.status_var.set(tr("Installed! A desktop shortcut was created."))
                    self.go_btn.config(state="normal", text=tr("Continue") if self.on_installed else tr("Play"),
                                       bg=ACCENT, cursor="hand2")
                    self._finished()
                elif kind == "error":
                    self.status_var.set(tr("Install stopped. See the message, or click \"Open log\"."))
                    self.go_btn.config(state="normal", text=tr("Install"), bg=ACCENT, cursor="hand2")
                    self._finished()
                    messagebox.showerror(tr("Install stopped"), msg[1])
        except queue.Empty:
            pass
        self.after(100, self.poll)


def style_title_bar(window):
    """Windows 11: the title bar in the theme's colours (navy caption, light title, amber border), through
    DwmSetWindowAttribute (DWMWA_BORDER_COLOR 34, DWMWA_CAPTION_COLOR 35, DWMWA_TEXT_COLOR 36). Windows 10 has no such
    attributes and ignores them; elsewhere the desktop draws the title bar."""
    if not IS_WINDOWS:
        return
    try:
        window.update_idletasks()  # the window's frame (the title bar's owner) exists once it's been made
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        for attribute, colour in ((34, ACCENT), (35, BG), (36, FG)):
            rgb = int(colour[1:], 16)
            colorref = ctypes.c_uint32(((rgb & 0xFF) << 16) | (rgb & 0xFF00) | (rgb >> 16))  # 0x00BBGGRR
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(colorref),
                                                       ctypes.sizeof(colorref))
    except (AttributeError, OSError, tk.TclError):
        pass


def make_root(title):
    root = tk.Tk()
    root.title(title)
    root.configure(bg=BG)
    style_title_bar(root)
    icon = resource_dir() / "icon.ico"
    png = resource_dir() / "icon.png"  # Linux: Tk takes window icons as pictures, not .ico files
    try:
        if IS_WINDOWS and icon.exists():
            root.iconbitmap(default=str(icon))
        elif png.exists():
            root.iconphoto(True, tk.PhotoImage(file=str(png)))
    except tk.TclError:
        pass
    setup_style(root)
    return root


if __name__ == "__main__":
    import launcher_text
    launcher_text.set_language(launcher_text.system_language())  # the installer speaks Windows' language
    r = make_root(tr("The Bourne Conspiracy - Install & Play"))  # after: the window's title in that language
    r.geometry("760x720")
    v = InstallView(r)
    v.pack(fill="both", expand=True)
    r.mainloop()
