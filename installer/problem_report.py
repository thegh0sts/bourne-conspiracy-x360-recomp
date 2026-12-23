"""The text Copy report puts on the clipboard (from the 007 launcher's 0.5.0, 24 Dec): what's safe to post in public, and
the useful part of a log.

Everything goes through clean() last, whatever it came from: folders, the player's and the PC's names, addresses and
profile IDs never leave the PC. When in doubt it takes too much out."""

import os
import re
import sys
from pathlib import Path

LOG_LINES = 60       # of the log's end, each different message once
LOG_LOOK_BACK = 600  # the lines those are picked from
LINE_LENGTH = 300
# Account names that are ordinary words here: taking them out would make a log unreadable and hide nobody.
COMMON_NAMES = {"admin", "administrator", "user", "users", "player", "owner", "game", "games", "gamer", "root", "home",
                "desktop", "windows", "public", "default", "tbc", "bourne", "nvidia", "amd", "intel", "deck"}

_STAMP = re.compile(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d:\d\d)[.\d]*\] ")
_THREAD = re.compile(r"\[t\d+\] ")
_HEAD = re.compile(r"The Bourne Conspiracy PC |\] Options: |\] CPU: |driverInfo: |driverName: |Vulkan device '")

# What's left of a path after the known folders: from the drive (or a share, or a home folder) to the end of the line
# or a character no path has, spaces included.
_WINDOWS_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\"'<>|*?\r\n]*")
_SHARE = re.compile(r"(?<![\\\w:])\\\\[^\s\\\"'<>|]+\\[^\"'<>|*?\r\n]*")
_HOME_PATH = re.compile(r"(?<![\w.])/(?:home|Users|root|media|mnt|run/media)/[^\"'<>|*?\r\n]*")
_URL = re.compile(r"\b([a-z][a-z0-9+.\-]*://)[^\s\"'<>]+", re.I)
_IPV4 = re.compile(r"(?<!ersion: )(?<!ersion )(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.]*\d)(?::\d+)?")
_IPV6 = re.compile(r"(?<![\w:])(?:(?:[0-9a-f]{1,4}:){4,7}[0-9a-f]{0,4}|(?:fe80|f[cd][0-9a-f]{2}|2[0-9a-f]{3})"
                   r"(?::[0-9a-f]{1,4})*::[0-9a-f:]*)(?:%\w+)?", re.I)
_MAC = re.compile(r"(?<![\w:\-])[0-9a-f]{2}(?:[:\-][0-9a-f]{2}){5}(?![\w:\-])", re.I)
_XUID = re.compile(r"\b(?:0x)?(?:E000|0009)[0-9A-F]{12}\b", re.I)
_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")


def pc_names():
    """The account's and the PC's names, as Windows or Linux has them."""
    names = [os.environ.get(k, "") for k in ("USERNAME", "USER", "LOGNAME", "COMPUTERNAME", "HOSTNAME", "USERDOMAIN")]
    names.append(Path.home().name)
    if hasattr(os, "uname"):
        names.append(os.uname().nodename)
    return names


def clean(text, folders=(), names=()):
    """The text without folders, addresses and names. folders: the ones known here, spaces and all, taken out first so
    that what follows them in a path stays ("<path>\\logs\\..."). names: more words to take out (the gamertag)."""
    # Control characters a log can hold (a crash cuts a line short) don't belong on a clipboard.
    text = "".join(c for c in text if c in "\n\t" or (c.isprintable() and ord(c) < 0x10000))
    known = {str(f).rstrip("\\/") for f in folders if f}
    for folder in sorted((f for f in known if len(f) > 3), key=len, reverse=True):
        # Either slash, and doubled ones (a toml's or a JSON's).
        pattern = r"[\\/]+".join(re.escape(p) for p in re.split(r"[\\/]+", folder))
        text = re.sub(r"(?<!\w)" + pattern + r"(?!\w)", "<path>", text, flags=re.I)
    text = _URL.sub(r"\1<address>", text)
    text = _EMAIL.sub("<email>", text)
    for pattern in (_WINDOWS_PATH, _SHARE, _HOME_PATH):
        text = pattern.sub("<path>", text)
    text = _MAC.sub("<address>", text)
    text = _IPV6.sub("<address>", text)
    text = _IPV4.sub("<address>", text)
    text = _XUID.sub("<id>", text)
    words = {n.strip() for n in list(names) + pc_names() if n}
    for name in sorted((n for n in words if len(n) >= 3 and n.lower() not in COMMON_NAMES), key=len, reverse=True):
        text = re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)", "<name>", text, flags=re.I)
    return text


def read_end(path, size=512 * 1024):
    """The last part of a file as lines (a long session's log is many megabytes)."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        length = f.tell()
        f.seek(max(0, length - size))
        lines = f.read().decode("utf-8", "replace").splitlines()
    return lines[1:] if length > size and len(lines) > 1 else lines


def log_head(path):
    """The game's own lines about its build, options and graphics driver, near the log's start."""
    with open(path, "rb") as f:
        lines = f.read(64 * 1024).decode("utf-8", "replace").splitlines()
    return [_short(x) for x in lines if _HEAD.search(x)][:8]


def log_end(path):
    """The log's end, each message once (where it came last, with how often): the game repeats some hundreds of times,
    which would push out everything else."""
    kept, counts = [], {}
    for line in reversed(read_end(path)[-LOG_LOOK_BACK:]):
        if not line.strip():
            continue
        message = _THREAD.sub("", _STAMP.sub("", line))
        if message in counts:
            counts[message] += 1
        elif len(kept) < LOG_LINES:
            counts[message] = 1
            kept.append((line, message))
    return [_short(line) + (f"  (x{counts[message]})" if counts[message] > 1 else "") for line, message in reversed(kept)]


def _short(line):
    line = _THREAD.sub("", _STAMP.sub(r"\1 ", line)).rstrip()
    return line if len(line) <= LINE_LENGTH else line[:LINE_LENGTH] + "..."


def system_name():
    if os.name == "nt":
        v = sys.getwindowsversion()
        return f"Windows {11 if v.build >= 22000 else v.major} (build {v.build})"
    try:
        import platform
        return platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except (OSError, AttributeError):
        return "Linux"
