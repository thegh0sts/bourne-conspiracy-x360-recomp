"""
The Bourne Conspiracy - PC launcher.

Shows the installer if the game isn't installed yet; otherwise a settings screen and a Play button.
On Play it:
  * rebuilds the game's packed config (Coalesced.ini) from the original copy with the chosen
    settings applied, so turning everything back to default always restores the original files;
  * starts tbc.exe with the matching ReXGlue command-line settings.

Settings are saved in %LOCALAPPDATA%\\BourneConspiracyPC\\settings.json.
"""

import json
import mmap
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import launcher_text
import tbc_config as cfg
import tbc_reticle
import xex_achievements
from launcher_text import tr, tr_label
from tbc_installer import (ACCENT, APP_NAME, WARN, BG, DIM, EXE_NAME, FG, IS_WINDOWS, LAUNCHER_EXE_NAME, LAUNCHER_HOME,
                           InstallView, data_home, desktop_dir, game_languages, install_info_path, make_root,
                           open_path, resource_dir, shortcut_path, shortcut_target, start_game, style_title_bar,
                           write_shortcut)

VERSION = "0.4.2"
# Update check: the newest release on GitHub, asked once when the launcher opens.
RELEASES_API = "https://api.github.com/repos/thegh0sts/bourne-conspiracy-x360-recomp/releases/latest"
RELEASES_URL = "https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/releases/latest"
# The keyboard-and-mouse layout, explained (the "Key binds" window's full-page link).
CONTROLS_URL = "https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/docs/keyboard-and-mouse.md"
SETTINGS_PATH = LAUNCHER_HOME / "settings.json"
PANEL = "#131a25"
ODD_ROW = "#0f151e"  # every other row of a list (Saves), a shade darker than the page
# The settings' controls (button groups, drop-downs, buttons), in this launcher's colours.
# Amber accent with dark text on it, and the key art's electric blue for keyboard focus (tbc_installer.py: the palette).
ACCENT_HOVER = "#ffb52e"
ON_ACCENT = "#0b0f16"
FOCUS = "#1ea7e8"
FIELD_BG, FIELD_HOVER, BORDER = "#1b2431", "#253042", "#33415a"
# The tabs above the page (the 007 launcher's layout, 6 Dec): the open one in the page's colour, the others darker.
TAB_OFF, TAB_OFF_HOVER = "#0f141d", "#1a2230"
# The last launcher version whose changes need the game rebuilt (src/, the SDK, the build). A
# launcher-only release leaves this alone, so games built with it aren't asked to reinstall.
GAME_VERSION = "0.4.2"
# The FPS counter: off, the frame rate, or the frame rate with frame time, GPU, CPU and memory
# (--show_fps_detail).
# The Controls tab's input device (buttons Auto | Xbox | PS | KBM, user 19 Dec): Auto takes controllers and keyboard and
# mouse at once, the prompts and the keyboard's handling following the one used last (--input_auto,
# src/input_mode.cpp; the game's own config; a controller's prompts follow the pad, --pad_prompts auto); Xbox / PS
# are controllers only, with that controller's buttons (--pad_prompts xbox / playstation); KBM is keyboard and mouse
# alone (controllers off: --input_backend none, and a config made for the mouse). Saved as the choice, with "kbm"
# (keyboard and mouse alone) and "auto_input" following it. Up to 0.4.2 there was one "Controller" choice (the prompts
# following the pad): it becomes Auto, which plays a controller the same way.
AUTO_DEVICE, XBOX_DEVICE, PS_DEVICE = "Auto", "Xbox controller", "PlayStation controller"
KBM_DEVICE = "Keyboard and mouse"
PAD_DEVICES = (XBOX_DEVICE, PS_DEVICE)
INPUT_DEVICES = [AUTO_DEVICE, XBOX_DEVICE, PS_DEVICE, KBM_DEVICE]
PAD_PROMPTS = {XBOX_DEVICE: "xbox", PS_DEVICE: "playstation"}  # --pad_prompts; "auto" otherwise
FPS_COUNTER = ["Off", "FPS", "Detailed (GPU, CPU, memory)"]
# The game's languages: the runtime's user_language, an XLanguage id. The retail disc has the first five, the Russian
# disc English and Russian (tbc_installer.SUPPORTED_DISCS; its build reads Coalesced.RUS at 12, editions/README.md).
LANGUAGES = {"English": 1, "German": 3, "French": 4, "Spanish": 5, "Italian": 6, "Russian": 12}


def disc_languages(info):
    """The installed disc's languages (tbc_installer.SUPPORTED_DISCS): the retail disc's five, the Russian disc's
    Russian alone (user, 5 Dec: it plays in Russian; English only as the launcher's backup, below)."""
    return game_languages(info.get("game", "")) if info else list(LANGUAGES)[:5]


def game_language(s, info):
    """The game's language: the one chosen (installer, Game language) when the disc has several, else its only one."""
    langs = disc_languages(info)
    return s.get("language") if s.get("language") in langs else langs[0]


def launcher_choices(s, info):
    """The launcher's languages: the game's language alone (user, 6 Dec: no English backup for now), so the header
    shows no language buttons. Was the game's language with English as a backup when the game isn't in English, as
    the 007 launcher."""
    code = launcher_text.GAME_LANGUAGE_CODE.get(game_language(s, info), "en")
    return [code if code in launcher_text.LANGUAGE_CODES else "en"]


def launcher_language(s, info):
    """The launcher's language: the one picked in the header if the game's language allows it, else the game's.
    No game installed yet: Windows' language (the installer's)."""
    if not info:
        return launcher_text.system_language()
    choices = launcher_choices(s, info)
    pick = s.get("launcher_language")
    return pick if pick in choices else choices[0]

# The renderer (--gpu_plugin native): Skullburglar's Vulkan renderer (native-plugin/, from
# github.com/nlwstein/skullburglar, BSD 3-Clause). It translates the game's GPU commands into
# ordinary Vulkan drawing instead of emulating the Xbox 360's EDRAM, so higher render
# resolutions cost far less. It needs the game's 2x MSAA off (src/msaa.cpp, the default). The
# render resolution reaches it through the BOTS_GFX_RENDER_SCALE environment variable. The
# upscaling filter (--present_effect) is the runtime's presenter, which scales the finished
# picture to the window. Since 0.3.7 it's the only renderer the launcher starts: ReXGlue's own
# Direct3D 12 renderer (Xenos) was the fallback until then, and is no longer offered.
GPU_PLUGIN = "native"
# Linux: no FidelityFX filters (FSR / CAS), so the Display tab leaves the upscaling choice out.
# Output resolutions. The ultrawide ones (experimental) also set the
# picture's shape: the game draws a wider 720-line picture (--aspect_ratio, src/ultrawide.cpp)
# with a wider view, and the render resolutions offered are that shape too (render_scales), so
# an ultrawide screen never gets a 16:9 picture stretched or boxed into it, nor the reverse.
RESOLUTIONS = ["Original (720p)", "1080p", "1440p", "4K"]
ULTRAWIDE = ["2560×1080 ultrawide (experimental)", "3440×1440 ultrawide (experimental)",
             "3840×1600 ultrawide (experimental)"]
# 16:10 (user, 12 Dec: laptops, and the Steam Deck's 1280x800), experimental: the same --aspect_ratio, narrower than
# 16:9. The engine itself allows 4:3 to 16:9 (src/ultrawide.cpp: it clamps the width to 900..1280), so 16:10 is a
# 1152x720 picture, which the console could already draw. 1280x800 is there to test the Deck's screen.
SIXTEEN_TEN = ["1280×800 Steam Deck (experimental)", "1920×1200 (experimental)", "2560×1600 (experimental)"]
RES_FLAG = {"1080p": "1080p", "1440p": "1440p", "4K": "4k"}
RES_SIZE = {"1080p": (1920, 1080), "1440p": (2560, 1440), "4K": (3840, 2160),
            ULTRAWIDE[0]: (2560, 1080), ULTRAWIDE[1]: (3440, 1440), ULTRAWIDE[2]: (3840, 1600),
            SIXTEEN_TEN[0]: (1280, 800), SIXTEEN_TEN[1]: (1920, 1200), SIXTEEN_TEN[2]: (2560, 1600)}


# Render threads (Graphics tab, native renderer), as in the 007 launcher: 1 = the renderer alone (original), 2 = plus
# the draw-recording thread (native-plugin/patches/0022, BOTS_GFX_RECORD_THREAD), 3 = plus the texture worker (0025,
# from 007's 0099, BOTS_GFX_WORKER), 4 = plus the upload worker (0027, from 007's 0103, BOTS_GFX_UPLOAD_WORKER). Each
# includes the ones before it. Auto (the default) picks by the PC's logical processors, since the game keeps several
# busy itself: 4 with 12 or more, 3 with 8, 2 with 4, else 1 (007's rule).
RENDER_THREADS = ["Auto", "1 (original)", "2", "3", "4"]
# Audio buffer: how many of the game's audio frames (256 samples, 5.3 ms) the runtime queues ahead of the sound
# device (audio_maxqframes, 4-64; the runtime's default 8). More rides out CPU hitches that otherwise run the queue
# dry (crackling, gaps: "SDLCallback: no frames queued" in the log), at the cost of a little delay.
AUDIO_BUFFER = ["Normal", "Large", "Largest"]
# From the 007 launcher (user, 7 Dec): the speaker setup (src/audio_options.cpp: the SDK's stereo fold or 5.1).
SPEAKERS = ["Auto", "Stereo", "Headphones"]
SPEAKERS_CVAR = {"Auto": "auto", "Stereo": "stereo", "Headphones": "headphones"}
# The window (user, 7 Dec, as the 007 launcher; a Fullscreen switch until then): Fullscreen switches the screen to the
# output resolution (the runtime's exclusive full screen), Borderless covers it at the desktop's, Windowed.
DISPLAY_MODES = ["Fullscreen", "Borderless", "Windowed"]
AUDIO_FRAMES = {"Normal": 8, "Large": 16, "Largest": 32}


def auto_render_threads():
    n = os.cpu_count() or 4
    return 4 if n >= 12 else 3 if n >= 8 else 2 if n >= 4 else 1


def render_thread_count(value):
    if value == "Auto" or value not in RENDER_THREADS:
        return auto_render_threads()
    return 1 if value == RENDER_THREADS[1] else int(value)


# Screen ratio (Display tab): which list the output resolution is chosen from. 16:10 between the two (user, 12 Dec).
RATIOS = ["16:9", "16:10", "21:9"]
RATIO_RESOLUTIONS = {RATIOS[0]: RESOLUTIONS, RATIOS[1]: SIXTEEN_TEN, RATIOS[2]: ULTRAWIDE}


def is_ultrawide(resolution):
    """An output whose picture isn't 16:9 (ultrawide or 16:10): the game draws its shape (--aspect_ratio). The name
    is from when ultrawide was the only one."""
    return resolution in ULTRAWIDE or resolution in SIXTEEN_TEN


def ratio_of(resolution):
    """The screen ratio an output resolution belongs to."""
    return next((r for r, outs in RATIO_RESOLUTIONS.items() if resolution in outs), RATIOS[0])


def ratio_resolutions(ratio):
    """The output resolutions offered for a screen ratio."""
    return list(RATIO_RESOLUTIONS.get(ratio, RESOLUTIONS))


def picture_width(resolution):
    """The game's 720-line picture width for an output resolution: 1280 for 16:9, wider for
    ultrawide, narrower for 16:10 (720 x the screen's shape, to 8 pixels, as src/ultrawide.cpp rounds it)."""
    if not is_ultrawide(resolution):
        return 1280
    w, h = RES_SIZE[resolution]
    return round(720 * w / h / 8) * 8
# Render resolution: the size the game actually draws at (BOTS_GFX_RENDER_SCALE multiplies the
# Xbox 360's 1280x720; the native renderer takes any scale from 0.25 to 3). Shown as resolutions
# rather than 1x/1.5x/2x/3x.
SCALES = ["1280×720 (original)", "1920×1080", "2560×1440 (demanding)", "3840×2160 (very demanding)"]
SCALE_FACTOR = {SCALES[0]: 1, SCALES[1]: 1.5, SCALES[2]: 2, SCALES[3]: 3}


def render_scales(resolution):
    """Render resolutions offered for an output resolution: the 16:9 list for 16:9 outputs; for
    an ultrawide output, its own shape at 720, 1080 and 1440 lines plus its exact size (no 2160: at
    5160×2160 and wider it's too demanding)."""
    if not is_ultrawide(resolution):
        return list(SCALES)
    pw = picture_width(resolution)
    w, h = RES_SIZE[resolution]
    out = []
    for k in sorted({1, 1.5, 2, h / 720}):
        label = f"{round(pw * k)}×{round(720 * k)}"
        if k == 1:
            label += " (original height)"
        elif abs(k - h / 720) < 1e-6:
            label += " (your screen)"
        out.append(label)
    return out


def scale_factor(label):
    """The render scale a render-resolution label stands for (its height / 720)."""
    if label in SCALE_FACTOR:
        return SCALE_FACTOR[label]
    try:
        return int(label.split("×")[1].split()[0]) / 720
    except (IndexError, ValueError):
        return 1


def matching_scale(resolution, label):
    """The render resolution for this output closest to an earlier choice (by render scale)."""
    options = render_scales(resolution)
    if label in options:
        return label
    want = scale_factor(label)
    return min(options, key=lambda o: abs(scale_factor(o) - want))
OLD_SCALE_NAMES = {"1x (original)": SCALES[0], "2x": SCALES[2], "3x": SCALES[3],
                   "2560×1440": SCALES[2], "3840×2160": SCALES[3],
                   "1920×1080 (Xenos: 1440p)": SCALES[1]}  # 0.3.6 and earlier
# Output filter, applied by the runtime to the finished picture (--present_effect). FSR and
# CAS exist only in an SDK built with AMD FidelityFX (tools/build_sdk.bat); the stock SDK
# ignores the setting and keeps bilinear. They also treat the game's menus and HUD as part of
# the picture (the game draws them into the same image), so text gets softer. FSR is still the
# default: with the native renderer at the original render resolution on a 1440p or 4K screen,
# bilinear looked very pixelated next to it.
UPSCALE = ["Bilinear (original)", "FSR (sharper 3D, softer text)", "CAS (sharpen only)"]
UPSCALE_FLAG = {UPSCALE[1]: "fsr", UPSCALE[2]: "cas"}
# Anti-aliasing, in the native renderer's present pass on the finished picture: FXAA (patch 0010, BOTS_GFX_FXAA=1)
# or SMAA 1x (patch 0037, BOTS_GFX_SMAA=1: sharper, better on thin lines, and leaves the subtitles alone where FXAA
# speckles them; FXAA is skipped with it). SMAA is the default (0.3.7).
AA = ["Off", "FXAA", "SMAA"]
# Texture filtering (native renderer, BOTS_GFX_FORCE_ANISO, native-plugin/patches/0009): raises the
# game's anisotropic filtering to at least this on its surface textures (mipmapped, linearly
# filtered), so floors, roads and walls stay sharp at an angle. The HUD, fonts and lookup
# textures keep the game's own filtering. "Game's own" leaves every texture as the game set it.
TEXTURE_FILTERING = ["Game's own", "Anisotropic 4x", "Anisotropic 8x", "Anisotropic 16x"]
# Shadow resolution (user, 12 Dec, for the 007 launcher's shadow setting): the most detail a character's or object's
# shadow gets. The engine's cap (Engine.Engine MaxShadowResolution 432, SystemSettings 512) and its texels per screen
# pixel (ShadowTexelsPerPixel 2) times the factor, so shadows at a distance gain detail as well as close ones.
SHADOW_RESOLUTION = ["Original", "2x", "4x"]
SHADOW_SCALE = {"Original": 1, "2x": 2, "4x": 4}
ANISOTROPY = {TEXTURE_FILTERING[1]: 4, TEXTURE_FILTERING[2]: 8, TEXTURE_FILTERING[3]: 16}
# Frame rate. tbc.exe's --frame_rate (src/fps_unlock.cpp) sets both the game's present
# interval and a host frame limiter. The limiter does the pacing because the launcher turns
# the graphics plugin's guest vsync off (--vsync=false): with it on, the plugin sleeps on
# every GPU wait, which cost a lot of frame rate (the Table Tennis PC port measured 30-48
# FPS instead of 60). Above 60, the engine's own limiter (MaxSmoothedFrameRate, 62 by
# default) is raised out of the way. Above 60 is experimental, which the descriptions say (fighters thrown apart and
# Bourne sliding back there in Dec 2026 came from the boat fix's steps, fixed in 0.4.1). 40 and 50 since 0.4.1.
FPS = ["30 (original)", "40", "50", "60", "120 (experimental)", "144 (experimental)", "Unlimited (experimental)"]
FPS_MODE = {  # label: (--frame_rate, MaxSmoothedFrameRate or None to keep the original 62)
    "30 (original)": (30, None),
    "40": (40, None),
    "50": (50, None),
    "60": (60, None),
    "120 (experimental)": (120, "1000"),
    "144 (experimental)": (144, "1000"),
    "Unlimited (experimental)": (0, "1000"),
}
# Logo movies played before the menu (BourneGame\Movies). An earlier "Skip intro logos"
# option renamed them so the game couldn't find them, but that left the game stuck on the
# first level's loading screen, so the option is gone. The launcher still renames them back
# on Play for anyone who had it ticked.
INTRO_MOVIES = ["THXLogo51Mix.bik", "SierraHighMoonLogos.bik"]
SKIPPED_SUFFIX = ".skipped"


def missing_intro_movies(game: Path) -> list:
    """The logo movies missing from the game files (neither there nor renamed by the old skip option, which Play
    undoes). Without them, Continue straight after starting the game hangs on the loading screen (GitHub issue 24:
    a player deleted them to skip the logos)."""
    movies = Path(game) / "BourneGame" / "Movies"
    if not movies.is_dir():
        return []  # not a game folder this launcher can check
    return [name for name in INTRO_MOVIES
            if not (movies / name).exists() and not (movies / (name + SKIPPED_SUFFIX)).exists()]


# The release tbc.exe was built as: version_log.cpp keeps "TBC_EXE_VERSION=<release>" in the exe (from 0.3.10). Used
# to warn when tbc.exe isn't the build this install made (GitHub issue 24: a 0.3.5 tbc.exe copied from an old install
# into the folder the 0.3.9 launcher started).
EXE_VERSION_MARKER = b"TBC_EXE_VERSION="
FIRST_MARKED_VERSION = "0.3.10"


def exe_version(exe: Path):
    """The release in tbc.exe's version marker, or None (no marker: built before 0.3.10, or unreadable)."""
    try:
        with open(exe, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            at = m.find(EXE_VERSION_MARKER)
            if at < 0:
                return None
            start = at + len(EXE_VERSION_MARKER)
            end = m.find(b"\0", start, start + 32)
            text = m[start:end if end > 0 else start + 32].decode("ascii", "replace")
            return text if text and all(c.isalnum() or c in ".-" for c in text) else None
    except (OSError, ValueError):
        return None


def exe_mismatch(info):
    """(found, expected) when tbc.exe isn't the build this install recorded: its marker names another release, or
    it has none though the install was built with a launcher whose builds have one. None when it matches or can't
    be told."""
    expected = built_version(info)
    exe = Path((info or {}).get("exe", ""))
    if not exe.is_file():
        return None
    found = exe_version(exe)
    if found is None:  # no marker: only a mismatch if this install's build should have one
        return (None, expected) if version_key(expected) >= version_key(FIRST_MARKED_VERSION) else None
    return None if version_key(found)[:3] == version_key(expected)[:3] else (found, expected)

# Keyboard and mouse: the SDK's driver that acts as a virtual Xbox controller (--mnk_mode),
# with the mouse on the right stick (--mnk_mouse). It merges with a real controller on
# player 1. Every bind is passed, so none of the SDK's own defaults (Semicolon for A, Shift+arrows
# for the d-pad...) clash with this layout. Key names are the SDK's (src/ui/keybinds.cpp);
# a comma separates alternatives.
KBM_BINDS = [  # (setting, default keys, action in Bourne, from Xe-BourneInput.ini)
    ("keybind_lstick_up", "W", "Move forward; QTE top button"),
    ("keybind_lstick_down", "S", "Move back; QTE bottom button"),
    ("keybind_lstick_left", "A", "Move left; QTE left button"),
    ("keybind_lstick_right", "D", "Move right; QTE right button"),
    ("keybind_right_trigger", "LMB", "Fire; light attack in fights"),
    ("keybind_left_trigger", "RMB", "Aim / pop out of cover; heavy attack in fights"),
    ("keybind_a", "Space,Return", "Action / block; accept in menus"),
    ("keybind_b", "F,Backspace", "Takedown / skip cutscene; back in menus"),
    ("keybind_x", "E,R", "Reload"),
    ("keybind_y", "Q", "Bourne Instinct"),
    ("keybind_right_shoulder", "Shift", "Sprint"),
    ("keybind_left_shoulder", "G", "Weapon"),
    ("keybind_lstick_press", "Control", "Crouch"),
    ("keybind_rstick_press", "MMB", "Recentre camera / switch shoulder"),
    ("keybind_start", "Escape", "Pause"),
    ("keybind_back", "Tab", "Back"),
    # The right stick is the mouse only: the arrows press the d-pad (below), which moves through
    # menus and isn't used in gameplay. Empty binds are parked on F24 (none of the SDK's own
    # defaults, which put the arrows here).
    ("keybind_rstick_up", "", "Camera up (the mouse)"),
    ("keybind_rstick_down", "", "Camera down"),
    ("keybind_rstick_left", "", "Camera left"),
    ("keybind_rstick_right", "", "Camera right"),
    ("keybind_dpad_up", "1,Up", "D-pad up; menus"),
    ("keybind_dpad_down", "2,Down", "D-pad down; menus"),
    ("keybind_dpad_left", "3,Left", "D-pad left; menus"),
    ("keybind_dpad_right", "4,Right", "D-pad right; menus"),
]
KBM_DEFAULT = {name: keys for name, keys, _ in KBM_BINDS}
# The layout is fixed: the button prompts, the key glyphs drawn into the HUD's badges and QTE
# prompts (key_glyphs.cpp), the fight attacks on the mouse buttons and the QTEs on W / A / S / D
# are all set up around it, so it isn't editable. The launcher links to docs/keyboard-and-mouse.md.
# The keyboard-and-mouse layout as the "Key binds" window shows it (docs/keyboard-and-mouse.md
# has the same, with notes).
CONTROLS = [
    ("On foot", [
        ("W / A / S / D", "Move"),
        ("Scroll wheel", "Move speed: up faster, down slower"),
        ("Mouse", "Look around"),
        ("Left mouse", "Fire"),
        ("Right mouse", "Aim; in cover with a gun, pop out"),
        ("Shift", "Sprint"),
        ("Ctrl", "Crouch"),
        ("Space or Enter", "Action: doors, climb, vault, cover; block"),
        ("F or Backspace", "Takedown; skip cutscenes"),
        ("E or R", "Reload"),
        ("Q", "Bourne Instinct"),
        ("G", "Draw / holster the gun"),
        ("Middle mouse", "Recentre the camera; switch shoulder when aiming"),
        ("1 / 2 / 3 / 4", "D-pad up / down / left / right"),
        ("Esc", "Pause"),
        ("Tab", "Back"),
    ]),
    ("Fights", [
        ("Left mouse", "Light attack"),
        ("Right mouse", "Heavy attack"),
        ("Space", "Block"),
        ("F", "Takedown, once a tier of the adrenaline meter is full"),
    ]),
    ("Quick-time events: the button's place on the diamond", [
        ("W", "Top (Y)"),
        ("A", "Left (X)"),
        ("S", "Bottom (A)"),
        ("D", "Right (B)"),
    ]),
    ("Menus", [
        ("Enter or Space", "Accept; start on the title screen"),
        ("Backspace or F", "Back"),
        ("W / S or arrow keys", "Move up and down"),
    ]),
]


# The Key binds tab (user, 19 Dec): every action's control on the Xbox and PlayStation controllers and the keyboard
# and mouse (CONTROLS' keys). The game's own layout (Xe-BourneInput.ini; KBM_BINDS' actions); a pair is the fight
# attack without and with "Fight attacks on the triggers". Pad words in PAD_WORDS are translated, buttons aren't.
KEY_BIND_ROWS = [
    ("On foot", [
        ("Move", "Left stick", "Left stick", "W / A / S / D"),
        ("Look around", "Right stick", "Right stick", "Mouse"),
        ("Move speed: up faster, down slower", "—", "—", "Scroll wheel"),
        ("Fire", "RT", "R2", "Left mouse"),
        ("Aim; in cover with a gun, pop out", "LT", "L2", "Right mouse"),
        ("Sprint", "RB", "R1", "Shift"),
        ("Crouch", "LS", "L3", "Ctrl"),
        ("Action: doors, climb, vault, cover; block", "A", "✕", "Space or Enter"),
        ("Takedown; skip cutscenes", "B", "○", "F or Backspace"),
        ("Reload", "X", "□", "E or R"),
        ("Bourne Instinct", "Y", "△", "Q"),
        ("Draw / holster the gun", "LB", "L1", "G"),
        ("Recentre the camera; switch shoulder when aiming", "RS", "R3", "Middle mouse"),
        ("D-pad up / down / left / right", "D-pad", "D-pad", "1 / 2 / 3 / 4"),
        ("Pause", "Start", "Options", "Esc"),
        ("Back", "Back", "Share", "Tab"),
    ]),
    ("Fights", [
        ("Light attack", ("X", "RT"), ("□", "R2"), "Left mouse"),
        ("Heavy attack", ("Y", "LT"), ("△", "L2"), "Right mouse"),
        ("Block", "A", "✕", "Space"),
        ("Takedown, once a tier of the adrenaline meter is full", "B", "○", "F"),
    ]),
    ("Quick-time events: the button's place on the diamond", [
        ("Top (Y)", "Y", "△", "W"),
        ("Left (X)", "X", "□", "A"),
        ("Bottom (A)", "A", "✕", "S"),
        ("Right (B)", "B", "○", "D"),
    ]),
    ("Menus", [
        ("Accept; start on the title screen", "A", "✕", "Enter or Space"),
        ("Back", "B", "○", "Backspace or F"),
        ("Move up and down", "Left stick / D-pad", "Left stick / D-pad", "W / S or arrow keys"),
    ]),
]
PAD_WORDS = {"Left stick", "Right stick", "D-pad"}


def pad_text(text):
    """A controller's control as shown: its words translated, the buttons as they are."""
    return " / ".join(tr(p) if p in PAD_WORDS else p for p in text.split(" / "))


def version_key(tag):
    """'v0.2.4-1' -> (0, 2, 4, 1): numbers to compare; anything else in the tag counts as 0."""
    tag = tag.strip().lstrip("vV")
    main, _, build = tag.partition("-")
    nums = []
    for part in main.split("."):
        digits = "".join(c for c in part if c.isdigit())
        nums.append(int(digits) if digits else 0)
    nums += [0] * (3 - len(nums))
    digits = "".join(c for c in build if c.isdigit())
    return tuple(nums[:3]) + (int(digits) if digits else 0,)


# The launcher in a GitHub release: the Windows exe, or the Linux build (installer/build_installer.sh).
LAUNCHER_ASSET = "BourneConspiracy.exe" if IS_WINDOWS else "BourneConspiracy-linux-x86_64"


def latest_release(timeout=5):
    """(tag, page URL, BourneConspiracy.exe download URL or None) of the newest GitHub release,
    or None if it can't be had."""
    req = urllib.request.Request(RELEASES_API, headers={"Accept": "application/vnd.github+json",
                                                        "User-Agent": f"BourneConspiracyPC-launcher/{VERSION}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        want = LAUNCHER_ASSET.lower()
        exe = next((a.get("browser_download_url") for a in data.get("assets", [])
                    if a.get("name", "").lower() == want), None)
        return data["tag_name"], data.get("html_url") or RELEASES_URL, exe
    except Exception:  # offline, rate-limited, blocked: no update notice, nothing else
        return None


def built_version(info):
    """The launcher version the installed game was built with; installs from before 0.2.5
    didn't record it."""
    return (info or {}).get("version") or "0.2.4-1"


def download_file(url, dest, progress, timeout=30):
    """Downloads url to dest (via a .part file), calling progress(fraction or None)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": f"BourneConspiracyPC-launcher/{VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(part, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            progress(done / total if total else None)
    part.replace(dest)


def kbm_binds(s):
    """The key binds: the fixed layout (binds saved by older launchers are ignored)."""
    return dict(KBM_DEFAULT)


DEFAULTS = {
    "display_mode": "Windowed",  # a Fullscreen switch, off, until 7 Dec
    # The graphics card, by name (vulkan_gpus()), or Auto: the SDK's pick, a dedicated card first (as the 007 launcher).
    "gpu": "Auto",
    "monitor": "0",  # the SDK's monitor, as text (a choice's value): "0" the main screen, "2" the second...
    "speakers": "Auto",
    "dialogue_boost": False,
    "background_mute": True,
    "mouse_invert": False,
    "screen_ratio": "16:9",
    "resolution": "Original (720p)",
    "render_scale": SCALES[0],
    "aa": "SMAA",
    "upscale": UPSCALE[1],
    "vsync": True,
    "fps_counter": "Off",
    "achievement_popups": True,
    # Discord Rich Presence (src/discord_presence.cpp; user, 14 Dec, from the 007 port: on by default).
    "discord_presence": True,
    "vibration_strength": 100,
    "language": "English",
    "brightness": 100,
    "texture_filtering": "Anisotropic 16x",
    "shadow_resolution": "Original",
    # The black bars at the top and bottom of in-game cutscenes (BnHud's HorizontalLetterbox), as the 007 launcher.
    "cutscene_letterbox": True,
    # The native renderer records its Vulkan commands on a second thread (renderer patch 0022).
    "render_threads": "Auto",
    "audio_buffer": "Normal",
    "fps": "30 (original)",
    "motion_blur": True,
    "depth_of_field": True,  # depth of field and bloom: one setting (UE3 draws them in one pass)
    "lens_flares": True,
    "distortion": True,
    "fov": 100,
    "wide_pitch": True,
    "no_auto_recenter": False,
    "linear_stick": False,
    "deadzone": 25,
    # Controller: fight attacks on the triggers (RT light, LT heavy) instead of X / Y.
    "trigger_attacks": False,
    "kbm": False,  # follows input_device (collect, load_settings)
    "auto_input": False,  # likewise
    "input_device": AUTO_DEVICE,
    "kbm_aim_assist": False,  # the game's sticky aim with keyboard and mouse on (always on without)
    "mouse_sensitivity": 100,
    "aim_sensitivity": 100,
    "mouse_look": True,
    "mouse_smoothing": 10,
    "mouse_look_direct": True,
    "turn_speed": 100,
    "stick_smoothing": 100,
    "custom_reticle": False,
    "reticle_size": 100,
    "close_on_play": True,
    "detailed_logs": False,
    # Graphics crash checks (BOTS_GFX_CRASH_DIAG: SDK patch 0022, native-plugin patch 0039): after a GPU reset the
    # crash report names the draw the card stopped on. Off: it costs a little per draw.
    "crash_checks": False,
    # The launcher's own language (launcher_text.py): the game's, or English as a backup when the game isn't in
    # English (launcher_language()). Older settings' "same" or another code fall back to the game's.
    "launcher_language": "",
}


def load_settings():
    s = dict(DEFAULTS)
    stored = {}
    try:
        stored = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        s.update(stored)
    except (OSError, ValueError):
        pass
    s["render_scale"] = OLD_SCALE_NAMES.get(s["render_scale"], s["render_scale"])
    if "display_mode" not in stored:  # before 7 Dec: a Fullscreen switch (the runtime's borderless full screen)
        s["display_mode"] = "Borderless" if stored.get("fullscreen") else "Windowed"
    s.pop("fullscreen", None)
    for key, values in (("display_mode", DISPLAY_MODES), ("speakers", SPEAKERS)):
        if s.get(key) not in values:
            s[key] = DEFAULTS[key]
    if "render_threads" not in stored and "render_thread" in stored:  # 0.3.6 and earlier: a Second render thread
        s["render_threads"] = "Auto" if stored["render_thread"] else RENDER_THREADS[1]  # switch (on by default)
    if s.get("render_threads") not in RENDER_THREADS:
        s["render_threads"] = "Auto"
    s.pop("render_thread", None)
    if stored.get("input_device") not in INPUT_DEVICES:  # 0.3.6 and earlier: a "Keyboard and mouse" tick box
        s["input_device"] = KBM_DEVICE if s.get("kbm") else AUTO_DEVICE  # "Controller" (0.4.2 and earlier) too
    s["kbm"] = s["input_device"] == KBM_DEVICE
    s["auto_input"] = s["input_device"] == AUTO_DEVICE
    s.pop("mouse_attacks", None)  # was an option; now always on with keyboard and mouse
    s["mouse_sensitivity"] = min(400, max(10, int(s.get("mouse_sensitivity", 100))))  # slider was 10-1000
    try:
        s["monitor"] = str(min(16, max(0, int(s.get("monitor", 0)))))  # a choice: compared as text
    except (TypeError, ValueError):
        s["monitor"] = DEFAULTS["monitor"]
    s.pop("aspect", None)  # the old separate "picture shape" setting: now set by the resolution
    if s.get("resolution") not in RESOLUTIONS + ULTRAWIDE + SIXTEEN_TEN:
        s["resolution"] = DEFAULTS["resolution"]
    s["render_scale"] = matching_scale(s["resolution"], s["render_scale"])
    s["screen_ratio"] = ratio_of(s["resolution"])  # follows the saved output
    if s.get("fps_counter") not in FPS_COUNTER:  # 0.2.8 and earlier: a Show FPS counter checkbox
        s["fps_counter"] = "FPS" if s.get("show_fps") else "Off"
    s.pop("show_fps", None)
    if s.get("fps") not in FPS:  # labels from older launcher versions
        s["fps"] = DEFAULTS["fps"]
    s.pop("renderer", None)     # 0.3.6 and earlier: Native or Xenos; the native renderer is the only one now
    s.pop("render_path", None)  # Xenos's graphics path
    if s.get("aa") == "FXAA (strong)":  # 0.3.6 and earlier
        s["aa"] = "FXAA"
    if s.get("aa") not in AA:
        s["aa"] = DEFAULTS["aa"]
    s.pop("original_pacing", None)  # 0.3.6 and earlier: Original Xbox 360 frame pacing (the guest vsync), removed
    # 0.3.6 and earlier: Depth of field and Bloom were separate switches; now one (on if both were on).
    if "bloom" in stored:
        s["depth_of_field"] = bool(s.get("depth_of_field", True)) and bool(stored["bloom"])
    s.pop("bloom", None)
    if not IS_WINDOWS:
        s["upscale"] = UPSCALE[0]  # no FidelityFX filters
    if s.pop("vibration", True) is False:  # earlier test builds: an on/off checkbox
        s["vibration_strength"] = 0
    s["vibration_strength"] = min(100, max(0, int(s.get("vibration_strength", 100))))
    if "hide_achievements" in s:  # 0.3.6 and earlier: a "Hide achievement pop-ups" checkbox
        s["achievement_popups"] = not s.pop("hide_achievements")
    return s


def save_settings(s):
    LAUNCHER_HOME.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(s, indent=2), encoding="utf-8")


def load_install():
    try:
        info = json.loads(install_info_path().read_text(encoding="utf-8"))
        if Path(info["exe"]).is_file() and (Path(info["game"]) / "default.xex").is_file():
            return info
    except (OSError, ValueError, KeyError):
        pass
    return None


def repair_launcher_and_shortcut(info):
    """At start (Windows, the packaged launcher only; in the background): keep the launcher copy beside the game,
    which the desktop shortcut starts, at this version, and the shortcut itself in place.

    1. The copy: "Download and update" saves a new launcher under the launcher's settings folder and starts it, but
       the shortcut still started the old copy beside the game (copied there at install), so a launcher-only update
       didn't stick until a reinstall. Now a newer launcher copies itself over that copy (never an older one over a
       newer: the version that wrote it is kept as "launcher_version" in launcher.json).
    2. The shortcut: on the desktop Windows shows (desktop_dir; up to 0.3.6 the installer could put it in a desktop
       folder OneDrive had moved away), created again if it's missing, or if it starts a program that's gone or isn't
       that copy."""
    if not IS_WINDOWS or not getattr(sys, "frozen", False):
        return
    root = Path(info.get("root") or Path(info["exe"]).parent)
    copy = root / f"{LAUNCHER_EXE_NAME}.exe"
    me = Path(sys.executable)
    try:
        path = install_info_path()
        stored = json.loads(path.read_text(encoding="utf-8"))
        known = stored.get("launcher_version", "0")
        if me.resolve() != copy.resolve():
            if not copy.is_file() or version_key(VERSION) >= version_key(known):
                shutil.copy2(me, copy)
                stored["launcher_version"] = VERSION
                path.write_text(json.dumps(stored, indent=2), encoding="utf-8")
        elif known != VERSION:
            stored["launcher_version"] = VERSION
            path.write_text(json.dumps(stored, indent=2), encoding="utf-8")
    except (OSError, ValueError, KeyError):  # the copy in use by another launcher, unreadable settings: next time
        pass
    try:
        target = copy if copy.is_file() else me
        lnk = shortcut_path()
        current = shortcut_target(lnk) if lnk.is_file() else None
        if current and Path(current).is_file() and \
                os.path.normcase(os.path.abspath(current)) == os.path.normcase(os.path.abspath(target)):
            return
        icon = root / "icon.ico"
        write_shortcut(lnk, target, "", target.parent, icon if icon.exists() else None)
    except OSError:
        pass


def save_install(exe, game, root=None):
    """Remembers the install, and that this launcher's version built it ("version"): a newer
    launcher then knows the game needs rebuilding (SettingsView's rebuild notice)."""
    LAUNCHER_HOME.mkdir(parents=True, exist_ok=True)
    info = {"exe": str(exe), "game": str(game), "root": str(root or Path(exe).parent), "version": VERSION}
    install_info_path().write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


# --------------------------------------------------------------------------
# Applying settings to the game's config
# --------------------------------------------------------------------------

def _scale_fov(body, factor):
    def repl(m):
        v = float(m.group(2)) * factor
        return f"{m.group(1)}={v:.1f}"
    return re.sub(r"(?m)^(Fov|ReverseFov)=([0-9]+(?:\.[0-9]+)?)\r?$", repl, body)


# Bourne's camera turn rates, one [<Mode>LookScales BnLookScales] section per camera mode
# (navigation, jogging, sprinting, crouching, over the shoulder...), in Xe-BourneGame.ini.
LOOK_RATE_KEYS = ("LookRightScale", "LookUpScale", "RawJoyLookRightModifier")


def _edit_look_scales(body, factor, linear):
    """Scale every mode's turn rates by `factor`; with `linear`, drop the aiming slow zone
    (over the shoulder: 30% turn speed until the stick is past 95%, which a mouse rarely reaches)."""
    lines = body.split("\r\n")
    in_look = False
    for i, line in enumerate(lines):
        if line.startswith("["):
            in_look = "LookScales" in line
            continue
        if not in_look or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key in LOOK_RATE_KEYS and factor != 1:
            try:
                lines[i] = f"{key}={float(value) * factor:.6f}"
            except ValueError:
                pass
        elif key == "BelowStepMultiplier" and linear:
            lines[i] = f"{key}=1.000000"
    return "\r\n".join(lines)


# Hand-to-hand fights on the mouse buttons. Bourne's own input config (Xe-BourneInput.ini,
# [Engine.PlayerInput]; the last binding of a button wins) has X = "MeleeAttackLight | ...",
# Y = "... MeleeAttackHeavy ...", RT = fire, LT = aim. The game only carries out the melee
# commands in a fight and the gun ones with a gun out, so adding the attacks to the triggers
# (left / right mouse) makes the mouse buttons attack in fights and shoot outside them. The
# attacks also come off X and Y, so in fights only the mouse buttons attack. This is the
# game's input config, so with the option on a controller's X / Y don't attack either: its
# triggers do. The same edits are the controller option "Fight attacks on the triggers": light
# attack on RT, heavy on LT (the prompts follow, --pad_trigger_attacks in keyboard_prompts.cpp).
FIGHT_MOUSE_EDITS = [
    ('Bindings=(Name="XboxTypeS_RightTrigger",Command="StartFire | OnRelease StopFire | Axis aBaseZ Speed=+1.0")',
     'Bindings=(Name="XboxTypeS_RightTrigger",Command="StartFire | OnRelease StopFire | MeleeAttackLight | '
     'OnRelease MeleeReleaseLight | Axis aBaseZ Speed=+1.0")'),
    ('Bindings=(Name="XboxTypeS_LeftTrigger",Command="EnterWallworkShooting |OnRelease ExitWallworkShooting | Axis aBaseZ Speed=-1.0")',
     'Bindings=(Name="XboxTypeS_LeftTrigger",Command="EnterWallworkShooting |OnRelease ExitWallworkShooting | '
     'MeleeAttackHeavy | OnRelease MeleeReleaseHeavy | Axis aBaseZ Speed=-1.0")'),
    # ...and off X and Y, so in fights E / Q (X / Y) no longer attack; outside fights they keep
    # reload (X) and Bourne Instinct (Y).
    ('Bindings=(Name="XboxTypeS_X",Command="MeleeAttackLight | OnRelease MeleeReleaseLight | ReloadWeapon")',
     'Bindings=(Name="XboxTypeS_X",Command="ReloadWeapon")'),
    ('Bindings=(Name="XboxTypeS_Y",Command="StartAwareness | OnRelease StopAwareness | MeleeAttackHeavy | OnRelease MeleeReleaseHeavy")',
     'Bindings=(Name="XboxTypeS_Y",Command="StartAwareness | OnRelease StopAwareness")'),
]


# Mouse look (src/mouse_look.cpp): the camera turns by as much as the mouse moves. The game
# turns the camera through each strategy's orbit behaviours (BourneCamera.ini /
# Xe-BourneCamera.ini): a turn rate at full stick (YawSpeed / PitchSpeed, 65 to 120 degrees a
# second), a ramp that speeds it up after the stick is held for YawRampTime, and a smoother.
# For the mouse: full-stick rates 6x (so most flicks fit under full stick, and mouse_look.cpp
# carries the rest into the next frames; Play passes --mouse_look_full_rate=6 x 65), no ramp, and the smoothing cut to the "Mouse camera
# smoothing" setting (a percentage of the game's; 0.2.5 used 25%). The smoother's time never goes
# below 1% of the game's, so the behaviour keeps a non-zero time to work with.
MOUSE_RATE_FACTOR = 6  # 0.2.5-0.2.6: 4
MIN_SMOOTHING = 0.01


def _edit_camera_for_mouse(body, smoothing=0.25):
    lines = body.split("\r\n")
    kind = None
    for i, line in enumerate(lines):
        if line.startswith("["):
            kind = ("yaw" if "OrbitYawCameraBehavior" in line else
                    "pitch" if "OrbitPitch" in line else
                    "smoother" if "OrbitSmootherCameraBehavior" in line else None)
            continue
        if not kind or "=" not in line:
            continue
        key, value = line.split("=", 1)
        try:
            v = float(value)
        except ValueError:
            continue
        if kind == "yaw" and key == "YawSpeed":
            lines[i] = f"{key}={v * MOUSE_RATE_FACTOR:g}"
        elif kind == "yaw" and key == "YawRampTime":
            lines[i] = f"{key}=1000"
        elif kind == "pitch" and key == "PitchSpeed":
            lines[i] = f"{key}={v * MOUSE_RATE_FACTOR:g}"
        elif kind == "smoother" and key == "SmoothTime":
            lines[i] = f"{key}={v * max(smoothing, MIN_SMOOTHING):g}"
    return "\r\n".join(lines)


# Controller camera (the game's own copy of the config; the keyboard-and-mouse copy gets the mouse
# rates above instead). The look scales (_edit_look_scales) only shape the stick's travel: at full
# stick the camera turns at the orbit behaviour's YawSpeed / PitchSpeed (35 to 120 degrees a
# second), so up to 0.3.5 the stick turn speed made no difference once the stick was pushed all
# the way. Now the full-stick rates scale with it too.
# - turn: YawSpeed and PitchSpeed of every on-foot, cover, aiming and fight camera, times turn.
# - smoothing: the orbit smoother's time (0.2 s on foot, 0 aiming), as a share of the game's.
# - linear: no turn acceleration. The yaw behaviour adds YawRampSpeedModifier after the stick has
#   been held for YawRampTime (0.5 s; 0.8 s aiming); the ramp now takes 0.01 s, so the stick turns
#   at its top rate straight away. (0.3.5 and earlier set the ramp to 1000 s, which left the camera
#   at its slow starting rate for good.)
LINEAR_RAMP_TIME = 0.01


def _edit_camera_for_stick(body, turn=1.0, smoothing=1.0, linear=False):
    lines = body.split("\r\n")
    kind = None
    for i, line in enumerate(lines):
        if line.startswith("["):
            kind = ("yaw" if "OrbitYawCameraBehavior" in line else
                    "pitch" if "OrbitPitch" in line else
                    "smoother" if "OrbitSmootherCameraBehavior" in line else None)
            continue
        if not kind or "=" not in line:
            continue
        key, value = line.split("=", 1)
        try:
            v = float(value)
        except ValueError:
            continue
        if kind == "yaw" and key == "YawSpeed" and turn != 1:
            lines[i] = f"{key}={v * turn:g}"
        elif kind == "yaw" and key == "YawRampTime" and linear:
            lines[i] = f"{key}={LINEAR_RAMP_TIME:g}"
        elif kind == "pitch" and key == "PitchSpeed" and turn != 1:
            lines[i] = f"{key}={v * turn:g}"
        elif kind == "smoother" and key == "SmoothTime" and smoothing != 1:
            lines[i] = f"{key}={v * max(smoothing, MIN_SMOOTHING):g}"
    return "\r\n".join(lines)


def _edit_fight_mouse(body):
    for old, new in FIGHT_MOUSE_EDITS:
        body = body.replace(old, new, 1)
    return body


# Camera freedom (Xe-BourneCamera.ini / BourneCamera.ini, every camera mode's behaviours):
# - wide_pitch: on foot (chase, crouching, sprinting strategies' BnOrbitPitchSpeedDependentLimits
#   Idle / CreepWalk / Walk / Jog limits, about +-20 degrees; +20 / 0 while jogging) and on
#   stairs and in cover (HmOrbitPitchCameraBehavior PitchRange), the camera may look as far up
#   and down as when aiming over the shoulder (PitchRange -45..34 there): -45..35. The sprint
#   camera's fixed pitch and the fights' limits are left alone.
# - no_auto_recenter: no swing back behind Bourne: the idle recentre after 15 s
#   (HmOrbitIdleAutoRecenterCameraBehavior) and the yaw limits that pull the camera behind him
#   while walking, jogging and sprinting (BnOrbitYawSpeedDependentLimitsCameraBehavior: limit
#   angle, stick resistance, return speed). The manual recentre (middle mouse / right stick
#   press) still works.
# (linear_stick, no turn acceleration, is in _edit_camera_for_stick; with BelowStepMultiplier in
# the look scales (_edit_look_scales) it also takes away the slow zone while aiming.)
WIDE_PITCH = (-45.0, 35.0)


def _edit_camera_freedom(body, wide_pitch, no_auto_recenter):
    lines = body.split("\r\n")
    section = ""
    for i, line in enumerate(lines):
        if line.startswith("["):
            section = line
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        pitch = "OrbitPitch" in section and "Fighting" not in section
        if (wide_pitch and pitch and value.startswith("(Min=") and
                key in ("IdleLimits", "CreepWalkLimits", "WalkLimits", "JogLimits", "PitchRange")):
            m = re.match(r"\(Min=(-?[0-9.]+),Max=(-?[0-9.]+)\)(.*)$", value)
            if m:
                lo, hi = min(float(m.group(1)), WIDE_PITCH[0]), max(float(m.group(2)), WIDE_PITCH[1])
                lines[i] = f"{key}=(Min={lo:g},Max={hi:g}){m.group(3)}"
        elif no_auto_recenter and "IdleAutoRecenter" in section and key in ("DegreesPerSecond", "RecenterDelay"):
            lines[i] = f"{key}={'0' if key == 'DegreesPerSecond' else '100000'}"
        elif (no_auto_recenter and "YawSpeedDependentLimits" in section and "Fighting" not in section and
              key.endswith("Limits") and value.startswith("(")):
            value = re.sub(r"LimitAngle=[0-9.]+", "LimitAngle=181", value)
            value = re.sub(r"(Max|Min)StickResistance=[0-9.]+", r"\1StickResistance=0.0", value)
            value = re.sub(r"(Max|Min)ReturnSpeed=[0-9.]+", r"\1ReturnSpeed=0.0", value)
            lines[i] = f"{key}={value}"
    return "\r\n".join(lines)


# The keyboard-and-mouse copy of the config (Coalesced.ini), under the game folder. The game reads
# it instead of its own only when started with --mnk_mode=true (src/kbm_config.cpp, which mounts
# this folder in place of BourneGame\Config\Xenon\Cooked), so a run without the launcher's
# keyboard-and-mouse flags (Play.bat, a build started by hand) gets the controller config: up to
# 0.3.3 the keyboard-and-mouse changes went into the game's own file and stayed, leaving a
# controller's X / Y without attacks in fights. There is one Xbox360TOC.txt, which lists
# Coalesced.ini's size, so with keyboard and mouse ticked both copies are padded to one size.
KBM_CONFIG_DIR = Path("BourneGame") / "KeyboardMouse"


def apply_game_config(game: Path, s) -> str:
    """Rewrite Coalesced.ini from the original with settings applied, and with keyboard and mouse
    ticked, its keyboard-and-mouse copy too. Returns a short summary."""
    conf = game / cfg.CONFIG_REL
    toc = game / cfg.TOC_REL
    conf_bak = conf.with_name(conf.name + ".bak")
    toc_bak = toc.with_name(toc.name + ".bak")
    if not conf_bak.exists():
        shutil.copy2(conf, conf_bak)
    if not toc_bak.exists():
        shutil.copy2(toc, toc_bak)

    files, n = _build_game_config(conf_bak, s, kbm=False)
    summary = tr("{n} config change(s)", n=n) if files is not None else tr("original game config")
    kbm_dir = game / KBM_CONFIG_DIR
    if s.get("kbm"):
        if files is None:
            files = cfg.decode(conf_bak.read_bytes())
        kbm_files, _ = _build_game_config(conf_bak, s, kbm=True)
        size = max(len(cfg.encode(files)), len(cfg.encode(kbm_files))) + 3
        files, kbm_files = cfg.pad_to(files, size), cfg.pad_to(kbm_files, size)
        kbm_dir.mkdir(parents=True, exist_ok=True)
        for old in ("Xbox360TOC.txt",):  # written by an earlier test build; not read
            (kbm_dir / old).unlink(missing_ok=True)
        (kbm_dir / cfg.CONFIG_REL.name).write_bytes(cfg.encode(kbm_files))
    elif kbm_dir.exists():
        shutil.rmtree(kbm_dir, ignore_errors=True)

    if files is None:
        # Everything at default: put the original files back.
        shutil.copy2(conf_bak, conf)
        shutil.copy2(toc_bak, toc)
    else:
        shutil.copy2(toc_bak, toc)  # update the TOC entry starting from the original
        cfg.write(game, files)
    # Reticle size: a copy of the HUD's package (tbc_reticle.py), and its own TOC entry.
    try:
        size = int(s.get("reticle_size", 100)) if s.get("custom_reticle") else 100
        tbc_reticle.apply_reticle_size(game, toc, size)
    except PermissionError:
        raise
    except (OSError, ValueError) as e:
        summary += " (" + tr("reticle size not changed: {error}", error=e) + ")"
    return summary


def _build_game_config(conf_bak: Path, s, kbm: bool):
    """The config's files with the settings applied, for keyboard and mouse (kbm) or not, and
    the number of changes; (None, 0) when nothing differs from the original."""
    edits = []  # (file, section, key, value)
    _, cap = FPS_MODE[s["fps"]]
    if cap:
        edits.append(("Xe-BourneEngine.ini", "Engine.GameEngine", "MaxSmoothedFrameRate", cap))
    if not s["motion_blur"]:
        edits.append(("Xe-BourneEngine.ini", "SystemSettings", "MotionBlur", "False"))
    if not s["depth_of_field"]:
        edits.append(("Xe-BourneEngine.ini", "SystemSettings", "DepthOfField", "False"))
    if not s["depth_of_field"]:  # and bloom, drawn in the same pass
        edits.append(("Xe-BourneEngine.ini", "SystemSettings", "Bloom", "False"))
    if not s["lens_flares"]:
        edits.append(("Xe-BourneEngine.ini", "SystemSettings", "LensFlares", "False"))
    if not s["distortion"]:
        edits.append(("Xe-BourneEngine.ini", "SystemSettings", "Distortion", "False"))
    shadow = SHADOW_SCALE.get(s.get("shadow_resolution"), 1)
    if shadow != 1:
        edits.append(("Xe-BourneEngine.ini", "Engine.Engine", "MaxShadowResolution", str(432 * shadow)))
        edits.append(("Xe-BourneEngine.ini", "SystemSettings", "MaxShadowResolution", str(512 * shadow)))
        edits.append(("Xe-BourneEngine.ini", "SystemSettings", "ShadowTexelsPerPixel", f"{2 * shadow:.6f}"))
    if not s.get("cutscene_letterbox", True):
        edits.append(("Xe-BourneGame.ini", "BourneNative.BnHud", "HorizontalLetterbox", "0"))
    if int(s["deadzone"]) != 25:
        edits.append(("Xe-BourneInput.ini", "HM_Engine.HmPlayerInput", "DeadZone", f"{int(s['deadzone']) / 100:.2f}"))
    fov = int(s["fov"])
    turn = int(s.get("turn_speed", 100))
    linear_aim = kbm  # the mouse gets the full turn speed while aiming
    look_edit = turn != 100 or linear_aim
    # With keyboard and mouse, fights are always on the mouse buttons (the triggers); with a
    # controller, on its triggers when "Fight attacks on the triggers" is ticked.
    fight_mouse = kbm or bool(s.get("trigger_attacks"))
    mouse_camera = kbm and bool(s.get("mouse_look", True))
    wide_pitch = bool(s.get("wide_pitch", True))
    no_recenter = bool(s.get("no_auto_recenter"))
    linear_stick = bool(s.get("linear_stick"))
    camera_free = wide_pitch or no_recenter
    stick_smoothing = int(s.get("stick_smoothing", 100))
    stick_camera = not mouse_camera and (turn != 100 or stick_smoothing != 100 or linear_stick)
    linear_aim = linear_aim or linear_stick
    look_edit = turn != 100 or linear_aim

    if kbm and not s.get("kbm_aim_assist", False):
        # The game's aim assist, the reticle sticking to a target while either of you strafes
        # (Hm_Engine.HmTargetCirclePositionAdjuster; its own comment on MaxStrafeSticky: "Between
        # zero and one, represents the most assist-y number you could want"), off with keyboard and
        # mouse: made for a stick, it drags the camera against the mouse. One value for the whole
        # session, so a controller used alongside goes without it too.
        edits.append(("Xe-BourneGame.ini", "Hm_Engine.HmTargetCirclePositionAdjuster", "MaxStrafeSticky", "0"))
        # Not turned off (tried in 0.3.19-test1, 13 Dec, and taken out): the lock-on's pan towards its target
        # (BnPlayerTargetingLockOn TargetAssistPanDistanceScalar 0) and the aiming cameras' turn to the target
        # (OrbitRotateToTarget TargetingSpeed 0). A player then couldn't move the crosshair when shooting from cover,
        # and Bourne Instinct (Q) left it stuck on a target.

    if turn != 100:
        # The camera's top yaw rate (100 in the original): a cap on how fast it can turn,
        # whatever the mode's turn rate, so it scales with the turn speed too.
        edits.append(("Xe-BourneInput.ini", "BourneNative.BnPlayerInput", "MaxYawRate", f"{100 * turn / 100:g}"))

    if (not edits and fov == 100 and not look_edit and not fight_mouse and not mouse_camera and not camera_free
            and not stick_camera):
        return None, 0

    files = cfg.decode(conf_bak.read_bytes())
    for short, section, key, value in edits:
        i = cfg.find_file(files, short)
        name, body = files[i]
        files[i] = (name, cfg.set_value(body, section, key, value))
    if fov != 100:
        for short in ("Xe-BourneCamera.ini", "BourneCamera.ini"):
            try:
                i = cfg.find_file(files, short)
            except SystemExit:
                continue
            name, body = files[i]
            files[i] = (name, _scale_fov(body, fov / 100))
    if look_edit:
        i = cfg.find_file(files, "Xe-BourneGame.ini")
        name, body = files[i]
        files[i] = (name, _edit_look_scales(body, turn / 100, linear_aim))
    if fight_mouse:
        i = cfg.find_file(files, "Xe-BourneInput.ini")
        name, body = files[i]
        files[i] = (name, _edit_fight_mouse(body))
    if mouse_camera:
        for short in ("Xe-BourneCamera.ini", "BourneCamera.ini"):
            try:
                i = cfg.find_file(files, short)
            except SystemExit:
                continue
            name, body = files[i]
            files[i] = (name, _edit_camera_for_mouse(body, int(s.get("mouse_smoothing", 10)) / 100))
    if camera_free:
        for short in ("Xe-BourneCamera.ini", "BourneCamera.ini"):
            try:
                i = cfg.find_file(files, short)
            except SystemExit:
                continue
            name, body = files[i]
            files[i] = (name, _edit_camera_freedom(body, wide_pitch, no_recenter))
    if stick_camera:
        for short in ("Xe-BourneCamera.ini", "BourneCamera.ini"):
            try:
                i = cfg.find_file(files, short)
            except SystemExit:
                continue
            name, body = files[i]
            files[i] = (name, _edit_camera_for_stick(body, turn / 100, stick_smoothing / 100, linear_stick))
    return files, (len(edits) + (fov != 100) + look_edit + fight_mouse + mouse_camera + camera_free
                   + stick_camera)


def apply_intro_skip(game: Path, skip: bool) -> None:
    """Rename the intro logo movies away (skip) or back (don't skip)."""
    movies = game / "BourneGame" / "Movies"
    for name in INTRO_MOVIES:
        on, off = movies / name, movies / (name + SKIPPED_SUFFIX)
        if skip and on.exists() and not off.exists():
            on.rename(off)
        elif not skip and off.exists() and not on.exists():
            off.rename(on)


def documents_dir():
    """The Documents folder the game puts its save data in (FOLDERID_Documents), or None."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]

    docs = GUID(0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
    out = ctypes.c_wchar_p()
    try:
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(docs), 0, None, ctypes.byref(out)) != 0:
            return None
        return Path(out.value)
    except (OSError, AttributeError):
        return None
    finally:
        if out:
            ctypes.windll.ole32.CoTaskMemFree(out)


def ansi_safe(path) -> bool:
    """Whether a path survives the Windows ANSI code page (older runtime builds crash on ones that don't)."""
    try:
        str(path).encode("mbcs", "strict")
        return True
    except UnicodeEncodeError:
        return False
    except LookupError:  # no "mbcs" codec: not Windows
        return True


def user_data_args(info, exe: Path) -> list:
    """Point the game's save data at <install>\\userdata when the Documents path has characters the
    ANSI code page can't hold (an Arabic or Cyrillic OneDrive Documents folder, say). Builds made
    before the SDK's UTF-8 path fix close a few seconds after starting with such a path. A
    user_data_root already set in tbc.toml is left alone."""
    docs = documents_dir()
    if docs is None or ansi_safe(docs):
        return []
    try:
        if "user_data_root" in (exe.parent / "tbc.toml").read_text(encoding="utf-8", errors="replace"):
            return []
    except OSError:
        pass
    target = logs_dir(info) / "userdata"
    if not ansi_safe(target):
        return []
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        return []
    return ["--user_data_root", str(target)]


def logs_dir(info) -> Path:
    return Path(info.get("root") or Path(info["exe"]).parent)


def user_data_dir(info) -> Path:
    """Where the game keeps its saves, achievements and caches: <install>\\userdata when user_data_args
    moves it there, a user_data_root set in tbc.toml, else the runtime's default, Documents\\tbc."""
    exe = Path(info["exe"])
    args = user_data_args(info, exe)
    if args:
        return Path(args[1])
    try:
        m = re.search(r'^\s*user_data_root\s*=\s*["\']([^"\']+)["\']', (exe.parent / "tbc.toml").read_text(
            encoding="utf-8", errors="replace"), re.M)
        if m:
            return Path(m.group(1))
    except OSError:
        pass
    if not IS_WINDOWS:
        return data_home() / "tbc"  # the runtime's default on Linux: $XDG_DATA_HOME/tbc
    docs = documents_dir() or Path.home() / "Documents"
    return docs / "tbc"


def shader_cache_dirs(info):
    """The shader caches under the runtime's cache root (<user data>\\cache): the native renderer's pipeline cache
    (native\\<title id>.pipelines.bin), and shaders\\, left by the Xenos renderer of 0.3.6 and earlier. n1\\
    (the hybrid renderer's asset cache) isn't a shader cache and stays."""
    root = user_data_dir(info) / "cache"
    return [root / "native", root / "shaders"]


# Folders in the user data that aren't saves: a backup leaves them out and a restore leaves them alone.
NOT_SAVES = ("cache", "backups")


def backup_saves(info, suffix="") -> Path:
    """Zips the game's user data (saves, achievements, settings), leaving out the shader caches and older
    backups, to <user data>\\backups\\saves-<date>-<time><suffix>.zip."""
    root = user_data_dir(info)
    if not root.is_dir():
        raise OSError(f"{root} doesn't exist yet: start the game once first")
    out = root / "backups" / time.strftime(f"saves-%Y%m%d-%H%M%S{suffix}.zip")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path in root.rglob("*"):
            rel = path.relative_to(root)
            if rel.parts and rel.parts[0] in NOT_SAVES:
                continue
            if path.is_file():
                z.write(path, rel)
    return out


def saves_backup_entries(path: Path):
    """A backup's files, checked before anything is replaced: relative paths only, none under cache/ or backups/.
    Raises ValueError for a zip that isn't a saves backup."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
    if not names:
        raise ValueError("empty")
    for n in names:
        parts = Path(n.replace("\\", "/")).parts
        if n.startswith(("/", "\\")) or ":" in n or ".." in parts or (parts and parts[0] in NOT_SAVES):
            raise ValueError(n)
    return names


def restore_saves(info, backup: Path) -> Path:
    """Puts a backup made by backup_saves back (as the 007 launcher): the current saves are backed up first
    (..._before-restore.zip, the returned path), then everything in the user data but cache/ and backups/ is replaced
    by the backup's files."""
    root = user_data_dir(info)
    saves_backup_entries(backup)
    before = backup_saves(info, "_before-restore") if root.is_dir() else None
    for child in list(root.iterdir()) if root.is_dir() else []:
        if child.name in NOT_SAVES:
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    with zipfile.ZipFile(backup) as z:
        z.extractall(root)
    return before


def game_running() -> bool:
    """tbc.exe is running (a restore under a running game would be overwritten by it)."""
    name = EXE_NAME.lower()
    try:
        if IS_WINDOWS:
            out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace",
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=10).stdout.lower()
            return f'"{name}"' in out
        out = subprocess.run(["ps", "-eo", "comm="], capture_output=True, text=True, timeout=10).stdout.split()
        return name in [o.lower() for o in out]
    except (OSError, subprocess.SubprocessError):
        return False


def save_display_name(header: Path):
    """A save's name as the game gave it: XCONTENT_DATA's display name (UTF-16 big-endian, 128 characters at
    offset 8) in the runtime's <name>.header, or None."""
    try:
        data = header.read_bytes()[8:8 + 256]
        name = data.decode("utf-16-be", errors="ignore").split("\0", 1)[0].strip()
        return name or None
    except OSError:
        return None


def list_saves(root: Path):
    """The game's saved games under the runtime's content folder: <user data>\\<profile xuid>\\<title id>\\
    00000001 (saved games)\\<file name>\\, each with its display name from Headers\\00000001\\<file name>.header,
    the newest file's time and the total size; newest first."""
    saves = []
    if not root.is_dir():
        return saves
    for folder in root.glob("*/*/00000001/*"):
        if not folder.is_dir():
            continue
        files = [f for f in folder.rglob("*") if f.is_file()]
        modified = max([f.stat().st_mtime for f in files] or [folder.stat().st_mtime])
        header = folder.parent.parent / "Headers" / "00000001" / (folder.name + ".header")
        saves.append({"path": folder, "name": save_display_name(header) or folder.name, "modified": modified,
                      "size": sum(f.stat().st_size for f in files)})
    return sorted(saves, key=lambda s: s["modified"], reverse=True)


# The campaign's missions by the map their checkpoint save names (its first string: "mar_dok_base_m" -> mar_dok), in
# campaign order. Their names are the "Completed <mission>" achievements', whose ids are the same numbers (1-11), so
# the launcher shows them in any language from the achievement list; these are the English ones for before it exists.
MISSIONS = {"mar_st": 1, "mar_dok": 2, "mar_wom": 3, "zur_air": 4, "zur_ame": 5, "lit_uni": 6, "par_apt": 7,
            "par_car": 8, "par_dar": 9, "frm_hse": 10, "par_tre": 11}
MISSION_NAMES = {1: "Dangerous Beginning", 2: "Shipyard Infiltration", 3: "Assassinate Wombosi",
                 4: "Eliminate Divandelen", 5: "Escape the Embassy", 6: "Silence Rurik", 7: "Castel Fight",
                 8: "Paris Chase", 9: "Disarm Renard", 10: "Survive the Professor", 11: "Treadstone Safehouse"}
# The launcher's language as the game's language ids (XLanguage), for the achievement list's names.
XLANGUAGE = {"en": 1, "de": 3, "fr": 4, "es": 5, "it": 6, "ru": 12}


def read_checkpoint(folder: Path):
    """The mission number of a checkpoint save (default_checkpoint.sav): the engine writes a version (big-endian
    1), then strings as a big-endian length (with the NUL) and the bytes, the first being the map
    (mar_dok_base_m). None for a file that isn't one."""
    files = [folder / folder.name] + sorted(f for f in folder.iterdir() if f.is_file()) if folder.is_dir() else []
    for f in files:
        try:
            data = f.read_bytes()[:256]
        except OSError:
            continue
        if len(data) < 9 or int.from_bytes(data[4:8], "big") not in range(2, 128):
            continue
        n = int.from_bytes(data[4:8], "big")
        name = data[8:8 + n].split(b"\0", 1)[0].decode("ascii", errors="ignore").lower()
        mission = MISSIONS.get("_".join(name.split("_")[:2]))
        if mission:
            return mission
    return None


def mission_name(info, mission: int) -> str:
    """A mission's name in the launcher's language, from the achievement list (English without it)."""
    folder = user_data_dir(info) / "achievements"
    try:
        lists = sorted(folder.glob("*-list.json")) if folder.is_dir() else []
        if lists:
            data = json.loads(lists[0].read_text(encoding="utf-8"))
            for a in data.get("achievements", []):
                if int(a.get("id", 0)) == mission:
                    names = a.get("names") or {}
                    name = names.get(str(XLANGUAGE.get(launcher_text.language(), 1))) or names.get("1")
                    if name:
                        return name
    except (OSError, ValueError, TypeError):
        pass
    return MISSION_NAMES.get(mission, "")


def load_achievements(info, language=1):
    """The game's achievements (achievement_list.cpp writes the list on every start) with their unlock times
    (the runtime's <title id>.toml: [unlocked.<id>] filetime = <FILETIME>), or None before the first start.
    Text is in the launcher's language (an XLanguage id) when the list has it, else English, else whatever
    language the game last ran in (lists from before 0.2.9 only have that)."""
    folder = user_data_dir(info) / "achievements"
    lists = sorted(folder.glob("*-list.json")) if folder.is_dir() else []
    if not lists:
        return None
    data = json.loads(lists[0].read_text(encoding="utf-8"))
    unlocked = {}
    try:
        text = (folder / f"{data.get('title_id', '')}.toml").read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"\[unlocked\.(\d+)\]\s*filetime\s*=\s*(\d+)", text):
            unlocked[int(m.group(1))] = int(m.group(2))
    except OSError:
        pass
    for a in data.get("achievements", []):
        ft = unlocked.get(int(a["id"]))
        a["unlocked"] = None if ft is None else time.localtime(max(0, (ft - 116444736000000000) // 10_000_000))
        a["icon_path"] = folder / a["icon"] if a.get("icon") else None
        for key, plural in (("name", "names"), ("description", "descriptions"),
                            ("locked_description", "locked_descriptions")):
            texts = a.get(plural) or {}
            a[key] = texts.get(str(language)) or texts.get("1") or a.get(key, "")
    return data["achievements"]


def rotate_game_log(log: Path):
    """Start each game session with a fresh game.log: the runtime appends to its log file, so it grew with every
    session (a player's reached 150 MB). The last session's log is kept as game.previous.log."""
    try:
        if log.is_file():
            os.replace(log, log.with_name("game.previous.log"))
    except OSError:
        pass  # in use or read-only: the game appends to it as before


def save_crash_report(info) -> Path:
    """Zip the game log, the newest crash files and the launcher settings onto the desktop."""
    root = logs_dir(info)
    exe_logs = Path(info["exe"]).parent / "logs"
    files = []
    for p in (root / "game.log", root / "game.previous.log", root / "install.log", Path(info["exe"]).parent / "tbc.toml",
              SETTINGS_PATH, install_info_path()):
        if p.is_file():
            files.append(p)
    crash = sorted(exe_logs.glob("crash-*.*"), key=lambda p: p.stat().st_mtime, reverse=True) if exe_logs.is_dir() else []
    if crash:
        stem = crash[0].stem  # crash-<pid>: the newest crash's .txt and .dmp
        files += [p for p in crash if p.stem == stem]
    desktop = desktop_dir()
    out = desktop / f"BourneConspiracy-report-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.name)
    return out


def window_size(s, screen):
    """Window size for windowed mode: the chosen output size, shrunk (keeping its shape) to
    fit within 85% of the screen so a 1440p/4K window doesn't cover the whole display."""
    w, h = RES_SIZE.get(s["resolution"], (1280, 720))
    if screen:
        sw, sh = int(screen[0] * 0.85), int(screen[1] * 0.85)
        k = min(1.0, sw / w, sh / h)
        if k < 1.0:
            w, h = int(w * k) // 2 * 2, int(h * k) // 2 * 2
    return w, h


def game_args(s, screen=None):
    """The command-line flags the launcher passes. Only the renderer: every setting the launcher owns goes into
    tbc.toml instead (game_cvars, sync_game_toml), because the command line outranks tbc.toml in the runtime, and
    until 0.3.7 that made hand edits of tbc.toml, and changes saved from the game's debug menu (which writes
    tbc.toml), look ignored."""
    return ["--gpu_plugin", GPU_PLUGIN]


_GPUS = None
_GPU_DETAILS = []  # (name, VkPhysicalDeviceType, video memory in bytes) of each card, in Vulkan's order


def monitor_count():
    """How many screens Windows has (SM_CMONITORS); 1 elsewhere or if it can't tell (as the Wanted launcher)."""
    try:
        import ctypes
        return max(1, int(ctypes.windll.user32.GetSystemMetrics(80)))
    except (AttributeError, OSError, ValueError):
        return 1


def vulkan_gpus():
    """The graphics cards' names in Vulkan's order: the SDK's vulkan_device index is a position in this list. Asked
    of the Vulkan loader (vulkan-1.dll / libvulkan.so.1) through ctypes, once; [] if there's no Vulkan. (From the 007 and Wanted: Weapons
    of Fate launchers, 7 Dec.)"""
    global _GPUS
    if _GPUS is not None:
        return _GPUS
    _GPUS = []
    try:
        import ctypes

        class InstanceInfo(ctypes.Structure):  # VkInstanceCreateInfo
            _fields_ = [("sType", ctypes.c_int), ("pNext", ctypes.c_void_p), ("flags", ctypes.c_uint32),
                        ("pApplicationInfo", ctypes.c_void_p), ("enabledLayerCount", ctypes.c_uint32),
                        ("ppEnabledLayerNames", ctypes.c_void_p), ("enabledExtensionCount", ctypes.c_uint32),
                        ("ppEnabledExtensionNames", ctypes.c_void_p)]
        vk = ctypes.WinDLL("vulkan-1.dll") if IS_WINDOWS else ctypes.CDLL("libvulkan.so.1")
        vk.vkCreateInstance.restype = ctypes.c_int
        vk.vkCreateInstance.argtypes = [ctypes.POINTER(InstanceInfo), ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        vk.vkEnumeratePhysicalDevices.restype = ctypes.c_int
        vk.vkEnumeratePhysicalDevices.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
        vk.vkGetPhysicalDeviceProperties.restype = None
        vk.vkGetPhysicalDeviceProperties.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        vk.vkGetPhysicalDeviceMemoryProperties.restype = None
        vk.vkGetPhysicalDeviceMemoryProperties.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        vk.vkDestroyInstance.restype = None
        vk.vkDestroyInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        info = InstanceInfo(sType=1)  # VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, no application info or extensions
        instance = ctypes.c_void_p()
        if vk.vkCreateInstance(ctypes.byref(info), None, ctypes.byref(instance)) != 0:
            return _GPUS
        try:
            count = ctypes.c_uint32(0)
            vk.vkEnumeratePhysicalDevices(instance, ctypes.byref(count), None)
            devices = (ctypes.c_void_p * count.value)()
            vk.vkEnumeratePhysicalDevices(instance, ctypes.byref(count), devices)
            for i in range(count.value):
                props = ctypes.create_string_buffer(4096)  # VkPhysicalDeviceProperties is 824 bytes
                vk.vkGetPhysicalDeviceProperties(devices[i], props)
                # deviceName: char[256] after apiVersion, driverVersion, vendorID, deviceID, deviceType.
                name = props.raw[20:276].split(b"\0", 1)[0].decode("utf-8", "replace").strip()
                _GPUS.append(name)
                # Its video memory (the Play page): the biggest device-local heap (VkPhysicalDeviceMemoryProperties:
                # 32 memory types of 8 bytes after their count, then the heap count and 16 heaps of 16 bytes).
                memory = ctypes.create_string_buffer(1024)
                vk.vkGetPhysicalDeviceMemoryProperties(devices[i], memory)
                heaps = int.from_bytes(memory.raw[260:264], "little")
                vram = max([int.from_bytes(memory.raw[264 + 16 * h:272 + 16 * h], "little")
                            for h in range(min(heaps, 16))
                            if int.from_bytes(memory.raw[272 + 16 * h:276 + 16 * h], "little") & 1] or [0])
                _GPU_DETAILS.append((name, int.from_bytes(props.raw[16:20], "little"), vram))
        finally:
            vk.vkDestroyInstance(instance, None)
    except (OSError, AttributeError, ValueError, TypeError):
        pass
    return _GPUS


def game_gpu(choice):
    """(name, video memory in bytes) of the card the game will use: the one picked, else the SDK's Auto pick (the
    first dedicated card, else the first); None without Vulkan. (From the 007 launcher, 13 Dec.)"""
    vulkan_gpus()
    if not _GPU_DETAILS:
        return None
    picked = next((d for d in _GPU_DETAILS if d[0] == choice), None) if choice != "Auto" else None
    picked = picked or next((d for d in _GPU_DETAILS if d[1] == 2), _GPU_DETAILS[0])  # 2: a discrete GPU
    return picked[0], picked[2]


def gpu_index(name):
    """The vulkan_device for a card saved by name (names survive a card being added or removed; indices don't):
    -1 (the SDK's pick: a dedicated card first) for Auto or a card that isn't there now."""
    gpus = vulkan_gpus() if name and name != "Auto" else []
    return gpus.index(name) if name in gpus else -1


def game_cvars(s, screen=None) -> dict:
    """The runtime settings (cvars) the launcher owns, with explicit values, defaults included, so a setting
    turned back to its default here also replaces an older value in tbc.toml. Key binds only with keyboard and
    mouse on (with a controller they do nothing, and a hand-made set is left alone)."""
    c = {}
    ultrawide = is_ultrawide(s["resolution"])
    c["aspect_ratio"] = RES_SIZE[s["resolution"]][0] / RES_SIZE[s["resolution"]][1] if ultrawide else 0.0
    # Always explicit: the runtime's own default is fullscreen. Borderless is the runtime's full screen at the desktop's
    # resolution; Fullscreen its exclusive mode, which switches the screen to the output resolution.
    full = s.get("display_mode") != "Windowed"
    c["vulkan_device"] = gpu_index(s.get("gpu"))  # the graphics card (user, 7 Dec, as the 007 launcher)
    c["monitor"] = int(s.get("monitor", 0))  # the screen the game opens on (user, 12 Dec, as the Wanted launcher)
    c["fullscreen"] = full
    c["fullscreen_exclusive"] = s.get("display_mode") == "Fullscreen"
    # --resolution (a preset) also sizes the window, so a 4K preset fills the screen even when windowed: used
    # full screen only; otherwise the game's output size and the window size are set separately.
    c["resolution"] = RES_FLAG[s["resolution"]] if full and not ultrawide and s["resolution"] in RES_FLAG \
        else ""
    if ultrawide or (not full and s["resolution"] in RES_SIZE):
        c["video_mode_width"], c["video_mode_height"] = RES_SIZE[s["resolution"]]
    else:
        c["video_mode_width"], c["video_mode_height"] = 1280, 720  # the runtime's defaults
    c["window_width"], c["window_height"] = (0, 0) if full else window_size(s, screen)
    c["present_effect"] = UPSCALE_FLAG.get(s.get("upscale"), "bilinear") if IS_WINDOWS else "bilinear"
    # Guest vsync (the plugin's imitation of the Xbox 360 vblank): off, with tbc.exe's own frame limiter holding the
    # frame rate. (Until 0.3.6 the launcher's "Original Xbox 360 frame pacing" turned it on: slower, and removed.)
    c["vsync"] = False
    # Display VSync: the Vulkan presenter picks the first present mode allowed of immediate (tears), mailbox (no
    # tearing, drops frames) and FIFO (waits for the display). VSync on allows neither of the first two, so it waits
    # for the display; off allows both, so presents don't stall the graphics queue the emulation uses. (Until 0.3.6
    # this was Xenos's --d3d12_allow_variable_refresh_rate_and_tearing, which the native renderer ignores.)
    tearing = not s["vsync"]
    c["vulkan_allow_present_mode_immediate"] = tearing
    c["vulkan_allow_present_mode_mailbox"] = tearing
    c["frame_rate"] = FPS_MODE[s["fps"]][0]
    counter = s.get("fps_counter", "Off")
    c["show_fps"] = counter != "Off"
    c["show_fps_detail"] = counter.startswith("Detailed")
    c["achievement_popups"] = bool(s.get("achievement_popups", True))
    c["discord_presence"] = bool(s.get("discord_presence", True))
    # Controller vibration: src/vibration.cpp scales the game's rumble; at 0 the runtime's own switch turns it
    # off as well (rexglue InputSystem zeroes every rumble at XamInputSetState).
    strength = int(s.get("vibration_strength", 100))
    c["vibration_strength"] = strength
    c["vibration"] = strength > 0
    c["user_language"] = LANGUAGES.get(s.get("language"), 1)
    c["brightness"] = int(s.get("brightness", 100)) / 100  # the native renderer's last pass
    c["audio_maxqframes"] = AUDIO_FRAMES.get(s.get("audio_buffer"), 8)
    # Speaker setup, dialogue boost, mute in the background (src/audio_options.cpp, as the 007 port's).
    c["speakers"] = SPEAKERS_CVAR.get(s.get("speakers"), "auto")
    c["dialogue_boost"] = bool(s.get("dialogue_boost"))
    c["background_mute"] = bool(s.get("background_mute", True))
    kbm = bool(s.get("kbm"))  # keyboard and mouse alone
    auto = bool(s.get("auto_input")) and not kbm  # Auto: keyboard and mouse and controllers together
    mouse = kbm or auto  # the keyboard and mouse driver is on
    # Fight prompts show light / heavy attack on RT / LT (R2 / L2) instead of X / Y (keyboard_prompts.cpp), to
    # match the trigger bindings written to Xe-BourneInput.ini. In Auto it decides the controller's fight attacks;
    # unticked, the mouse buttons attack while the keyboard is in use (src/input_mode.cpp).
    c["pad_trigger_attacks"] = bool(s.get("trigger_attacks")) and not kbm
    # Keyboard and mouse only: no controller driver. The config this mode writes (fight attacks off X / Y and onto
    # the triggers, 6x camera turn rates for mouse look) would make a controller misbehave, and the prompts show keys.
    # Auto keeps the controllers and the game's own config.
    c["input_backend"] = "none" if kbm else "sdl"
    c["mnk_mode"] = mouse
    c["mnk_mouse"] = mouse
    c["input_auto"] = auto
    # The controller's buttons in the prompts: Xbox / PS as picked, else the connected pad's (keyboard_prompts.cpp).
    c["pad_prompts"] = PAD_PROMPTS.get(s.get("input_device"), "auto")
    sens = int(s.get("mouse_sensitivity", 100)) / 100
    c["mnk_sensitivity"] = sens if mouse else 1.0
    # Mouse movement starts just past the game's stick dead zone (the value written to Xe-BourneInput.ini), so slow
    # aiming isn't swallowed by it. Needs SDK patch 0004; a stock SDK ignores it.
    c["mnk_mouse_deadzone"] = int(s["deadzone"]) / 100 if mouse else 0.0
    # Mouse look: the sensitivity slider's 100% is 2.0 (0.022 degrees a count x 2); aiming (over the shoulder, from
    # cover) a percentage of it; the full-stick turn rate the camera edit gives the game (65 degrees a second x the
    # factor); direct: the mouse's movement goes straight into the camera's angles (unticked: a right-stick push).
    # Auto: the game's own camera rates (no mouse edit in its config), so the stick method's full rate is the game's
    # 65 and mouse look is always direct.
    c["mouse_look_sensitivity"] = 2 * sens if mouse else 2.0
    c["mouse_look_aim_sensitivity"] = int(s.get("aim_sensitivity", 100)) / 100 if mouse else 1.0
    c["mouse_look_full_rate"] = float(65 * MOUSE_RATE_FACTOR) if kbm else 65.0 if auto else 390.0
    c["mouse_look_direct"] = bool(s.get("mouse_look_direct", True)) or not kbm
    c["mouse_look"] = bool(s.get("mouse_look", True)) or not kbm
    c["mouse_look_invert_y"] = bool(s.get("mouse_invert")) and mouse  # mouse up looks down (src/mouse_look.cpp)
    # Auto: the config's camera smoothing is the stick's (0.2 x Stick camera smoothing, as _edit_camera_for_stick
    # writes it); while keyboard and mouse is in use mouse_look.cpp scales the active smoother's SmoothTime to Mouse
    # camera smoothing. auto_camera_smooth_time is the config's value of most smoothers (to find the field).
    stick_pct = int(s.get("stick_smoothing", 100))
    stick_f = max(stick_pct / 100, MIN_SMOOTHING) if stick_pct != 100 else 1.0
    mouse_f = max(int(s.get("mouse_smoothing", 10)) / 100, MIN_SMOOTHING)
    c["auto_camera_smooth_time"] = float(f"{0.2 * stick_f:g}")
    c["auto_mouse_smoothing"] = round(mouse_f / stick_f, 6) if auto else 1.0
    # Fight prompts show light / heavy attack as [LMB] / [RMB] (keyboard_prompts.cpp), to match the trigger bindings.
    c["keyboard_mouse_attacks"] = mouse
    if mouse:
        for name, keys in kbm_binds(s).items():
            c[name] = keys or "F24"  # unbound: park it on a key keyboards don't have (empty = the SDK's default)
    return c


def toml_literal(value) -> str:
    """A value as tbc.toml writes it: true/false, whole numbers, decimals with a point, quoted strings."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        text = f"{value:.6g}"
        return text if any(ch in text for ch in ".en") else text + ".0"
    return json.dumps(str(value))


_TOML_LINE = re.compile(r'^\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$')


def _toml_value(text: str):
    """The value of a top-level `name = value` line (what the runtime's settings save writes), or None."""
    text = text.strip()
    if text.startswith('"'):
        try:
            return json.JSONDecoder().raw_decode(text)[0]
        except ValueError:
            return None
    if text.startswith("'"):
        end = text.find("'", 1)
        return text[1:end] if end > 0 else None
    text = text.split("#", 1)[0].strip()
    if text in ("true", "false"):
        return text == "true"
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return None


# A TOML basic string's escapes, matched in order: group 1 is a backslash starting none of them (\T in D:\The_...).
_TOML_ESCAPE = re.compile(r'\\(?:[btnfr"\\]|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8})|(\\)')


def repair_toml_line(line: str):
    """A top-level `name = "..."` line with invalid escapes, rewritten with the string escaped, or None if the line
    is fine. Up to 0.3.8 the game's debug menu saved Windows paths unescaped (log_file = "D:\\Games\\...", SDK patch
    0019 fixes that), so the whole tbc.toml failed to parse and the game ignored every setting in it (keyboard and
    mouse, the debug menu's own changes, windowed mode: GitHub issue 24)."""
    line_match = _TOML_LINE.match(line)
    if not line_match or line.lstrip().startswith("#"):
        return None
    text = line_match.group(2)
    if len(text) < 2 or not text.startswith('"') or text.startswith('"""'):
        return None
    end = text.rfind('"')
    if end <= 0 or not any(m.group(1) for m in _TOML_ESCAPE.finditer(text[1:end])):
        return None
    return f"{line_match.group(1)} = {toml_literal(text[1:end])}" + (" " + text[end + 1:].strip() if text[end + 1:].strip() else "")


# Which runtime settings (tbc.toml) each launcher setting sets: a launcher setting touched since the last Play
# (TOUCHED) has its runtime settings written at Play, even if it was set back to the same value (clicking a setting
# is the way to make the game use it again after the debug menu changed it), and a runtime setting kept from
# tbc.toml is shown under the launcher setting it belongs to.
_DISPLAY_CVARS = ("aspect_ratio", "fullscreen", "fullscreen_exclusive", "resolution", "video_mode_width",
                  "video_mode_height", "window_width", "window_height")
_INPUT_CVARS = ("input_backend", "mnk_mode", "mnk_mouse", "mnk_sensitivity", "mnk_mouse_deadzone",
                "mouse_look_sensitivity", "mouse_look_aim_sensitivity", "mouse_look_full_rate", "mouse_look_direct",
                "mouse_look", "mouse_look_invert_y", "keyboard_mouse_attacks", "pad_trigger_attacks", "input_auto",
                "auto_camera_smooth_time", "auto_mouse_smoothing", "pad_prompts")
LAUNCHER_CVARS = {
    "monitor": ("monitor",),
    "display_mode": _DISPLAY_CVARS,
    "gpu": ("vulkan_device",),
    "speakers": ("speakers",),
    "dialogue_boost": ("dialogue_boost",),
    "background_mute": ("background_mute",),
    "mouse_invert": _INPUT_CVARS,
    "screen_ratio": _DISPLAY_CVARS,
    "resolution": _DISPLAY_CVARS,
    "upscale": ("present_effect",),
    "vsync": ("vulkan_allow_present_mode_immediate", "vulkan_allow_present_mode_mailbox"),
    "fps": ("frame_rate",),
    "fps_counter": ("show_fps", "show_fps_detail"),
    "achievement_popups": ("achievement_popups",),
    "discord_presence": ("discord_presence",),
    "vibration_strength": ("vibration", "vibration_strength"),
    "language": ("user_language",),
    "brightness": ("brightness",),
    "audio_buffer": ("audio_maxqframes",),
    "trigger_attacks": ("pad_trigger_attacks",),
    "input_device": _INPUT_CVARS + tuple(name for name, _, _ in KBM_BINDS),
    "mouse_sensitivity": ("mnk_sensitivity", "mouse_look_sensitivity"),
    "deadzone": ("mnk_mouse_deadzone",),
    "aim_sensitivity": ("mouse_look_aim_sensitivity",),
    "mouse_look": ("mouse_look",),
    "mouse_look_direct": ("mouse_look_direct",),
    "mouse_smoothing": ("auto_camera_smooth_time", "auto_mouse_smoothing"),
    "stick_smoothing": ("auto_camera_smooth_time", "auto_mouse_smoothing"),
}
# Launcher settings touched since the last Play (module level: kept when the window is drawn again in another
# language), and whether "Use the launcher's settings" asked for all of them to be written at the next Play.
TOUCHED = set()
FORCE_ALL = {"on": False}


def touched_cvars(keys) -> set:
    return {name for key in keys for name in LAUNCHER_CVARS.get(key, ())}


# Runtime settings set together by one launcher setting: a change to any of them counts as a change to all (so
# switching the FPS counter from Detailed to FPS also writes show_fps, which a debug-menu save may have left out).
CVAR_GROUPS = [
    ("show_fps", "show_fps_detail"),
    ("vibration", "vibration_strength"),
    ("vulkan_allow_present_mode_immediate", "vulkan_allow_present_mode_mailbox"),
    ("aspect_ratio", "fullscreen", "fullscreen_exclusive", "resolution", "video_mode_width", "video_mode_height",
     "window_width", "window_height"),
    ("input_backend", "mnk_mode", "mnk_mouse", "mnk_sensitivity", "mnk_mouse_deadzone", "mouse_look_sensitivity",
     "mouse_look_aim_sensitivity", "mouse_look_full_rate", "mouse_look_direct", "mouse_look", "mouse_look_invert_y",
     "keyboard_mouse_attacks", "pad_trigger_attacks", "input_auto", "auto_camera_smooth_time", "auto_mouse_smoothing",
     "pad_prompts"),
]


def sync_game_toml(path: Path, wanted: dict, state: dict, force=(), write=True):
    """Put the launcher's settings into tbc.toml, the runtime's settings file next to tbc.exe, which it reads at
    start and its debug menu saves to. The most recent change wins:
    - a setting changed in tbc.toml since the last sync (by hand, or from the debug menu) is kept, and stays
      kept at later syncs, until the launcher's own setting for it is changed;
    - a setting changed in the launcher since the last sync is written, with the others in its CVAR_GROUPS group,
      and so are the settings in `force` (touched in the launcher, or all with "Use the launcher's settings");
    - a setting missing from the file is written if the launcher's setting changed since the last sync, or the
      file is new; otherwise it was removed from the file since the last sync, and stays out (the debug menu's
      save leaves out settings at their defaults, so a setting changed back to its default there is missing:
      re-adding it would undo that change).
    Everything else in the file is kept as it is.

    `state` (settings key "toml_written") is the last sync's {"launcher": what the launcher wanted, "file": what
    the file then held}, as TOML literals (a setting left out of the file has no "file" entry). Returns (new
    state, kept, defaulted): `kept` names the settings whose value in tbc.toml isn't the launcher's, `defaulted`
    the ones left out of it (the game's default). The debug menu's save leaves out every setting at its default,
    not just the ones changed there, so `defaulted` is mostly settings whose launcher value is the default anyway:
    the launcher shows only how many. With write=False the file isn't changed (what Play would do, for the
    settings tabs' notes)."""
    if state and "launcher" not in state:  # a test build's flat {name: file value}: the launcher unchanged since
        state = {"launcher": {k: toml_literal(v) for k, v in wanted.items() if k in state}, "file": state}
    last_launcher, last_file = (state or {}).get("launcher", {}), (state or {}).get("file", {})
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        existed = True
    except FileNotFoundError:
        lines, existed = [], False
    table = next((i for i, line in enumerate(lines) if line.lstrip().startswith("[")), len(lines))
    for i in range(len(lines)):  # tables too: one bad line anywhere fails the whole file
        fixed = repair_toml_line(lines[i])
        if fixed is not None:
            lines[i] = fixed
    found = {}
    for i in range(table):
        m = _TOML_LINE.match(lines[i])
        if m and not lines[i].lstrip().startswith("#"):
            found[m.group(1)] = (i, _toml_value(m.group(2)))
    new_launcher, new_file, kept, added, defaulted = {}, {}, [], [], []
    changed = {name for name, value in wanted.items()
               if name not in last_launcher or toml_literal(value) != last_launcher[name]} | set(force)
    for group in CVAR_GROUPS:
        if changed & set(group):
            changed |= set(group)
    for name, value in wanted.items():
        want = toml_literal(value)
        new_launcher[name] = want
        launcher_changed = name in changed
        if name not in found and existed and not launcher_changed:
            defaulted.append(name)  # removed from tbc.toml since the last sync (at its default in the debug menu)
            continue
        if name not in found or found[name][1] is None:
            if name in found:
                lines[found[name][0]] = f"{name} = {want}"
            else:
                added.append(f"{name} = {want}")
            new_file[name] = want
            continue
        index, current = found[name]
        have = toml_literal(current)
        if launcher_changed or have == want:
            if have != want:
                lines[index] = f"{name} = {want}"
            new_file[name] = want
        else:
            new_file[name] = have  # changed in tbc.toml (now or before), not in the launcher since: keep it
            kept.append(name)
    if added:
        head = lines[:table]
        if not head:
            head = ["# Runtime settings. The launcher writes its own settings here; a setting changed here (or from",
                    "# the game's debug menu) is kept until it's changed again in the launcher."]
        lines = head + added + lines[table:]
    if write:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"launcher": new_launcher, "file": new_file}, kept, defaulted


def game_env(s):
    """Environment settings for the game: the native renderer takes its render resolution
    from BOTS_GFX_RENDER_SCALE (it ignores --resolution_scale)."""
    env = {}
    # A hair over the exact scale, so 1600 / 720 gives 1600 lines rather than 1599.
    k = scale_factor(s["render_scale"])
    env["BOTS_GFX_RENDER_SCALE"] = f"{k:g}" if k in (1, 1.5, 2, 3) else f"{k + 1e-6:.6f}"
    # FXAA in the native renderer's last pass (native-plugin/patches/0010), or SMAA before it (0037). Both always
    # set, so a value left in the environment can't override the launcher.
    env["BOTS_GFX_FXAA"] = "1" if s.get("aa") == "FXAA" else "0"
    env["BOTS_GFX_SMAA"] = "1" if s.get("aa") == "SMAA" else "0"
    # The renderer's status lines (native-plugin/patches/0038): every 600 frames (10 s at 60 FPS) with Detailed logs,
    # else every 3600 (a minute). They were most of a long session's log.
    env["BOTS_GFX_STATS_FRAMES"] = "600" if s.get("detailed_logs") else "3600"
    # Graphics crash checks: the renderer places a checkpoint before each draw and the driver tracks shaders and
    # resources, so after a GPU reset (TDR) the crash report says which draw the card stopped on (NVIDIA; RTX 50
    # series resets, Dec 2026). Always set, so a value left in the environment can't override the launcher.
    env["BOTS_GFX_CRASH_DIAG"] = "1" if s.get("crash_checks") else "0"
    aniso = ANISOTROPY.get(s.get("texture_filtering"), 0)
    if aniso:
        env["BOTS_GFX_FORCE_ANISO"] = str(aniso)
    # Render threads (RENDER_THREADS; native-plugin/patches 0022, 0025 and 0027, from the 007 port): 2 hands the
    # Vulkan recording to a worker thread, 3 also splits big texture copies with a second worker, 4 also does big
    # guest-memory upload copies on a third. Always set, 1 or 0, so a value left in the environment can't override
    # the launcher.
    threads = render_thread_count(s.get("render_threads"))
    env["BOTS_GFX_RECORD_THREAD"] = "1" if threads >= 2 else "0"
    env["BOTS_GFX_WORKER"] = "1" if threads >= 3 else "0"
    env["BOTS_GFX_UPLOAD_WORKER"] = "1" if threads >= 4 else "0"
    return env


# --------------------------------------------------------------------------
# UI
# --------------------------------------------------------------------------

def link_button(parent, text, cmd):
    """A small amber button with dark text: the key binds window's Full page with notes."""
    return tk.Button(parent, text=text, command=cmd, font=("Segoe UI", 9), fg=ON_ACCENT, bg=ACCENT,
                     activebackground=ACCENT_HOVER, activeforeground=ON_ACCENT, bd=0, padx=10, pady=3, cursor="hand2")


def text_link(parent, text, cmd, bg=None, font=("Segoe UI", 9)):
    """A link in the text: amber, the hand cursor, lighter under the mouse."""
    label = tk.Label(parent, text=text, font=font, fg=ACCENT, bg=bg or PANEL, cursor="hand2")
    label.bind("<Button-1>", lambda _e: cmd())
    label.bind("<Enter>", lambda _e: label.configure(fg=ACCENT_HOVER))
    label.bind("<Leave>", lambda _e: label.configure(fg=ACCENT))
    return label


def wrapping(label, width=660):
    """A label whose text wraps at a fixed width (the window has a fixed size; wrapping at whatever width the layout
    gave the label could keep the layout changing for ever, the 007 launcher found on 13 Dec)."""
    label.configure(anchor="w", justify="left", wraplength=width)
    return label


# The launcher's layout since 14 Dec (user, after the 007 launcher's of 13 Dec; mockup: the design canvas "Bourne
# launcher: new layout"): a sidebar (the title, Play, Settings, Saves, Achievements, Credits, the version), the page
# on a card beside it, and a footer with the status, "Close launcher when the game starts" and Play. Settings has
# underlined tabs, a search box and one column of rows: a setting's name with its description always shown, its
# control on the right. On/off settings are Disabled | Enabled segments (user, 12 Dec), not switches; the footer's
# "Close launcher" stays a switch. Settings are saved as they change (no Save button).
NAV = ("Play", "Settings", "Saves", "Achievements", "Credits")
SETTINGS_TABS = ("Game setup", "Display", "Graphics", "Audio", "Camera", "Controls", "Key binds")
HEADING_FONT = ("Bahnschrift SemiBold", 24)
SECTION_FONT = ("Bahnschrift SemiBold", 10)
NAME_FONT = ("Segoe UI Semibold", 11)
DESC_FONT = ("Segoe UI", 9)
CONTROL_FONT = ("Segoe UI", 9)
SIDEBAR_WIDTH = 214
# The width of a settings row: the window (1000) less the sidebar, the card's margins and the scroll bar.
ROW_WIDTH = 680
# A segmented control (all the choices side by side) up to this many choices and characters, else a drop-down.
SEGMENT_COUNT, SEGMENT_CHARS = 5, 34
LINE = FIELD_BG          # the lines between rows
EDGE_HOVER = "#4a5a76"   # a search tab with no matches
TRACK_OFF = "#2c3748"    # a switch that's off, a slider's empty trough
READY = "#7fbf6a"        # the status dot when all's well


def round_rect(canvas, x0, y0, x1, y1, r, **kw):
    """A rectangle with round corners on a canvas (a smoothed polygon)."""
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    points = (x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
              x0, y1 - r, x0, y0 + r, x0, y0)
    return canvas.create_polygon(points, smooth=True, **kw)


def nav_icon(canvas, name, x, y, colour):
    """The sidebar's icons (16 px, as the mockup's): play, sliders, a page, a cup, an i in a circle."""
    def line(*points, **kw):
        canvas.create_line(*[p + (x if i % 2 == 0 else y) for i, p in enumerate(points)], fill=colour, width=1.5,
                           capstyle="round", joinstyle="round", **kw)
    if name == "Play":
        canvas.create_polygon(x + 4, y + 2.5, x + 13, y + 8, x + 4, y + 13.5, fill=colour, outline="")
    elif name == "Settings":
        for row, knob in ((4, 10), (8, 5), (12, 11)):
            line(2, row, 14, row)
            canvas.create_oval(x + knob - 2, y + row - 2, x + knob + 2, y + row + 2, fill=BG, outline=colour,
                               width=1.5)
    elif name == "Saves":
        line(4, 1.5, 9.5, 1.5, 12.5, 4.5, 12.5, 14.5, 4, 14.5, 4, 1.5)
        line(6.5, 8, 10.5, 8)
        line(6.5, 11, 10.5, 11)
    elif name == "Achievements":
        line(4.5, 2, 11.5, 2, 11.5, 6, 10, 8.5, 8, 9.5, 6, 8.5, 4.5, 6, 4.5, 2)
        line(8, 9.5, 8, 12)
        line(5.5, 14, 10.5, 14)
    else:
        canvas.create_oval(x + 2, y + 2, x + 14, y + 14, outline=colour, width=1.5)
        line(8, 7.2, 8, 11.5)
        line(8, 4.8, 8, 5.2)


class NavItem(tk.Canvas):
    """A sidebar item: its icon and name; a lighter rounded box behind the open one (and under the mouse)."""

    def __init__(self, parent, name, text, command):
        self.font = tkfont.Font(parent, font=("Segoe UI", 11))
        self.font_open = tkfont.Font(parent, font=("Segoe UI Semibold", 11))
        height = self.font.metrics("linespace") + 18
        super().__init__(parent, height=height, width=SIDEBAR_WIDTH - 28, bg=BG, highlightthickness=0, bd=0,
                         cursor="hand2", takefocus=1)
        self.name, self.text, self.command = name, text, command
        self.on = self.hover = self.focused = False
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<Enter>", lambda _e: self._set(hover=True))
        self.bind("<Leave>", lambda _e: self._set(hover=False))
        self.bind("<FocusIn>", lambda _e: self._set(focused=True))
        self.bind("<FocusOut>", lambda _e: self._set(focused=False))
        for key in ("<Button-1>", "<space>", "<Return>"):
            self.bind(key, lambda _e: (self.command(), "break")[1])

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.draw()

    def set_open(self, on):
        self._set(on=on)

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), int(self["height"])
        if w <= 1:
            return
        if self.on or self.hover:
            round_rect(self, 0, 0, w - 1, h - 1, 8, fill=FIELD_BG if self.on else TAB_OFF_HOVER, outline="")
        if self.focused:
            round_rect(self, 1, 1, w - 2, h - 2, 8, fill="", outline=ACCENT_HOVER)
        nav_icon(self, self.name, 14, h // 2 - 8, ACCENT if self.on else DIM)
        self.create_text(42, h // 2, text=self.text, anchor="w", fill=FG if self.on else DIM,
                         font=self.font_open if self.on else self.font)


class PillButton(tk.Canvas):
    """A button with round corners. style: "field" (the controls' face), "accent" (amber, Play) or "outline" (a thin
    border). Click, or Space/Return when it has the keyboard. radius: the corners (Play is a full pill)."""

    def __init__(self, parent, text, command, bg, style="field", font=CONTROL_FONT, padx=14, pady=7, icon=None,
                 radius=8):
        self.font = tkfont.Font(parent, font=font)
        self.text, self.command, self.style, self.icon, self.radius = text, command, style, icon, radius
        self.padx, self.pady = padx, pady
        self.hover = self.focused = False
        width, height = self._size()
        super().__init__(parent, width=width, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2",
                         takefocus=1)
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<Enter>", lambda _e: self._set(hover=True))
        self.bind("<Leave>", lambda _e: self._set(hover=False))
        self.bind("<FocusIn>", lambda _e: self._set(focused=True))
        self.bind("<FocusOut>", lambda _e: self._set(focused=False))
        self.bind("<ButtonRelease-1>", lambda _e: (self.command(), "break")[1])
        for key in ("<space>", "<Return>"):
            self.bind(key, lambda _e: (self.command(), "break")[1])

    def _size(self):
        icon = 24 if self.icon else 0
        return self.font.measure(self.text) + 2 * self.padx + icon, self.font.metrics("linespace") + 2 * self.pady

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1:
            w, h = self._size()
        if self.style == "accent":
            fill, outline, colour = ACCENT_HOVER if self.hover else ACCENT, "", ON_ACCENT
        elif self.style == "outline":
            fill, outline, colour = FIELD_BG if self.hover else self["bg"], BORDER, FG
        else:
            fill, outline, colour = FIELD_BG if self.hover else BG, BORDER, FG
        round_rect(self, 0, 0, w - 1, h - 1, self.radius, fill=fill, outline=outline)
        if self.focused:
            round_rect(self, 1, 1, w - 2, h - 2, self.radius, fill="",
                       outline=ACCENT_HOVER if self.style != "accent" else ON_ACCENT)
        x = w // 2
        if self.icon == "play":
            text_w = self.font.measure(self.text)
            left = (w - text_w - 24) // 2
            self.create_polygon(left, h / 2 - 6, left + 11, h / 2, left, h / 2 + 6, fill=colour, outline="")
            x = left + 24 + text_w // 2
        self.create_text(x, h // 2, text=self.text, fill=colour, font=self.font)


class Segmented(tk.Canvas):
    """A setting's few choices side by side on one rounded field, the chosen one lit in amber. current() gives the
    chosen index, choose(i) picks one; redrawn when var changes. Left/Right when it has the keyboard. set_labels()
    replaces the choices (output and render resolutions follow the screen ratio)."""

    def __init__(self, parent, bg, labels, current, choose, var):
        self.font = tkfont.Font(parent, font=CONTROL_FONT)
        self.bold = tkfont.Font(parent, font=CONTROL_FONT + ("bold",))
        self.current, self.choose = current, choose
        height = self.font.metrics("linespace") + 18
        super().__init__(parent, width=10, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2",
                         takefocus=1)
        self.hover, self.focused = None, False
        self.bind("<Motion>", lambda e: self._hover(self._at(e.x)))
        self.bind("<Leave>", lambda _e: self._hover(None))
        self.bind("<FocusIn>", lambda _e: self._focus(True))
        self.bind("<FocusOut>", lambda _e: self._focus(False))
        self.bind("<Button-1>", self._click)
        self.bind("<Left>", lambda _e: self._step(-1))
        self.bind("<Right>", lambda _e: self._step(1))
        var.trace_add("write", lambda *_: self.draw())
        self.set_labels(labels)

    def set_labels(self, labels):
        self.labels = list(labels)
        self.widths = [self.bold.measure(x) + 24 for x in self.labels]
        self.configure(width=sum(self.widths) + 6 + 2 * (len(self.labels) - 1))
        self.draw()

    def _at(self, x):
        left = 3
        for i, w in enumerate(self.widths):
            if left <= x < left + w + 2:
                return i
            left += w + 2
        return None

    def _hover(self, i):
        if i != self.hover:
            self.hover = i
            self.draw()

    def _focus(self, on):
        self.focused = on
        self.draw()

    def _click(self, e):
        i = self._at(e.x)
        if i is not None and i != self.current():
            self.choose(i)
        self.focus_set()
        return "break"

    def _step(self, d):
        i = max(0, min(len(self.labels) - 1, self.current() + d))
        if i != self.current():
            self.choose(i)
        return "break"

    def draw(self):
        try:
            self.delete("all")
        except tk.TclError:
            return
        w, h = int(self["width"]), int(self["height"])
        round_rect(self, 0, 0, w - 1, h - 1, 7, fill=BG, outline=ACCENT_HOVER if self.focused else BG)
        lit = self.current()
        x = 3
        for i, (label, bw) in enumerate(zip(self.labels, self.widths)):
            if i == lit:
                round_rect(self, x, 3, x + bw, h - 4, 5, fill=ACCENT, outline="")
            elif i == self.hover:
                round_rect(self, x, 3, x + bw, h - 4, 5, fill=FIELD_BG, outline="")
            self.create_text(x + bw / 2, h / 2, text=label, fill=ON_ACCENT if i == lit else (FG if i == self.hover
                                                                                             else DIM),
                             font=self.bold if i == lit else self.font)
            x += bw + 2


class Dropdown(tk.Canvas):
    """A drop-down on a rounded field: the chosen label and a chevron; a click opens the list just under it. Up/Down
    change it and Space/Return open the list when it has the keyboard. set_labels() replaces the choices."""

    WIDTH = 170

    def __init__(self, parent, bg, labels, current, choose, var):
        self.font = tkfont.Font(parent, font=CONTROL_FONT)
        self.current, self.choose = current, choose
        height = self.font.metrics("linespace") + 18
        super().__init__(parent, width=self.WIDTH, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2",
                         takefocus=1)
        self.hover = self.focused = False
        self.bind("<Enter>", lambda _e: self._set(hover=True))
        self.bind("<Leave>", lambda _e: self._set(hover=False))
        self.bind("<FocusIn>", lambda _e: self._set(focused=True))
        self.bind("<FocusOut>", lambda _e: self._set(focused=False))
        self.bind("<Button-1>", self.open_list)
        for key in ("<space>", "<Return>"):
            self.bind(key, self.open_list)
        self.bind("<Up>", lambda _e: (self._pick(self.current() - 1), "break")[1])
        self.bind("<Down>", lambda _e: (self._pick(self.current() + 1), "break")[1])
        var.trace_add("write", lambda *_: self.draw())
        self.set_labels(labels)

    def set_labels(self, labels):
        self.labels = list(labels)
        self.configure(width=max(self.WIDTH, min(330, max([self.font.measure(x) for x in self.labels] or [0]) + 48)))
        self.draw()

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.draw()

    def _pick(self, i):
        if 0 <= i < len(self.labels) and i != self.current():
            self.choose(i)

    def draw(self):
        try:
            self.delete("all")
        except tk.TclError:
            return
        w, h = int(self["width"]), int(self["height"])
        round_rect(self, 0, 0, w - 1, h - 1, 7, fill=FIELD_BG if self.hover else BG,
                   outline=ACCENT_HOVER if self.focused else BORDER)
        i = self.current()
        self.create_text(12, h / 2, text=self.labels[i] if 0 <= i < len(self.labels) else "", anchor="w", fill=FG,
                         font=self.font)
        x, y = w - 18, h / 2
        self.create_line(x - 4, y - 2, x, y + 2, x + 4, y - 2, fill=DIM, width=1.6, capstyle="round",
                         joinstyle="round")

    def open_list(self, _=None):
        """The choices in a borderless window as wide as the field, just under it (above it when it wouldn't fit on
        the screen), the current one lit. A click picks; a click outside or Escape closes it."""
        self.focus_set()
        popup = tk.Toplevel(self)
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        frame = tk.Frame(popup, bg=BORDER, padx=1, pady=1)
        frame.pack(fill="both", expand=True)
        inner = tk.Frame(frame, bg=BG, pady=4)
        inner.pack(fill="both", expand=True)
        rows, lit = [], [self.current()]

        def paint():
            for j, row in enumerate(rows):
                on = j == lit[0]
                row.config(bg=ACCENT if on else BG, fg=ON_ACCENT if on else FG)

        def close(_=None):
            if popup.winfo_exists():
                popup.grab_release()
                popup.destroy()
            if self.winfo_exists():
                self.focus_set()
            return "break"

        def choose_row(j):
            close()
            self._pick(j)
            return "break"

        for j, label in enumerate(self.labels):
            row = tk.Label(inner, text=label, font=CONTROL_FONT, anchor="w", padx=12, pady=5, cursor="hand2")
            row.pack(fill="x", padx=4)
            row.bind("<Enter>", lambda _, j=j: (lit.__setitem__(0, j), paint()))
            row.bind("<ButtonRelease-1>", lambda _, j=j: choose_row(j))
            rows.append(row)
        paint()

        def outside(event):
            inside = popup.winfo_containing(event.x_root, event.y_root)
            if inside is None or inside.winfo_toplevel() is not popup:
                close()

        def move(step):
            lit[0] = max(0, min(len(rows) - 1, lit[0] + step))
            paint()
            return "break"

        popup.bind("<Button-1>", outside)
        popup.bind("<Escape>", close)
        popup.bind("<Up>", lambda _: move(-1))
        popup.bind("<Down>", lambda _: move(1))
        popup.bind("<Return>", lambda _: choose_row(lit[0]))
        popup.update_idletasks()
        width, height = self.winfo_width(), popup.winfo_reqheight()
        x, y = self.winfo_rootx(), self.winfo_rooty() + self.winfo_height() + 4
        if y + height > self.winfo_screenheight():
            y = self.winfo_rooty() - height - 4
        popup.geometry(f"{width}x{height}+{x}+{y}")
        popup.focus_set()
        popup.grab_set()
        return "break"


class Switch(tk.Canvas):
    """An on/off switch: amber with the knob on the right when on, grey with it on the left when off. Only the
    footer's "Close launcher when the game starts" (user, 12 Dec: it stays a switch)."""

    def __init__(self, parent, var, bg):
        super().__init__(parent, width=38, height=22, bg=bg, highlightthickness=0, bd=0, cursor="hand2", takefocus=1)
        self.var, self.focused = var, False
        for key in ("<Button-1>", "<space>", "<Return>"):
            self.bind(key, self.flip)
        self.bind("<FocusIn>", lambda _e: self._focus(True))
        self.bind("<FocusOut>", lambda _e: self._focus(False))
        var.trace_add("write", lambda *_: self.draw())
        self.draw()

    def _focus(self, on):
        self.focused = on
        self.draw()

    def flip(self, _=None):
        self.var.set(not self.var.get())
        self.focus_set()
        return "break"

    def draw(self):
        try:
            self.delete("all")
        except tk.TclError:
            return
        on = bool(self.var.get())
        round_rect(self, 0, 0, 37, 21, 11, fill=ACCENT if on else TRACK_OFF,
                   outline=ACCENT_HOVER if self.focused else "")
        x = 19 if on else 3
        self.create_oval(x, 3, x + 15, 18, fill=ON_ACCENT if on else FG, outline="")


class Group:
    """Rows of a settings page, one under another: the page itself, or a block in it that can be hidden (the
    controller's settings, the keyboard's). page is the SettingsPage its rows are searched with."""

    def __init__(self, frame, page):
        self.frame, self.page, self.next = frame, page, 0
        frame.columnconfigure(0, weight=1)

    def place(self, widget, **kw):
        widget.grid(row=self.next, column=0, sticky="ew", **kw)
        self.next += 1
        return widget


class SettingsPage(Group):
    """A page of setting rows in a scrolling area. items: its rows and headings, for the search."""

    def __init__(self, frame, name, canvas):
        super().__init__(frame, self)
        self.name, self.canvas = name, canvas
        self.items, self.keys, self.section = [], [], None


class SubTab(tk.Frame):
    """A Settings tab: its name over an amber underline when open. set_count(n) adds the search's matches."""

    def __init__(self, parent, text, command, size=11):
        super().__init__(parent, bg=PANEL, cursor="hand2")
        self.text, self.on, self.count, self.size = text, False, None, size
        self.label = tk.Label(self, text=text, font=("Segoe UI", size), fg=DIM, bg=PANEL, cursor="hand2")
        self.label.pack(pady=(0, 7))
        self.line = tk.Frame(self, bg=PANEL, height=3)
        self.line.pack(fill="x")
        for w in (self, self.label):
            w.bind("<Button-1>", lambda _e: command())
            w.bind("<Enter>", lambda _e: self.label.configure(fg=FG))
            w.bind("<Leave>", lambda _e: self.draw())

    def set_open(self, on):
        self.on = on
        self.draw()

    def set_count(self, n):
        self.count = n
        self.draw()

    def draw(self):
        text = self.text if self.count is None else f"{self.text} ({self.count})"
        faded = self.count == 0
        self.label.configure(text=text, fg=FG if self.on else (EDGE_HOVER if faded else DIM),
                             font=("Segoe UI Semibold", self.size) if self.on else ("Segoe UI", self.size))
        self.line.configure(bg=ACCENT if self.on else PANEL)


class SlimScrollbar(tk.Canvas):
    """A vertical scroll bar in the launcher's style, as in 007's launcher: a thin grey thumb on the panel's colour,
    lighter under the mouse, the accent colour while dragged; no arrows. Drop-in for ttk.Scrollbar: command=widget.yview,
    and the widget's yscrollcommand=bar.set. A click on the track pages up or down."""

    WIDTH = 12

    def __init__(self, parent, command, bg):
        super().__init__(parent, width=self.WIDTH, bg=bg, highlightthickness=0, bd=0)
        self.command, self.first, self.last = command, 0.0, 1.0
        self.hover, self.dragging = False, None
        self.thumb = self.create_rectangle(0, 0, 0, 0, width=0)
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self.draw()

    def draw(self):
        height = max(1, self.winfo_height())
        top = int(self.first * height)
        bottom = max(top + 24, int(self.last * height)) if self.last - self.first < 1 else height
        colour = ACCENT if self.dragging is not None else FOCUS if self.hover else BORDER
        self.coords(self.thumb, 3, top + 2, self.WIDTH - 3, min(height, bottom) - 2)
        self.itemconfigure(self.thumb, fill=colour)

    def _hover(self, on):
        self.hover = on
        self.draw()

    def _press(self, event):
        y = event.y / max(1, self.winfo_height())
        if self.first <= y <= self.last:
            self.dragging = y - self.first
        else:
            self.command("scroll", -1 if y < self.first else 1, "pages")
        self.draw()

    def _drag(self, event):
        if self.dragging is not None:
            self.command("moveto", event.y / max(1, self.winfo_height()) - self.dragging)

    def _release(self, _):
        self.dragging = None
        self.draw()


def resolution_label(value):
    """An output or render resolution on its button: its height ("1920×1080 (...)" is "1080p"); "4K" and the
    original stay as they are named (an ultrawide output too: the screen ratio above it says it's 21:9)."""
    if value == RESOLUTIONS[0]:
        return "720p"
    m = re.match(r"^(\d+)×(\d+)", value)
    if not m:
        return value
    return f"{m.group(2)}p"


def render_label(value):
    """A render resolution on its button: 16:9 ones by height as resolution_label ("1440p"); an ultrawide one "UW"
    and its height ("UW 1440p"), so a 21:9 list doesn't read like the 16:9 one."""
    m = re.match(r"^(\d+)×(\d+)", value)
    if m and int(m.group(1)) * 9 > int(m.group(2)) * 17:  # wider than 16:9
        return f"UW {m.group(2)}p"
    return resolution_label(value)


# Button texts for the settings shown as button groups: shorter than the saved values (which stay as they were,
# so existing settings keep working). Translated with tr_label.
CHOICE_LABELS = {
    "language": {"English": "EN", "German": "DE", "French": "FR", "Spanish": "ES", "Italian": "IT", "Russian": "RU"},
    "render_threads": {RENDER_THREADS[1]: "1"},
    "upscale": {UPSCALE[0]: "Bilinear", UPSCALE[1]: "FSR", UPSCALE[2]: "CAS"},
    "aa": {AA[0]: "Off", AA[1]: "FXAA", AA[2]: "SMAA"},
    "fps": {FPS[0]: "30", FPS[1]: "40", FPS[2]: "50", FPS[3]: "60", FPS[4]: "120", FPS[5]: "144", FPS[6]: "Unlimited"},
    "fps_counter": {FPS_COUNTER[0]: "Off", FPS_COUNTER[1]: "FPS", FPS_COUNTER[2]: "Detailed"},
    "input_device": {XBOX_DEVICE: "Xbox", PS_DEVICE: "PS", KBM_DEVICE: "KBM"},
    "texture_filtering": {TEXTURE_FILTERING[0]: "Original", TEXTURE_FILTERING[1]: "4x", TEXTURE_FILTERING[2]: "8x",
                          TEXTURE_FILTERING[3]: "16x"},
}

# The Credits tab: (name, what it gave the port, website or None), as in the README's Credits. Names aren't
# translated; the texts are.
CREDITS = [
    ("ReXGlue SDK", "The recompiler and runtime that turn the Xbox 360 game into a PC program, built from the Xenia "
                    "emulator.", "https://github.com/rexglue/rexglue-sdk"),
    ("Skullburglar", "The native Vulkan renderer, the crash reports and the leak scanner. BSD 3-Clause licence.",
     "https://github.com/nlwstein/skullburglar"),
    ("Xenia", "The Xbox 360 emulator the SDK's runtime comes from.", "https://xenia.jp"),
    ("Table Tennis PC", "The frame pacing approach. MIT licence.",
     "https://github.com/davidptrssvea/Table-Tennis-Rockstar-PC"),
    ("WetRecomp", "By nikolaygorb: the GPU-wait hook, display refresh matching and the XMA audio decoder fixes. MIT "
                  "licence.", "https://github.com/nikolaygorb/WetRecomp"),
    ("AMD FidelityFX", "FSR 1 upscaling and CAS sharpening.", "https://gpuopen.com"),
    ("SMAA", "By Jorge Jimenez, Jose I. Echevarria, Belen Masia, Fernando Navarro and Diego Gutierrez: the SMAA "
             "anti-aliasing. MIT licence.", "https://github.com/iryoku/smaa"),
]


class SettingsView(tk.Frame):
    def __init__(self, master, info, on_reinstall, on_locate, on_language=None, settings=None, saved=None):
        """settings / saved: when rebuilt for another launcher language (on_language), the settings as they
        stood and what was saved."""
        super().__init__(master, bg=BG)
        self.info = info
        self.s = dict(settings) if settings else load_settings()
        self.s["language"] = game_language(self.s, info)  # a one-language disc: always its language
        self.on_language = on_language
        self.vars = {}
        self.controls = {}  # each list setting's controls (Settings and Play's quick settings share a variable)
        self.combo_values = {}  # the settings' own (English) values behind each control's labels
        self.combo_texts = {}  # each list setting's value -> label function
        self.rows = {}  # each setting's row (hidden and shown with other settings)
        self.name_cells = {}  # each setting's text cell, for the "set in tbc.toml" notes under it
        self.override_labels = {}
        self.scrollers = {}
        self.bind_all("<MouseWheel>", self._wheel)
        self.bind_all("<Button-4>", lambda e: self._wheel(e, 120))
        self.bind_all("<Button-5>", lambda e: self._wheel(e, -120))
        choices = launcher_choices(self.s, info)
        self.vars["launcher_language"] = tk.StringVar(value=launcher_language(self.s, info))
        # The game was built before the last version with game changes (GAME_VERSION): they aren't in it until
        # it's reinstalled (rebuilt), so say so where it can't be missed.
        self.needs_rebuild = version_key(built_version(info)) < version_key(GAME_VERSION)
        # tbc.exe isn't the build this install made, e.g. copied in from an older install (GitHub issue 24).
        self.exe_mismatch = None if self.needs_rebuild else exe_mismatch(info)
        # The intro logo movies deleted from the game files (GitHub issue 24): Continue can hang without them.
        self.missing_movies = missing_intro_movies(info.get("game", ""))
        # The footer's status: "Reinstall needed" (an amber dot) while the game isn't this launcher's build, as the
        # banner and the Play page's build line say.
        self.status = tk.StringVar(value=tr("Reinstall needed") if self.needs_rebuild or self.exe_mismatch
                                   else tr("Ready to play"))
        self._update_shown = False

        self._footer()
        top = tk.Frame(self, bg=BG)
        top.pack(side="top", fill="both", expand=True)
        self._sidebar(top)
        main = tk.Frame(top, bg=PANEL)
        main.pack(side="left", fill="both", expand=True, padx=(0, 14), pady=(14, 0))
        if self.needs_rebuild:
            self._banner(main, tr("Your game was built with {built}; this launcher is {version}. Reinstall to rebuild "
                                  "the game with this version's changes.", built=built_version(info), version=VERSION),
                         tr("Reinstall now"), on_reinstall)
        if self.exe_mismatch:
            found, expected = self.exe_mismatch
            self._banner(main, tr("tbc.exe isn't the game this install built: it's {found}, the install is {expected}. "
                                  "It may have been copied from another install. Reinstall to rebuild it.",
                                  found=found or tr("an older build"), expected=expected),
                         tr("Reinstall now"), on_reinstall)
        if self.missing_movies:
            self._banner(main, tr("The intro videos {names} are missing from the game files. Without them the game can "
                                  "get stuck on the loading screen when you continue a save. Copy them back from your "
                                  "disc (BourneGame\\Movies), or reinstall from a disc image.",
                                  names=", ".join(self.missing_movies)))
        self.pages_frame = tk.Frame(main, bg=PANEL)
        self.pages_frame.pack(fill="both", expand=True)
        self.pages, self.settings_pages, self.tab_labels = {}, {}, {}

        self._build_settings(info, on_reinstall, on_locate, choices)
        self._build_play_page()  # after the settings: its quick settings share their variables
        self._build_saves()
        page = self._plain_page("Achievements")
        self.achievements_box = tk.Frame(page, bg=PANEL)
        self.achievements_box.pack(fill="both", expand=True)
        self._build_credits()

        self.check_updates(manual=False)
        self.check_achievements()
        self.refresh_last_save()
        # Again when the launcher comes back to the front, e.g. after a play session with it left open.
        top_level = self.winfo_toplevel()
        top_level.bind("<FocusIn>", lambda e: (self.refresh_last_save(), self.refresh_overrides())
                       if e.widget is top_level else None, add="+")
        # A launcher setting clicked is written at the next Play, even if set back to the same value (TOUCHED). Added
        # after the window is built, so only the player's own changes (and what they cause) count. Every change is
        # saved half a second later (no Save settings button since the new layout).
        self._save_pending = None
        for key, var in self.vars.items():
            if key in LAUNCHER_CVARS:
                var.trace_add("write", lambda *_, k=key: self._touched(k))
            if key != "launcher_language":  # saved on its own (_launcher_language)
                var.trace_add("write", lambda *_: self._autosave())
        self._override_pending = False
        self.refresh_overrides()
        self.saved = saved if saved is not None else self._snapshot()
        opening = self.s.pop("open_page", None)  # a redraw in another language comes back to the page it was on
        self.show_tab(opening if opening in NAV or opening in SETTINGS_TABS else "Play")

    # layout ---------------------------------------------------------------
    def _footer(self):
        """The footer: the status (a green dot when ready) over "Settings are saved as you change them.", then
        "Close launcher when the game starts" (a switch) and Play."""
        foot = tk.Frame(self, bg=BG, height=76)
        foot.pack(side="bottom", fill="x")
        foot.pack_propagate(False)
        tk.Frame(foot, bg=LINE, height=1).pack(side="top", fill="x")
        PillButton(foot, tr("Play"), self.play, BG, style="accent", font=("Segoe UI Semibold", 13), padx=38,
                   pady=10, icon="play", radius=22).pack(side="right", padx=(0, 24))
        v = self.vars["close_on_play"] = tk.BooleanVar(value=self.s["close_on_play"])
        Switch(foot, v, BG).pack(side="right", padx=(0, 22))
        tk.Label(foot, text=tr("Close launcher when the game starts"), font=("Segoe UI", 9), fg=DIM, bg=BG).pack(
            side="right", padx=(0, 8))
        left = tk.Frame(foot, bg=BG)
        left.pack(side="left", fill="both", expand=True, padx=(24, 16))
        line = tk.Frame(left, bg=BG)
        line.pack(side="top", anchor="w", pady=(16, 0))
        dot = tk.Canvas(line, width=10, height=10, bg=BG, highlightthickness=0)
        dot.pack(side="left", padx=(0, 9))
        status = tk.Label(line, textvariable=self.status, font=("Segoe UI", 10), fg=FG, bg=BG, anchor="w",
                          justify="left", wraplength=380)
        status.pack(side="left")
        self.foot_note = tk.Label(left, text=tr("Settings are saved as you change them."), font=("Segoe UI", 8),
                                  fg=DIM, bg=BG, anchor="w")
        self.foot_note.pack(side="top", anchor="w", padx=(19, 0), pady=(2, 0))

        def show_status(*_):
            ready = self.status.get() == tr("Ready to play")
            dot.delete("all")
            dot.create_oval(1, 1, 9, 9, fill=READY if ready else ACCENT, outline="")
            # A long message takes the note's line too.
            long = len(self.status.get()) >= 60
            status.configure(font=("Segoe UI", 9) if long else ("Segoe UI", 10))
            if long:
                self.foot_note.pack_forget()
            elif not self.foot_note.winfo_ismapped():
                self.foot_note.pack(side="top", anchor="w", padx=(19, 0), pady=(2, 0))
        self.status.trace_add("write", show_status)
        show_status()

    def _sidebar(self, parent):
        side = tk.Frame(parent, bg=BG, width=SIDEBAR_WIDTH)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        inner = tk.Frame(side, bg=BG)
        inner.pack(fill="both", expand=True, padx=14, pady=(26, 16))
        # The title as on the box: "Robert Ludlum's" small over the name in two lines (Russian: its own title).
        words = tr(APP_NAME).upper().split()
        cut = (len(words) + 1) // 2 if len(words) > 2 else len(words)
        title = " ".join(words[:cut]) + ("\n" + " ".join(words[cut:]) if words[cut:] else "")
        tk.Label(inner, text=tr("Robert Ludlum's").upper(), font=("Segoe UI", 8, "bold"), fg=DIM, bg=BG,
                 anchor="w").pack(anchor="w", padx=10)
        tk.Label(inner, text=title, font=("Bahnschrift SemiBold", 18), fg=FG, bg=BG, anchor="w",
                 justify="left").pack(anchor="w", padx=10)
        tk.Label(inner, text=tr("PC PORT"), font=("Bahnschrift SemiBold", 9), fg=ON_ACCENT, bg=ACCENT, padx=7,
                 pady=1).pack(anchor="w", padx=10, pady=(10, 20))
        self.nav_items = {}
        for name in NAV:
            item = NavItem(inner, name, tr(name), lambda n=name: self.show_tab(n))
            item.pack(fill="x", pady=2)
            self.nav_items[name] = item
        box = tk.Frame(inner, bg=PANEL, padx=14, pady=10)
        box.pack(side="bottom", fill="x")
        tk.Label(box, text=f"v{VERSION}", font=("Segoe UI Semibold", 10), fg=FG, bg=PANEL).pack(side="left")
        self.update_link = text_link(box, tr("Check for updates"), lambda: self.check_updates(manual=True),
                                     font=("Segoe UI", 8))
        self.update_link.pack(side="right")

    def _banner(self, parent, text, button=None, cmd=None):
        """An amber box at the top of the page for something the player should fix (rebuild, files missing)."""
        box = tk.Frame(parent, bg=ACCENT)
        box.pack(side="top", fill="x", padx=24, pady=(16, 0))
        if button:
            PillButton(box, button, cmd, ACCENT, style="field", font=("Segoe UI Semibold", 9)).pack(
                side="right", padx=10, pady=8)
        wrapping(tk.Label(box, text=text, font=("Segoe UI", 9, "bold"), fg=ON_ACCENT, bg=ACCENT),
                 560 if button else 660).pack(side="left", fill="x", expand=True, padx=12, pady=8)

    def _heading(self, parent, title):
        tk.Label(parent, text=tr(title), font=HEADING_FONT, fg=FG, bg=PANEL, anchor="w").pack(side="left")

    def _plain_page(self, name):
        """A page of the sidebar: its heading, then whatever the caller puts in the frame returned."""
        page = tk.Frame(self.pages_frame, bg=PANEL, padx=36, pady=22)
        page.place(relx=0, rely=0, relwidth=1, relheight=1)
        head = tk.Frame(page, bg=PANEL)
        head.pack(fill="x")
        self._heading(head, name)
        body = tk.Frame(page, bg=PANEL)
        body.pack(fill="both", expand=True, pady=(14, 0))
        self.pages[name] = page
        return body

    def _scroll_area(self, parent, name):
        """A scrolling column (its scroll bar's thumb shown only when the contents don't fit); returns the holder,
        the frame inside and the canvas."""
        holder = tk.Frame(parent, bg=PANEL)
        canvas = tk.Canvas(holder, bg=PANEL, highlightthickness=0, bd=0)
        bar = SlimScrollbar(holder, canvas.yview, PANEL)
        inner = tk.Frame(canvas, bg=PANEL)
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        # The scroll bar always keeps its room, its thumb hidden when everything fits: showing and hiding it changed
        # the column's width, which could show or hide it again, for ever (the 007 launcher, 13 Dec).
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        drawn = bar.draw

        def draw_bar():
            drawn()
            if bar.first <= 0 and bar.last >= 1:
                bar.itemconfigure(bar.thumb, fill=PANEL)
        bar.draw = draw_bar

        def fit(_=None):
            canvas.configure(scrollregion=(0, 0, inner.winfo_reqwidth(), inner.winfo_reqheight()))
            if inner.winfo_reqheight() <= canvas.winfo_height():
                canvas.yview_moveto(0)

        inner.bind("<Configure>", fit)
        canvas.bind("<Configure>", lambda e: (canvas.itemconfigure(window, width=e.width - 4), fit()))
        self.scrollers[name] = canvas
        return holder, inner, canvas

    def _wheel(self, event, delta=None):
        canvas = self.scrollers.get(self.s.get("tab"))
        delta = delta if delta is not None else event.delta
        try:
            if canvas is None or not canvas.winfo_exists():
                return
            first, last = canvas.yview()
            if first > 0 or last < 1:
                canvas.yview_scroll(-1 * (delta // 120 or (1 if delta > 0 else -1)), "units")
        except tk.TclError:  # a view the launcher has already swapped out
            pass

    def show_tab(self, name):
        """Opens a sidebar page, or Settings at one of its tabs."""
        if name in SETTINGS_TABS:
            self.pages["Settings"].tkraise()
            self.settings_pages[name].holder.tkraise()
            for n, label in self.tab_labels.items():
                label.set_open(n == name)
            self.settings_tab = name
            page = "Settings"
            self.s["tab"] = name
        else:
            page = name
            self.pages[name].tkraise()
            self.s["tab"] = self.settings_tab if name == "Settings" else name
        if name == "Saves":
            self.refresh_saves()
        elif name == "Achievements":
            self.refresh_achievements()
        for n, item in self.nav_items.items():
            item.set_open(n == page)
        self.open_page = name

    # pages ----------------------------------------------------------------
    def _build_play_page(self):
        """Play (mockup, 13 Dec): the last save, an update when there is one, the most used settings (the same
        settings as on the Settings tabs), and at the bottom the graphics card and the game's build."""
        page = tk.Frame(self.pages_frame, bg=PANEL, padx=36, pady=22)
        page.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.pages["Play"] = page
        head = tk.Frame(page, bg=PANEL)
        head.pack(fill="x")
        self._heading(head, "Play")
        # At the bottom: the graphics card the game will use and its memory, and whether the game was built for this
        # launcher; the translation note under it.
        if launcher_text.language() != "en":
            tk.Label(page, text=tr("Translated by AI, not yet checked by native speakers."), font=("Segoe UI", 8),
                     fg=DIM, bg=PANEL, anchor="w").pack(side="bottom", fill="x", pady=(4, 0))
        system = tk.Frame(page, bg=PANEL)
        system.pack(side="bottom", fill="x", pady=(10, 0))
        gpu_dot = tk.Canvas(system, width=9, height=9, bg=PANEL, highlightthickness=0)
        gpu_dot.pack(side="left", padx=(0, 7))
        gpu_label = tk.Label(system, font=("Segoe UI", 9), fg=DIM, bg=PANEL)
        gpu_label.pack(side="left", padx=(0, 22))

        def show_gpu(*_):
            found = game_gpu(self.vars["gpu"].get() if "gpu" in self.vars else self.s.get("gpu", "Auto"))
            gpu_dot.delete("all")
            gpu_dot.create_oval(1, 1, 8, 8, fill=READY if found else WARN, outline="")
            if found:
                name, vram = found
                gpu_label.configure(text=name + (f" · {vram / 2 ** 30:.1f} GiB" if vram else ""))
            else:
                gpu_label.configure(text=tr("No Vulkan graphics card found"))
        show_gpu()
        if "gpu" in self.vars:
            self.vars["gpu"].trace_add("write", show_gpu)
        stale = self.needs_rebuild or self.exe_mismatch
        build_dot = tk.Canvas(system, width=9, height=9, bg=PANEL, highlightthickness=0)
        build_dot.create_oval(1, 1, 8, 8, fill=WARN if stale else READY, outline="")
        build_dot.pack(side="left", padx=(0, 7))
        tk.Label(system, text=tr("Reinstall needed") if stale else tr("Game built for {version}",
                                                                      version=built_version(self.info)),
                 font=("Segoe UI", 9), fg=DIM, bg=PANEL).pack(side="left")

        holder, body, canvas = self._scroll_area(page, "Play")
        holder.pack(fill="both", expand=True, pady=(14, 0))
        card = tk.Frame(body, bg=BG, padx=20, pady=16)
        card.pack(fill="x")
        text_link(card, tr("Open saves") + " →", lambda: self.show_tab("Saves"), bg=BG).pack(side="right")
        tk.Label(card, text=tr("Last save").upper(), font=SECTION_FONT, fg=DIM, bg=BG, anchor="w").pack(fill="x")
        self.play_save = tk.Label(card, text="", font=("Segoe UI Semibold", 15), fg=FG, bg=BG, anchor="w")
        self.play_save.pack(fill="x", pady=(4, 0))
        self.play_save_date = tk.Label(card, text="", font=("Segoe UI", 9), fg=DIM, bg=BG, anchor="w")
        self.play_save_date.pack(fill="x")
        # An update, when there is one (_show_update).
        self.play_update = tk.Frame(body, bg=PANEL)
        self.play_update.pack(fill="x", pady=(8, 0))
        # Quick settings: a heading with "All settings" at its right, then the rows.
        top = tk.Frame(body, bg=PANEL)
        top.pack(fill="x", pady=(10, 6))
        text_link(top, tr("All settings") + " →", lambda: self.show_tab("Settings"),
                  font=("Segoe UI Semibold", 9)).pack(side="right")
        tk.Label(top, text=tr("Quick settings").upper(), font=SECTION_FONT, fg=DIM, bg=PANEL, anchor="w").pack(
            side="left")
        tk.Frame(body, bg=LINE, height=1).pack(fill="x")
        rows = tk.Frame(body, bg=PANEL)
        rows.pack(fill="x")
        quick = SettingsPage(rows, "Play", canvas)
        self._choice(quick, "display_mode", "Display mode", DISPLAY_MODES,
                     desc="Borderless covers the screen and keeps your desktop's resolution: quick to Alt+Tab out "
                          "of.")
        self._choice(quick, "resolution", "Output resolution", self._resolutions(), texts=resolution_label,
                     desc="The size of the picture on your screen.")
        self._choice(quick, "fps", "Frame rate", FPS, desc="30 is the original. Above 60 is experimental.")
        self._choice(quick, "input_device", "Input device", INPUT_DEVICES)
        self._toggle(quick, "achievement_popups", "Achievement pop-ups")

    def _settings_page(self, name):
        holder, inner, canvas = self._scroll_area(self.settings_area, name)
        holder.place(relx=0, rely=0, relwidth=1, relheight=1)
        page = SettingsPage(inner, name, canvas)
        page.holder = holder
        self.settings_pages[name] = page
        return page

    def _build_settings(self, info, on_reinstall, on_locate, choices):
        outer = tk.Frame(self.pages_frame, bg=PANEL, padx=36, pady=22)
        outer.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.pages["Settings"] = outer
        # The heading with the search box at its right, the saved mark and Reset tab between them.
        head = tk.Frame(outer, bg=PANEL)
        head.pack(fill="x")
        self._heading(head, "Settings")
        self._search_box(head).pack(side="right")
        reset = text_link(head, "↺ " + tr("Reset tab"), self.reset_tab, font=("Segoe UI", 9))
        reset.pack(side="right", padx=(0, 16))
        mark = tk.Frame(head, bg=PANEL)
        mark.pack(side="right", padx=(0, 16))
        self.saved_dot = tk.Canvas(mark, width=9, height=9, bg=PANEL, highlightthickness=0)
        self.saved_dot.pack(side="left", padx=(0, 6))
        self.saved_text = tk.Label(mark, text=tr("Saved"), font=("Segoe UI", 9), fg=DIM, bg=PANEL)
        self.saved_text.pack(side="left")
        self._show_saved(True)
        # The tabs: underlined, the open one in amber. All in one row: the longer translations get less room between
        # them, then a smaller size.
        tabs = tk.Frame(outer, bg=PANEL)
        tabs.pack(fill="x", pady=(14, 0))
        tk.Frame(outer, bg=LINE, height=1).pack(fill="x")
        for size, gap in ((11, 22), (11, 14), (10, 12), (9, 10)):
            font = tkfont.Font(self, font=("Segoe UI Semibold", size))
            if sum(font.measure(tr(n) + " (00)") + gap for n in SETTINGS_TABS) <= ROW_WIDTH:
                break
        for name in SETTINGS_TABS:
            label = SubTab(tabs, tr(name), lambda n=name: self.show_tab(n), size)
            label.pack(side="left", padx=(0, gap))
            self.tab_labels[name] = label
        self.settings_area = tk.Frame(outer, bg=PANEL)
        self.settings_area.pack(fill="both", expand=True, pady=(4, 0))
        self.no_results = tk.Label(outer, text="", font=DESC_FONT, fg=DIM, bg=PANEL, anchor="w")
        self.settings_tab = "Game setup"

        # Game setup ----------------------------------------------------------
        page = self._settings_page("Game setup")
        self._section(page, "Installation")
        row = self._row(page, "Install location", str(info["game"]))
        self._buttons_in(row, [(tr("Install again..."), on_reinstall), (tr("Locate install..."), on_locate)])
        self._remark(page, "Install again builds the game again from your disc image: after a problem, or from another "
                           "language's disc. Locate install uses a game already installed somewhere else, such as after "
                           "moving it. Your saves and settings stay either way.")
        self._section(page, "Game")
        row = self._row(page, "Shader cache", "The renderer keeps the shaders it builds, so they aren't built again. If "
                        "the picture shows glitches after an update, clearing makes the game build them again as it "
                        "meets them (some stutter at first).")
        self._buttons_in(row, [(tr("Clear shader cache"), self.clear_shader_cache)])
        row = self._row(page, "Game settings file (tbc.toml)",
                        "A setting changed in tbc.toml or in the game's debug menu is kept until you change it here; "
                        "the setting shows a note while it is. This puts all of the launcher's settings back into it "
                        "at the next Play.")
        self._buttons_in(row, [(tr("Use the launcher's settings"), self.use_launcher_settings)])
        self._toggle(page, "achievement_popups", "Achievement pop-ups")
        self._toggle(page, "discord_presence", "Discord activity",
                     "While Discord is running, your profile shows the mission you're playing and its difficulty.")
        self._section(page, "Help")
        row = self._row(page, "Logs", "If the game crashes or misbehaves: the logs show what happened, and a crash "
                                      "report gathers them into one file to send with a bug report.")
        self._buttons_in(row, [(tr("Open logs"), self.open_logs), (tr("Save crash report"), self.crash_report)])
        self._toggle(page, "detailed_logs", "Detailed logs",
                     "The renderer's status lines every 10 seconds instead of every minute. Turn on when a developer "
                     "asks for logs. Each start begins a new log; the one before is kept as game.previous.log.")
        self._toggle(page, "crash_checks", "Graphics crash checks",
                     "If the game closes with a graphics driver reset, turn this on and play to that spot again: the "
                     "crash report then shows what the graphics card was drawing when it stopped (NVIDIA cards). The "
                     "game runs a little slower while it's on.")
        self._section(page, "Launcher")
        # The launcher's language: the game's language decides it; when that isn't English, English is offered as a
        # backup for the launcher's text only (never the game's). A game in English shows no choice. The Russian
        # disc's by their own names: Русский | English (user, 5 Dec); others by code.
        if len(choices) > 1:
            full = len(disc_languages(info)) == 1
            names = [launcher_text.NATIVE_NAMES.get(c, c.upper()) if full else c.upper() for c in choices]
            row = self._row(page, "Launcher language")
            Segmented(row.ctl, PANEL, names, lambda: choices.index(self.vars["launcher_language"].get())
                      if self.vars["launcher_language"].get() in choices else 0,
                      lambda i: self._launcher_language(choices[i]), self.vars["launcher_language"]).pack()
        row = self._row(page, tr("Launcher {version}", version=VERSION))
        self._buttons_in(row, [(tr("Check for updates"), lambda: self.check_updates(manual=True))])
        # An update's details: the new version, Download and update, What's new (the sidebar's notice opens here).
        self.update_row = row.extra()

        # Display -------------------------------------------------------------
        page = self._settings_page("Display")
        self._section(page, "Window")
        self._choice(page, "display_mode", "Display mode", DISPLAY_MODES,
                     desc="Fullscreen switches your screen to the output resolution: the screen may go black for a "
                          "moment at the start and on Alt+Tab. Borderless covers the screen and keeps your desktop's "
                          "resolution: quick to Alt+Tab out of. Windowed plays in a window the size of the output "
                          "resolution.")
        # The screen the game opens on (user, 12 Dec, as the Wanted launcher; the SDK's monitor): shown with two or
        # more screens, or a screen picked before.
        screens = monitor_count()
        saved_screen = int(self.s.get("monitor", "0"))
        if screens > 1 or saved_screen > 1:
            values = ["0"] + [str(n) for n in range(2, max(screens, saved_screen) + 1)]
            self._choice(page, "monitor", "Screen", values, texts=lambda v: "Main" if v == "0" else tr("Screen {n}", n=v),
                         desc="The screen the game opens on, in Windows' order (Settings > System > Display numbers "
                              "them).")
        else:
            self.vars["monitor"] = tk.StringVar(value=self.s.get("monitor", "0"))
        self._choice(page, "screen_ratio", "Screen ratio", RATIOS,
                     desc="Your screen's shape. 16:10 and 21:9 (ultrawide) are experimental.")
        self._choice(page, "resolution", "Output resolution", self._resolutions(), texts=resolution_label,
                     desc="The size of the picture on your screen.")
        self._section(page, "Picture")
        self._choice(page, "render_scale", "Render resolution (sharper, slower)", render_scales(self.s["resolution"]),
                     texts=render_label, desc="The game draws at 720p; this is the resolution the renderer draws it "
                                              "at. Higher is sharper and slower.")
        # Linux: no FidelityFX filters to choose from, so no row.
        self._choice(page, "upscale", "Upscaling filter", UPSCALE if IS_WINDOWS else UPSCALE[:1],
                     shown=lambda: IS_WINDOWS, desc="How the picture is scaled to your screen. FSR gives sharper 3D but softer text; CAS only "
                          "sharpens.")
        self._choice(page, "aa", "Anti-aliasing", AA,
                     desc="Smooths jagged edges. SMAA keeps textures and text sharper and handles thin lines better; "
                          "FXAA is softer. Matters most at 720p and 1080p render resolution.")
        self.vars["resolution"].trace_add("write", lambda *_: self._display_changed())
        self.vars["screen_ratio"].trace_add("write", lambda *_: self._display_changed())
        self._section(page, "Frame rate")
        # Above 30, scripted scenes can stall now and then (README, Known issues), rarely at 60. The boat fight's
        # (a player's report at 60, 7 Dec) is fixed in 0.3.14 (src/scripted_moves.cpp). The driver's frame
        # generation on top of 60 is the smooth option.
        self._choice(page, "fps", "Frame rate", FPS,
                     desc="30 is the original. Above 30, a scripted scene can now and then stall, rarely at 60. Above "
                          "60 is experimental: a fight may also misbehave. If something goes wrong, play that part "
                          "at 30. For smoother motion, keep 60 and turn on your graphics driver's frame "
                          "generation (NVIDIA Smooth Motion, AMD Fluid Motion Frames).")
        self._toggle(page, "vsync", "VSync", "Off may tear, but can be faster.")
        self._section(page, "Overlays")
        self._choice(page, "fps_counter", "FPS counter", FPS_COUNTER)
        self._toggle(page, "cutscene_letterbox", "Black bars in in-game cutscenes",
                     "Off: in-game cutscenes stay full screen. Video cutscenes keep their own bars.")
        self._display_changed()

        # Graphics ------------------------------------------------------------
        page = self._settings_page("Graphics")
        self._section(page, "Effects")
        for key, text in (("motion_blur", "Motion blur"), ("depth_of_field", "Depth of field / Bloom"),
                          ("lens_flares", "Lens flares"), ("distortion", "Heat haze / distortion")):
            self._toggle(page, key, text)
        self._section(page, "Picture")
        self._slider(page, "brightness", "Brightness (%)", 50, 200, 5, "Black and white stay as they are.")
        self._choice(page, "texture_filtering", "Texture filtering", TEXTURE_FILTERING,
                     desc="Keeps floors, roads and walls sharp at an angle. The HUD and text keep the game's own "
                          "filtering.")
        self._choice(page, "shadow_resolution", "Shadow resolution", SHADOW_RESOLUTION,
                     desc="Sharper shadows of characters and objects, near and far. Costs some frame rate; 4x the "
                          "most.")
        self._section(page, "Performance")
        self._choice(page, "render_threads", "Render threads", RENDER_THREADS,
                     desc=tr("2 records the drawing on a second thread: faster in busy scenes. 3 also copies textures "
                             "on a third thread, for fewer hitches when areas load. 4 also copies the game's changing "
                             "data on a fourth. Auto picks {n} on this PC. Go back to 1 if the picture flickers or "
                             "objects go missing.", n=auto_render_threads()))
        # The graphics card (user, 7 Dec, as the 007 launcher; the SDK's vulkan_device), saved by name. Shown whenever
        # Vulkan lists a card, or a card was picked before.
        gpus = vulkan_gpus()
        if gpus or self.s.get("gpu", "Auto") != "Auto":
            values = ["Auto"] + [g for g in gpus if g]
            if self.s.get("gpu") not in values:
                values.append(self.s["gpu"])  # a card that isn't there now: kept, and Auto is used
            self._choice(page, "gpu", "Graphics card", values, listed=True,
                         desc="Auto uses a dedicated graphics card before a built-in one. Pick one if the game starts "
                              "on the wrong card (laptops with two).")
        else:
            self.vars["gpu"] = tk.StringVar(value="Auto")

        # Audio ---------------------------------------------------------------
        page = self._settings_page("Audio")
        # The game's language is chosen when installing (user, 6 Dec: not on the Audio tab, as the 007 launcher);
        # a disc with one (the Russian disc) is always in it. Kept as a variable for the settings and Play.
        self.vars["language"] = tk.StringVar(value=self.s["language"])
        self._section(page, "Sound")
        self._choice(page, "speakers", "Speaker setup", SPEAKERS,
                     desc="Auto follows Windows: 5.1 when your sound device is set up for surround, otherwise stereo. "
                          "Stereo always mixes down to two speakers. Headphones does the same with the sounds from "
                          "behind you quieter.")
        self._choice(page, "audio_buffer", "Audio buffer", AUDIO_BUFFER,
                     desc="Raise if the sound crackles or cuts out: the game gets more time to prepare its sound. Each "
                          "step adds a little delay (Normal about 40 ms, Large 85 ms, Largest 170 ms).")
        self._section(page, "Mix")
        self._toggle(page, "dialogue_boost", "Dialogue boost",
                     "Speech clearer over gunfire and music: voices stay as loud, everything else goes a little "
                     "quieter.")
        self._toggle(page, "background_mute", "Mute in the background",
                     "No sound while you're in another window (Alt+Tab); it comes back when you return to the game.")

        # Camera --------------------------------------------------------------
        page = self._settings_page("Camera")
        self._section(page, "Camera")
        self._slider(page, "fov", "Field of view (%)", 80, 140, 5)
        self._toggle(page, "wide_pitch", "Look further up and down")
        self._toggle(page, "no_auto_recenter", "No camera auto-recentre")
        self._toggle(page, "linear_stick", "Linear stick turning",
                     "Controller: no turn acceleration, the stick turns at its top rate straight away.")
        self._section(page, "Aiming")
        self._toggle(page, "custom_reticle", "Custom aiming reticle size", "Off keeps the game's own size.")
        self._slider(page, "reticle_size", "Aiming reticle size (%)", 50, 250, 10,
                     shown=lambda: self.vars["custom_reticle"].get())
        self.vars["custom_reticle"].trace_add("write", lambda *_: self._show_rows("reticle_size"))

        # Controls ------------------------------------------------------------
        page = self._settings_page("Controls")
        # One choice of input device (27 Nov): only its settings are shown. Keyboard and mouse switches the
        # controllers off (input_backend none, and a config made for the mouse); Auto (19 Dec) takes both, with the
        # controller's config, and shows both groups.
        self._section(page, "Input")
        self._choice(page, "input_device", "Input device", INPUT_DEVICES,
                     desc="Auto takes a controller and the keyboard and mouse together, the prompts following the one "
                          "you used last. Xbox and PS show that controller's buttons. KBM (keyboard and mouse) turns "
                          "controllers off.")
        pad = self._group(page)
        self._section(pad, "Controller")
        self._slider(pad, "deadzone", "Stick dead zone (%)", 5, 40, 1)
        self._slider(pad, "turn_speed", "Stick turn speed (%)", 50, 300, 10,
                     "Also raises the camera's top turn rate (full stick).")
        self._slider(pad, "stick_smoothing", "Stick camera smoothing (%)", 0, 100, 5,
                     "How much of the game's camera easing stays: lower is more responsive.")
        self._section(pad, "Vibration")
        self._slider(pad, "vibration_strength", "Controller vibration (%, 0 = off)", 0, 100, 5)
        self._section(pad, "Fighting")
        self._toggle(pad, "trigger_attacks", "Fight attacks on the triggers",
                     "RT light, LT heavy, instead of X and Y; the prompts follow. With Auto, only the controller's: "
                     "the mouse buttons attack either way.")
        kbm = self._group(page)
        self._section(kbm, "Keyboard and mouse")
        row = self._row(kbm, "Keyboard and mouse map",
                        "The layout is fixed: the prompts and the key images in the game are drawn for it.")
        self._buttons_in(row, [(tr("Key binds"), lambda: self.show_tab("Key binds"))])
        alone = lambda: self.vars["input_device"].get() == KBM_DEVICE  # settings of keyboard and mouse alone's config
        self._toggle(kbm, "mouse_look", "Mouse turns the camera directly (mouse look)", shown=alone)
        self._toggle(kbm, "mouse_look_direct", "Direct (1:1)",
                     "The mouse's movement goes straight into the camera's angles. Disabled: it's turned into a "
                     "right-stick push.", shown=lambda: self.vars["mouse_look"].get() and alone())
        self.vars["mouse_look"].trace_add("write", lambda *_: self._show_rows("mouse_look_direct"))
        self._toggle(kbm, "kbm_aim_assist", "Aim assist",
                     "The game's sticky aim, made for a controller: the reticle sticking to a target while you strafe. "
                     "Off by default with keyboard and mouse.", shown=alone)
        self._section(kbm, "Sensitivity")
        self._slider(kbm, "mouse_sensitivity", "Mouse sensitivity (%)", 10, 400, 5)
        self._slider(kbm, "aim_sensitivity", "Aiming sensitivity (% of mouse)", 20, 200, 5,
                     "Over the shoulder and when shooting from cover.")
        self._slider(kbm, "mouse_smoothing", "Mouse camera smoothing (%)", 0, 100, 5,
                     "How much of the game's camera easing stays with mouse look: lower is more responsive.")
        self._toggle(kbm, "mouse_invert", "Invert mouse up/down")
        self.pad_group, self.kbm_group = pad, kbm
        self.vars["input_device"].trace_add("write", lambda *_: self._input_device_changed(picked=True))
        self._input_device_changed()
        self._build_key_binds()

    def _build_key_binds(self):
        """The Key binds tab: KEY_BIND_ROWS as a table, Action | Xbox | PlayStation | Keyboard and mouse (display
        only: the layout is fixed). The fight attacks follow Fight attacks on the triggers, and the columns of the
        devices the chosen input device uses are bright, the others dim."""
        page = self._settings_page("Key binds")
        self.bind_cells, self.bind_heads = [], []
        heads = ("Action", "Xbox", "PlayStation", "Keyboard and mouse")
        for section, rows in KEY_BIND_ROWS:
            self._section(page, section)
            table = page.place(tk.Frame(page.frame, bg=PANEL))
            for c, weight in enumerate((5, 2, 2, 3)):
                table.columnconfigure(c, weight=weight, uniform="binds")
            for c, text in enumerate(heads):
                label = tk.Label(table, text=tr(text), font=DESC_FONT, fg=DIM, bg=PANEL, anchor="w")
                label.grid(row=0, column=c, sticky="w", padx=(0, 12), pady=(0, 4))
                if c:
                    self.bind_heads.append((label, c))
            for r, (action, *controls) in enumerate(rows):
                tk.Frame(table, bg=LINE, height=1).grid(row=2 * r + 1, column=0, columnspan=4, sticky="ew")
                cell = wrapping(tk.Label(table, text=tr(action), font=("Segoe UI", 10), fg=FG, bg=PANEL, anchor="w",
                                         justify="left"))
                cell.grid(row=2 * r + 2, column=0, sticky="ew", padx=(0, 12), pady=5)
                for c, control in enumerate(controls, start=1):
                    pair = control if isinstance(control, tuple) else None
                    text = pair[0] if pair else control
                    label = tk.Label(table, text=tr(text) if c == 3 else pad_text(text), font=("Segoe UI Semibold", 10),
                                     fg=FG, bg=PANEL, anchor="w", justify="left")
                    label.grid(row=2 * r + 2, column=c, sticky="w", padx=(0, 12), pady=5)
                    self.bind_cells.append((label, c, pair))
        self._remark(page, "The layout is fixed: the prompts and the key images in the game are drawn for it.")
        self._remark(page, "Fight attacks on the triggers (Controls) puts a controller's light and heavy attacks on RT "
                           "and LT (R2 and L2); the mouse buttons attack either way.")
        for key in ("input_device", "trigger_attacks"):
            self.vars[key].trace_add("write", lambda *_: self._key_binds_changed())
        self._key_binds_changed()

    def _key_binds_changed(self):
        device = self.vars["input_device"].get()
        used = {1: device in (AUTO_DEVICE, XBOX_DEVICE), 2: device in (AUTO_DEVICE, PS_DEVICE),
                3: device in (AUTO_DEVICE, KBM_DEVICE)}
        triggers = bool(self.vars["trigger_attacks"].get())
        for label, c, pair in self.bind_cells:
            if pair:
                label.configure(text=pair[1] if triggers else pair[0])
            label.configure(fg=FG if used[c] else DIM)
        for label, c in self.bind_heads:
            label.configure(fg=ACCENT if used[c] else DIM)

    def _build_saves(self):
        """Saves (as the 007 launcher's): the summary with the four buttons, then the saves as a striped table."""
        box = self._plain_page("Saves")
        self.saves_label = wrapping(tk.Label(box, text="", font=("Segoe UI", 9), fg=DIM, bg=PANEL))
        self.saves_label.pack(fill="x")
        row = tk.Frame(box, bg=PANEL)
        row.pack(fill="x", pady=(10, 0))
        for i, (text, cmd) in enumerate(((tr("Open saves folder"), self.open_saves),
                                         (tr("Back up saves"), self.backup_saves),
                                         (tr("Restore saves..."), self.restore_saves),
                                         (tr("Refresh"), self.refresh_saves))):
            PillButton(row, text, cmd, PANEL).pack(side="left", padx=(0 if i == 0 else 8, 0))
        style = ttk.Style(self)
        style.configure("Saves.Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, rowheight=32,
                        borderwidth=0, relief="flat", font=("Segoe UI", 9))
        style.layout("Saves.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # no border
        style.configure("Saves.Treeview.Heading", font=SECTION_FONT, background=PANEL, foreground=DIM, relief="flat",
                        borderwidth=0, padding=(6, 8))
        style.map("Saves.Treeview.Heading", background=[("active", PANEL)], relief=[("active", "flat")])
        style.map("Saves.Treeview", background=[("selected", FIELD_HOVER)], foreground=[("selected", FG)])
        tree_box = tk.Frame(box, bg=PANEL)
        tree_box.pack(fill="both", expand=True, pady=(16, 0))
        self.saves_tree = ttk.Treeview(tree_box, style="Saves.Treeview", show="headings",
                                       columns=("mission", "name", "modified", "size"))
        self.saves_tree.tag_configure("odd", background=ODD_ROW)  # every other row a shade darker
        # The mission a checkpoint save carries on from (read_checkpoint), as the 007 launcher's Mission column.
        for col, text, width in (("mission", "Mission", 200), ("name", "Save", 150),
                                 ("modified", "Last saved", 150), ("size", "Size", 70)):
            anchor = "e" if col == "size" else "w"
            self.saves_tree.heading(col, text=tr(text, "column").upper(), anchor=anchor)
            self.saves_tree.column(col, width=width, anchor=anchor, stretch=col != "size")
        bar = SlimScrollbar(tree_box, self.saves_tree.yview, PANEL)
        self.saves_tree.configure(yscrollcommand=bar.set)
        self.saves_tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.saves_tree.bind("<Double-1>", lambda e: self.open_save_folder())

    def _build_credits(self):
        """Credits: what the port is built on, as in the README's Credits; the trademark line under them."""
        body = self._plain_page("Credits")
        holder, inner, _ = self._scroll_area(body, "Credits")
        holder.pack(fill="both", expand=True)
        for title, text, url in CREDITS:
            row = tk.Frame(inner, bg=PANEL)
            row.pack(fill="x")
            line = tk.Frame(row, bg=PANEL)
            line.pack(fill="x", pady=10)
            if url:
                text_link(line, url.split("://", 1)[-1], lambda u=url: webbrowser.open(u)).pack(
                    side="right", anchor="n", padx=(24, 0))
            tk.Label(line, text=title, font=NAME_FONT, fg=FG, bg=PANEL, anchor="w").pack(fill="x")
            wrapping(tk.Label(line, text=tr(text), font=DESC_FONT, fg=DIM, bg=PANEL), 470).pack(fill="x", pady=(2, 0))
            tk.Frame(row, bg=LINE, height=1).pack(fill="x")
        wrapping(tk.Label(inner, text=tr("The Bourne Conspiracy is a trademark of its owners. This project is not "
                                         "affiliated with or endorsed by Microsoft, Activision, High Moon Studios or "
                                         "the Ludlum estate."), font=("Segoe UI", 8), fg=DIM, bg=PANEL)).pack(
            fill="x", pady=(16, 0))

    # rows -----------------------------------------------------------------
    def _group(self, parent):
        """A block of rows in a page that can be hidden as one (frame.grid_remove())."""
        frame = parent.place(tk.Frame(parent.frame, bg=PANEL))
        return Group(frame, parent.page)

    def _section(self, group, text):
        """A group's heading: small capitals, a little space above."""
        frame = tk.Frame(group.frame, bg=PANEL)
        tk.Label(frame, text=tr(text).upper(), font=SECTION_FONT, fg=DIM, bg=PANEL, anchor="w").pack(
            fill="x", pady=(20 if group.next or group is not group.page else 8, 2))
        group.place(frame)
        item = {"frame": frame, "section": True, "text": f"{tr(text)} {text}".lower(), "visible": []}
        group.page.items.append(item)
        group.page.section = item

    def _remark(self, group, text):
        """A sentence on its own about the row above it (hidden while searching)."""
        label = wrapping(tk.Label(group.frame, text=tr(text), font=DESC_FONT, fg=DIM, bg=PANEL))
        group.place(label, pady=(8, 4))
        group.page.items.append({"frame": label, "remark": True, "text": ""})

    def _row(self, group, name, desc=None, key=None, shown=None):
        """A setting's row: its name and description on the left, its control (row.ctl) on the right, a line under
        it. row.extra() is a frame under both for longer contents (an update). shown: when the row is wanted (a
        setting that only means something with another one on)."""
        row = tk.Frame(group.frame, bg=PANEL)
        line = tk.Frame(row, bg=PANEL)
        line.pack(fill="x", pady=10)
        ctl = tk.Frame(line, bg=PANEL)
        ctl.pack(side="right", padx=(24, 0))
        text = tk.Frame(line, bg=PANEL)
        text.pack(side="left", fill="x", expand=True)
        name_text = tr(name)
        tk.Label(text, text=name_text, font=NAME_FONT, fg=FG, bg=PANEL, anchor="w", justify="left").pack(fill="x")
        desc_text = tr(desc) if desc else ""
        desc_label = None
        if desc:
            desc_label = wrapping(tk.Label(text, text=desc_text, font=DESC_FONT, fg=DIM, bg=PANEL))
            desc_label.pack(fill="x", pady=(2, 0))
        separator = tk.Frame(row, bg=LINE, height=1)
        separator.pack(side="bottom", fill="x")
        group.place(row)
        holder = types.SimpleNamespace(frame=row, ctl=ctl, text=text, shown=shown)

        def fit():
            # Once the control is made: the name and description wrap in the room the row leaves beside it.
            try:
                room = max(220, ROW_WIDTH - ctl.winfo_reqwidth() - 24)
                text.wrap = room
                for label in text.winfo_children():
                    label.configure(wraplength=room)
            except tk.TclError:
                pass
        self.after_idle(fit)

        def extra():
            frame = tk.Frame(row, bg=PANEL)
            frame.pack(fill="x", pady=(0, 10), before=separator)
            return frame
        holder.extra = extra
        words = " ".join({name_text, name, desc_text, desc or ""}).lower()
        if group.page.section is not None:  # "controller vibration" finds Vibration under Controller
            words += " " + group.page.section["text"]
        group.page.items.append({"frame": row, "text": words, "section_item": group.page.section, "shown": shown})
        if key:
            self.name_cells[key] = text
            self.rows[key] = holder
            group.page.keys.append(key)
        if shown is not None and not shown():
            row.grid_remove()
        return holder

    def _show_rows(self, *keys):
        """Rows with a shown() test, shown or hidden to match it (while not searching)."""
        for key in keys:
            row = self.rows.get(key)
            if row is None:
                continue
            if self.search.get().strip():
                continue  # the search decides what shows until it's cleared
            if row.shown():
                row.frame.grid()
            else:
                row.frame.grid_remove()

    def _buttons_in(self, row, buttons):
        for i, (text, cmd) in enumerate(buttons):
            PillButton(row.ctl, text, cmd, PANEL).pack(side="left", padx=(0 if i == 0 else 8, 0))

    def _choice(self, group, key, text, values, desc=None, texts=None, listed=False, shown=None):
        """A settings row choosing one of a few values: side by side when they're few and short, else a drop-down.
        The choices show texts(value) (default: CHOICE_LABELS, else the value), translated; the variable holds the
        value itself, so the settings file doesn't change. The values can change later (_set_combo_values)."""
        values = list(values)
        fresh = key not in self.vars  # a second control for a setting (Play's quick settings) shares its variable
        if fresh:
            self.vars[key] = tk.StringVar(value=self.s[key] if self.s[key] in values else DEFAULTS[key])
            self.combo_values[key] = values
            short = CHOICE_LABELS.get(key, {})
            self.combo_texts[key] = texts or (lambda value: short.get(value, value))
            self.controls[key] = []
        v = self.vars[key]
        row = self._row(group, text, desc, key if fresh else None, shown)
        labels = self._choice_labels(key)
        current = lambda: self.combo_values[key].index(v.get()) if v.get() in self.combo_values[key] else -1
        choose = lambda i: v.set(self.combo_values[key][i])
        if not listed and len(labels) <= SEGMENT_COUNT and sum(len(x) for x in labels) <= SEGMENT_CHARS:
            control = Segmented(row.ctl, PANEL, labels, current, choose, v)
        else:
            control = Dropdown(row.ctl, PANEL, labels, current, choose, v)
        control.pack()
        self.controls[key].append(control)
        return row

    def _choice_labels(self, key):
        return [tr_label(self.combo_texts[key](value)) for value in self.combo_values[key]]

    def _set_combo_values(self, key, values):
        values = list(values)
        if values == self.combo_values.get(key):
            return
        self.combo_values[key] = values
        for control in self.controls.get(key, ()):
            control.set_labels(self._choice_labels(key))

    def _toggle(self, group, key, text, desc=None, shown=None):
        """An on/off setting: Disabled | Enabled segments (user, 12 Dec: every on/off setting in the settings)."""
        fresh = key not in self.vars
        if fresh:
            self.vars[key] = tk.BooleanVar(value=bool(self.s[key]))
        v = self.vars[key]
        row = self._row(group, text, desc, key if fresh else None, shown)
        Segmented(row.ctl, PANEL, [tr("Disabled"), tr("Enabled")], lambda: 1 if v.get() else 0,
                  lambda i: v.set(i == 1), v).pack()
        return row

    def _slider(self, group, key, text, lo, hi, step, desc=None, shown=None):
        fresh = key not in self.vars
        if fresh:
            self.vars[key] = tk.IntVar(value=int(self.s[key]))
        v = self.vars[key]
        row = self._row(group, text, desc, key if fresh else None, shown)
        self._slide_bar(row.ctl, v, lo, hi, step, "%" if "%" in text else "").pack()
        return row

    def _slide_bar(self, parent, v, lo, hi, step, unit=""):
        """A slider: a thin trough, amber up to a round amber knob, the value on the right. Click or drag anywhere on
        it; Left/Right move one step when it has the keyboard."""
        holder = tk.Frame(parent, bg=PANEL)
        bar = tk.Canvas(holder, height=24, width=180, bg=PANEL, highlightthickness=1, highlightbackground=PANEL,
                        highlightcolor=ACCENT_HOVER, cursor="hand2", takefocus=1)
        bar.pack(side="left")
        value = tk.Label(holder, font=("Segoe UI Semibold", 10), fg=FG, bg=PANEL, width=5, anchor="e")
        value.pack(side="left", padx=(6, 0))
        pad = 9

        def clamp(x):
            x = lo + round((x - lo) / step) * step
            return max(lo, min(hi, x))

        def draw(*_):
            try:
                cur = clamp(int(v.get()))
            except (tk.TclError, ValueError):
                cur = lo
            w = max(bar.winfo_width() - 2, 40)
            x0, x1, y = pad, w - pad, 12
            x = x0 + (x1 - x0) * (cur - lo) / (hi - lo) if hi > lo else x0
            bar.delete("all")
            round_rect(bar, x0, y - 2, x1, y + 2, 2, fill=TRACK_OFF, outline="")
            round_rect(bar, x0, y - 2, x, y + 2, 2, fill=ACCENT, outline="")
            bar.create_oval(x - 8, y - 8, x + 8, y + 8, fill=ACCENT, outline=FG, width=2)
            value.config(text=f"{cur}{unit}")

        def pick(e):
            w = max(bar.winfo_width() - 2, 40)
            frac = (e.x - pad) / max(w - 2 * pad, 1)
            v.set(clamp(lo + frac * (hi - lo)))
            bar.focus_set()
            return "break"

        def nudge(d):
            v.set(clamp(int(v.get()) + d * step))
            return "break"

        bar.bind("<Button-1>", pick)
        bar.bind("<B1-Motion>", pick)
        bar.bind("<Left>", lambda _e: nudge(-1))
        bar.bind("<Right>", lambda _e: nudge(1))
        bar.bind("<Configure>", draw)
        v.trace_add("write", draw)
        draw()
        return holder

    def _input_device_changed(self, picked=False):
        """Show only the chosen input device's settings, both groups for Auto. KBM picked: mouse look and Direct
        (1:1) start enabled, as the defaults, whatever they were left at. Auto's mouse look is always on and direct
        (its config keeps the game's camera rates), and its aim assist is the game's: those rows are hidden. Its
        mouse camera smoothing is set in the game while the keyboard is in use (src/mouse_look.cpp)."""
        device = self.vars["input_device"].get()
        if device == KBM_DEVICE and picked:
            self.vars["mouse_look"].set(True)
            self.vars["mouse_look_direct"].set(True)
        for group, wanted in ((self.pad_group, device != KBM_DEVICE),
                              (self.kbm_group, device in (AUTO_DEVICE, KBM_DEVICE))):
            if wanted:
                group.frame.grid()
            else:
                group.frame.grid_remove()
        self._show_rows("mouse_look", "mouse_look_direct", "kbm_aim_assist")

    # search, saving -------------------------------------------------------
    def _search_box(self, parent):
        frame = tk.Frame(parent, bg=BG, padx=10, pady=6, highlightthickness=1, highlightbackground=BORDER,
                         highlightcolor=ACCENT_HOVER)
        glass = tk.Canvas(frame, width=15, height=15, bg=BG, highlightthickness=0)
        glass.create_oval(1, 1, 11, 11, outline=DIM, width=1.6)
        glass.create_line(10, 10, 14, 14, fill=DIM, width=1.6, capstyle="round")
        glass.pack(side="left", padx=(0, 8))
        self.search = tk.StringVar()
        entry = tk.Entry(frame, textvariable=self.search, font=("Segoe UI", 10), bg=BG, fg=FG, bd=0, width=20,
                         relief="flat", insertbackground=FG, highlightthickness=0)
        entry.pack(side="left", fill="x", expand=True)
        hint = tk.Label(frame, text=tr("Find a setting…"), font=("Segoe UI", 10), fg=DIM, bg=BG)

        def placeholder(*_):
            if self.search.get() or entry is entry.focus_get():
                hint.place_forget()
            else:
                hint.place(in_=entry, x=0, rely=0.5, anchor="w")
        entry.bind("<FocusIn>", lambda _e: (frame.configure(highlightbackground=ACCENT_HOVER), placeholder()))
        entry.bind("<FocusOut>", lambda _e: (frame.configure(highlightbackground=BORDER), placeholder()))
        entry.bind("<Escape>", lambda _e: self.search.set(""))
        hint.bind("<Button-1>", lambda _e: entry.focus_set())
        self.search.trace_add("write", lambda *_: (placeholder(), self._filter()))
        self.after_idle(placeholder)
        return frame

    def _filter(self):
        """Shows only the rows whose name or description has the search's words, on every settings tab; each tab's
        name says how many it has, and a tab without any is skipped to one with some."""
        words = self.search.get().lower().split()
        counts = {}
        for name, page in self.settings_pages.items():
            n = 0
            for item in page.items:
                if item.get("section"):
                    item["visible"] = []
                    continue
                if item.get("remark"):
                    shown = not words
                else:
                    shown = all(w in item["text"] for w in words)
                    if not words and item.get("shown") is not None:
                        shown = bool(item["shown"]())
                    if shown and words:
                        n += 1
                        if item.get("section_item") is not None:
                            item["section_item"]["visible"].append(item)
                if shown:
                    item["frame"].grid()
                else:
                    item["frame"].grid_remove()
            for item in page.items:
                if item.get("section"):
                    if not words or item["visible"]:
                        item["frame"].grid()
                    else:
                        item["frame"].grid_remove()
            counts[name] = n
            page.canvas.yview_moveto(0)
        for name, label in self.tab_labels.items():
            label.set_count(counts[name] if words else None)
        if words and not counts.get(self.settings_tab):
            best = next((n for n in SETTINGS_TABS if counts.get(n)), None)
            if best:
                self.show_tab(best)
        if words and not any(counts.values()):
            self.no_results.configure(text=tr("No settings match “{query}”.", query=self.search.get().strip()))
            self.no_results.place(in_=self.settings_area, x=0, y=16)
        else:
            self.no_results.place_forget()

    def _autosave(self):
        if self._save_pending:
            self.after_cancel(self._save_pending)
        self._show_saved(False)
        self._save_pending = self.after(500, self._save_now)

    def _save_now(self):
        self._save_pending = None
        try:
            save_settings(self.collect())
        except OSError as e:
            self.status.set(tr("Couldn't save the settings: {error}", error=e))
            return
        self.saved = self._snapshot()
        self._show_saved(True)

    def _show_saved(self, saved):
        try:
            self.saved_dot.delete("all")
            self.saved_dot.create_oval(1, 1, 8, 8, fill=READY if saved else BORDER, outline="")
            self.saved_text.configure(text=tr("Saved") if saved else tr("Saving…"))
        except (tk.TclError, AttributeError):
            pass

    def reset_tab(self):
        """↺ Reset tab: the open settings tab's settings back to their defaults (asked first)."""
        page = self.settings_pages[self.settings_tab]
        if not messagebox.askyesno(tr("Reset tab"), tr("Put the {tab} settings back to their defaults?",
                                                        tab=tr(self.settings_tab))):
            return
        for key in page.keys:
            if key in self.vars and key in DEFAULTS and key not in ("launcher_language", "language", "monitor", "gpu"):
                self.vars[key].set(DEFAULTS[key])

    def refresh_overrides(self):
        """Under each launcher setting that tbc.toml overrides (a value kept from there), a note with the value the
        game will use (GitHub issue 24: Frame rate showed 30 but tbc.toml's frame_rate = 60 was used)."""
        self._override_pending = False
        try:
            if not self.winfo_exists():  # redrawn in another language since this was scheduled
                return
        except tk.TclError:
            return
        try:
            kept, values = self._toml_preview()
        except (OSError, KeyError, ValueError, IndexError):
            kept, values = [], {}
        for key, cell in self.name_cells.items():
            names = [n for n in LAUNCHER_CVARS.get(key, ()) if n in kept]
            label = self.override_labels.get(key)
            if not names:
                if label:
                    label.pack_forget()
                continue
            text = tr("Set in tbc.toml, which the game uses: {values}. Click this setting to use the launcher's value "
                      "again.", values=", ".join(f"{n} = {values.get(n, '?')}" for n in names))
            if label is None:
                label = wrapping(tk.Label(cell, font=("Segoe UI", 8, "bold"), fg=ACCENT, bg=PANEL),
                                 getattr(cell, "wrap", 400))
                self.override_labels[key] = label
            label.configure(text=text)
            label.pack(fill="x", pady=(2, 0))

    def _show_update(self, tag, url, exe_url=None):
        """An update: the sidebar's version box says so (it opens Game setup), and Game setup's update row and the
        Play page show the new version, Download and update and What's new."""
        if self._update_shown:
            return
        self._update_shown = True
        version = tag.lstrip("vV")
        self.update_link.configure(text=tr("Update available") + f": {version}", font=("Segoe UI", 8, "bold"))
        self.update_link.bind("<Button-1>", lambda _e: self.show_tab("Game setup"))
        for row in (self.update_row, self.play_update):
            for child in row.winfo_children():
                child.destroy()
            card = tk.Frame(row, bg=BG, padx=16, pady=12)
            card.pack(fill="x")
            tk.Label(card, text=tr("{version} available (you have {current})", version=version, current=VERSION),
                     font=("Segoe UI Semibold", 10), fg=ACCENT_HOVER, bg=BG).pack(side="left")
            text_link(card, tr("What's new"), lambda: webbrowser.open(url), bg=BG).pack(side="right")
            if exe_url:
                PillButton(card, tr("Download and update"), lambda: self.download_update(version, exe_url), BG,
                           style="accent", font=("Segoe UI Semibold", 9), padx=12, pady=5).pack(side="right",
                                                                                               padx=(0, 14))

    def refresh_last_save(self, saves=None):
        """Where the campaign carries on, on the Play page: the newest checkpoint save's mission, and when."""
        try:
            if saves is None:
                saves = list_saves(user_data_dir(self.info))
            for save in saves:
                mission = read_checkpoint(save["path"])
                if mission:
                    t = time.localtime(save["modified"])
                    self.play_save.configure(text=" · ".join((mission_name(self.info, mission),
                                                              tr("Mission {n} of {total}", n=mission,
                                                                 total=len(MISSIONS)))))
                    self.play_save_date.configure(text=self._date(t) + time.strftime("  %H:%M", t))
                    return
        except (OSError, tk.TclError):
            pass
        try:
            self.play_save.configure(text=tr("No saved games yet. ").strip())
            self.play_save_date.configure(text="")
        except tk.TclError:
            pass

    def save(self):
        """Saves the settings now (they're saved half a second after each change anyway)."""
        if self._save_pending:
            self.after_cancel(self._save_pending)
        self._save_now()

    def _snapshot(self) -> str:
        """The settings as they stand, without the open page (switching pages isn't a change)."""
        return json.dumps({k: v for k, v in self.collect().items() if k not in ("tab", "open_page")}, sort_keys=True,
                          default=str)

    def unsaved(self) -> bool:
        return self._snapshot() != getattr(self, "saved", None)

    def confirm_close(self) -> bool:
        """Closing: a change still waiting for its save is saved first (nothing to ask with the new layout)."""
        if self.unsaved():
            try:
                self.save()
            except tk.TclError:
                pass
        return True

    # actions --------------------------------------------------------------
    def _launcher_language(self, choice):
        """A launcher language picked: the settings saved with it, then the launcher drawn again in it, on the page
        that was open."""
        if choice == self.vars["launcher_language"].get():
            return
        self.vars["launcher_language"].set(choice)
        self.save()
        if self.on_language:
            s = dict(self.collect())
            s["open_page"] = self.open_page
            self.after_idle(self.on_language, s, self.saved)

    def _resolutions(self):
        """Output resolutions: the chosen screen ratio's."""
        return ratio_resolutions(self.vars["screen_ratio"].get())

    def _display_changed(self):
        """Keep the output and render resolutions consistent with the screen ratio and each other."""
        if "render_scale" not in self.controls:
            return  # still building the screen
        resolutions = self._resolutions()
        self._set_combo_values("resolution", resolutions)
        if self.vars["resolution"].get() not in resolutions:
            # Another ratio's output was chosen: the new ratio's default (1440p, 3440x1440, 1920x1200).
            fallback = {RATIOS[1]: SIXTEEN_TEN[1], RATIOS[2]: ULTRAWIDE[1]}.get(self.vars["screen_ratio"].get(),
                                                                                "1440p")
            self.vars["resolution"].set(fallback)  # re-enters
            return
        resolution = self.vars["resolution"].get()
        self._set_combo_values("render_scale", render_scales(resolution))
        current = self.vars["render_scale"].get()
        wanted = matching_scale(resolution, current)
        if wanted != current:
            self.vars["render_scale"].set(wanted)

    def _touched(self, key):
        TOUCHED.add(key)
        if not self._override_pending:  # once per burst of changes (one click can set several settings)
            self._override_pending = True
            self.after_idle(self.refresh_overrides)

    def _toml_preview(self):
        """What Play would do to tbc.toml now: (kept names, the file's values)."""
        s = dict(self.collect())
        screen = (self.winfo_screenwidth(), self.winfo_screenheight())
        wanted = game_cvars(s, screen)
        force = set(wanted) if FORCE_ALL["on"] else touched_cvars(TOUCHED)
        state, kept, _ = sync_game_toml(Path(self.info["exe"]).parent / "tbc.toml", wanted,
                                        s.get("toml_written") or {}, force, write=False)
        return kept, state["file"]

    def use_launcher_settings(self):
        FORCE_ALL["on"] = True
        self.refresh_overrides()
        self.status.set(tr("At the next Play, all of the launcher's settings go into tbc.toml, replacing settings "
                           "changed there or in the game's debug menu."))

    # actions --------------------------------------------------------------

    def collect(self):
        for k, v in self.vars.items():
            self.s[k] = v.get()
        self.s["kbm"] = self.s.get("input_device") == KBM_DEVICE  # what the rest of the launcher reads
        self.s["auto_input"] = self.s.get("input_device") == AUTO_DEVICE
        return self.s

    def check_achievements(self):
        """On opening: when there's no achievement list yet, or one from before every language was in it, read
        it from the game's default.xex (xex_achievements.py) in a background thread, so the Achievements tab
        doesn't wait for the game's first start. The game rewrites the same list whenever it starts."""
        folder = user_data_dir(self.info) / "achievements"
        try:
            lists = sorted(folder.glob("*-list.json")) if folder.is_dir() else []
            # Names in the game's language too: a list read from the retail disc has no Russian (the Russian disc).
            wanted = str(LANGUAGES.get(game_language(self.s, self.info), 1))
            current = bool(lists) and all(wanted in a.get("names", {}) for a in
                                          json.loads(lists[0].read_text(encoding="utf-8")).get("achievements", []))
        except (OSError, ValueError, AttributeError):
            current = False
        xex = Path(self.info["game"]) / "default.xex"
        if current or not xex.is_file():
            return
        result = {}

        def work():
            try:
                result["path"] = xex_achievements.export(xex, user_data_dir(self.info))
            except Exception as e:  # a launcher that can't read it just waits for the game, as before
                result["error"] = e
            result["done"] = True

        threading.Thread(target=work, daemon=True).start()
        self.after(300, self._poll_achievements, result, 100)

    def _poll_achievements(self, result, tries):
        try:
            if not self.winfo_exists():
                return
            if not result.get("done"):
                if tries > 0:
                    self.after(300, self._poll_achievements, result, tries - 1)
                return
            if result.get("path"):
                self.refresh_achievements()
        except tk.TclError:
            pass

    def check_updates(self, manual):
        """Asks GitHub for the newest release in a background thread. On opening (manual=False)
        only a newer release shows; from the button, the status line also says when this is the
        newest or GitHub couldn't be reached."""
        result = {}
        threading.Thread(target=lambda: result.update(found=latest_release(), done=True), daemon=True).start()
        if manual:
            self.status.set(tr("Checking for updates..."))
        self.after(300, self._poll_update, result, manual, 40)

    def _poll_update(self, result, manual, tries):
        # Tk isn't called from the check's thread: the window looks for its answer every 300 ms.
        try:
            if not self.winfo_exists():
                return
            if not result.get("done"):
                if tries > 0:
                    self.after(300, self._poll_update, result, manual, tries - 1)
                elif manual:
                    self.status.set(tr("Couldn't reach GitHub to check for updates."))
                return
            found = result.get("found")
            if found and version_key(found[0]) > version_key(VERSION):
                self._show_update(*found)
                if manual:
                    self.status.set(tr("Version {version} is out: \"Download and update\" on the Game setup tab.",
                                       version=found[0].lstrip('vV')))
            elif manual:
                self.status.set(tr("You have the latest version ({version}).", version=VERSION) if found
                                else tr("Couldn't reach GitHub to check for updates."))
        except tk.TclError:  # the view was replaced (reinstall) meanwhile
            pass

    def download_update(self, version, exe_url):
        """Downloads the new release's exe beside the launcher's settings, then offers to start it.
        The new launcher opens on the same install and asks for the reinstall (the rebuild
        notice), which also makes it the launcher the desktop shortcut starts."""
        dest = LAUNCHER_HOME / "updates" / (f"BourneConspiracy-{version}.exe" if IS_WINDOWS
                                             else f"BourneConspiracy-{version}")
        state = {"frac": None, "done": False, "error": None}

        def work():
            try:
                download_file(exe_url, dest, lambda f: state.update(frac=f))
            except Exception as e:  # network, disk: reported below
                state["error"] = e
            state["done"] = True

        def poll():
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            if not state["done"]:
                f = state["frac"]
                self.status.set(tr("Downloading {version}...", version=version) +
                                (f" {int(f * 100)}%" if f is not None else ""))
                self.after(250, poll)
                return
            if state["error"]:
                self.status.set(tr("Download failed ({error}). Use \"What's new\" to download it yourself.",
                                   error=state['error']))
                return
            self.status.set(tr("Downloaded {version} to {folder}.", version=version, folder=dest.parent))
            if messagebox.askyesno(tr("Update"), tr("{version} is downloaded.\n\nStart it now? This launcher closes, "
                                                    "and the new one asks you to reinstall the game (pick your disc "
                                                    "image) so the game is rebuilt with the update.",
                                                    version=version)):
                try:
                    if not IS_WINDOWS:
                        dest.chmod(0o755)
                    start_game([str(dest)], dest.parent)
                except OSError as e:
                    messagebox.showerror(tr("Update"), tr("Couldn't start {file}: {error}", file=dest, error=e))
                    return
                self.winfo_toplevel().destroy()

        threading.Thread(target=work, daemon=True).start()
        self.status.set(tr("Downloading {version}...", version=version))
        self.after(250, poll)

    def show_keys(self):
        win = tk.Toplevel(self)
        win.title(tr("Keyboard and mouse"))
        win.configure(bg=BG)
        win.transient(self.winfo_toplevel())
        win.resizable(False, False)
        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", expand=True, padx=22, pady=(16, 8))
        row = 0
        for title, keys in CONTROLS:
            tk.Label(body, text=tr(title), font=("Segoe UI", 11, "bold"), fg=ACCENT, bg=BG, anchor="w"
                     ).grid(row=row, column=0, columnspan=2, sticky="w", pady=(10 if row else 0, 2))
            row += 1
            for key, action in keys:
                tk.Label(body, text=tr(key), font=("Segoe UI", 10, "bold"), fg=FG, bg=BG, anchor="w"
                         ).grid(row=row, column=0, sticky="w", padx=(0, 18))
                tk.Label(body, text=tr(action), font=("Segoe UI", 10), fg=FG, bg=BG, anchor="w"
                         ).grid(row=row, column=1, sticky="w")
                row += 1
        tk.Label(body, text=tr("The layout is fixed: the prompts and the key images in the game are drawn for it."),
                 font=("Segoe UI", 8), fg=DIM, bg=BG, anchor="w").grid(row=row, column=0, columnspan=2,
                                                                       sticky="w", pady=(12, 0))
        foot = tk.Frame(win, bg=BG)
        foot.pack(fill="x", padx=22, pady=(4, 16))
        tk.Button(foot, text=tr("Close"), width=10, command=win.destroy, font=("Segoe UI", 10), bd=0, pady=4
                  ).pack(side="right")
        link_button(foot, tr("Full page with notes"), lambda: webbrowser.open(CONTROLS_URL)).pack(side="left")
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()
        win.focus_set()

    def open_logs(self):
        folder = logs_dir(self.info)
        try:
            open_path(str(folder))
        except OSError as e:
            messagebox.showerror(tr("Open logs"), tr("Couldn't open {folder}: {error}", folder=folder, error=e))

    def clear_shader_cache(self):
        """Deletes the shader caches (shader_cache_dirs): the game builds them again as it goes."""
        title = tr("Shader cache")
        folders = [f for f in shader_cache_dirs(self.info) if f.is_dir()]
        if not folders:
            self.status.set(tr("The shader cache is already empty: the game builds it as it goes."))
            return
        if not messagebox.askyesno(title, tr("Delete the shader cache? The game builds it again as it meets the "
                                             "shaders (some stutter at first).")):
            return
        for folder in folders:
            try:
                shutil.rmtree(folder)
            except OSError as e:
                messagebox.showerror(title, tr("Couldn't delete {folder}: {error}\nIs the game still running?",
                                               folder=folder, error=e))
                return
        self.status.set(tr("Shader cache cleared: the game builds it again as it goes."))

    def open_saves(self):
        folder = user_data_dir(self.info)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            open_path(str(folder))
        except OSError as e:
            messagebox.showerror(tr("Saves"), tr("Couldn't open {folder}: {error}", folder=folder, error=e))

    def backup_saves(self):
        try:
            out = backup_saves(self.info)
        except (OSError, zipfile.BadZipFile) as e:
            messagebox.showerror(tr("Back up saves"), tr("Couldn't back up the saves: {error}", error=e))
            return
        messagebox.showinfo(tr("Back up saves"), tr("Saved {file} to {folder}.\n\nTo put it back, use Restore saves... "
                                                    "on this tab.", file=out.name, folder=out.parent))
        try:
            open_path(str(out.parent))
        except OSError:
            pass

    def restore_saves(self):
        """Restore saves... (user, 12 Dec, from the 007 launcher): pick a backup, confirm, and it replaces the saves;
        the current ones are backed up first, so a restore can itself be undone."""
        title = tr("Restore saves")
        if game_running():
            messagebox.showerror(title, tr("Close the game first: it's still running."))
            return
        folder = user_data_dir(self.info) / "backups"
        path = filedialog.askopenfilename(title=tr("Choose a saves backup"),
                                          initialdir=str(folder) if folder.is_dir() else None,
                                          filetypes=[(tr("Saves backups"), "*.zip"), (tr("All files"), "*.*")])
        if not path:
            return
        backup = Path(path)
        try:
            saves_backup_entries(backup)
        except (OSError, ValueError, zipfile.BadZipFile):
            messagebox.showerror(title, tr("{file} isn't a saves backup made by the launcher.", file=backup.name))
            return
        if not messagebox.askyesno(title, tr("Replace your saves with the backup {file}?\n\nYour current saves are "
                                             "backed up first, so you can go back to them.", file=backup.name)):
            return
        try:
            before = restore_saves(self.info, backup)
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            messagebox.showerror(title, tr("Couldn't restore the saves: {error}", error=e))
            self.refresh_saves()
            return
        self.refresh_saves()
        messagebox.showinfo(title, tr("Restored {file}.", file=backup.name) + (
            "\n\n" + tr("Your saves from before are in {backup}.", backup=before) if before else ""))

    def refresh_saves(self):
        """The Saves tab's list: every saved game in the saves folder (list_saves)."""
        root = user_data_dir(self.info)
        self.saves_tree.delete(*self.saves_tree.get_children())
        self.save_paths = {}
        saves = list_saves(root)
        self.refresh_last_save(saves)
        for i, save in enumerate(saves):
            iid = str(i)
            self.save_paths[iid] = save["path"]
            try:
                mission = read_checkpoint(save["path"])
            except OSError:
                mission = None
            self.saves_tree.insert("", "end", iid=iid, tags=("odd",) if i % 2 else (), values=(
                mission_name(self.info, mission) if mission else "", save["name"],
                self._date(time.localtime(save["modified"])) + time.strftime("  %H:%M", time.localtime(save["modified"])),
                tr("{n} KB", n=f"{save['size'] / 1024:.0f}")))
        where = tr("Saves folder: {folder}", folder=root)
        count = (tr("{n} saved game. ", n=1) if len(saves) == 1 else tr("{n} saved games. ", n=len(saves))) if saves \
            else tr("No saved games yet. ")
        self.saves_label.configure(text=count + where + "\n" + tr("Double-click a save to open its folder."))

    @staticmethod
    def _date(t):
        """A day in the launcher's language: 17 Nov 2026 (the month's short name from the translations)."""
        months = tr("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec").split()
        return f"{t.tm_mday} {months[t.tm_mon - 1]} {t.tm_year}"

    def open_save_folder(self):
        sel = self.saves_tree.selection()
        if sel and sel[0] in self.save_paths:
            try:
                open_path(str(self.save_paths[sel[0]]))
            except OSError as e:
                messagebox.showerror(tr("Saves"), tr("Couldn't open the folder: {error}", error=e))

    def refresh_achievements(self):
        """The Achievements tab: every achievement, unlocked first (newest first), with icon, description,
        gamerscore and when it was unlocked."""
        box = self.achievements_box
        for child in box.winfo_children():
            child.destroy()
        try:
            language = self.vars["language"].get()  # the achievements' names: the game's language
            items = load_achievements(self.info, LANGUAGES.get(language, 1))
        except (OSError, ValueError, KeyError) as e:
            tk.Label(box, text=tr("Couldn't read the achievements: {error}", error=e), font=("Segoe UI", 10), fg=FG, bg=PANEL
                     ).pack(anchor="w")
            return
        if not items:
            tk.Label(box, text=tr("Start the game once (to the title screen) and its achievements appear here."),
                     font=("Segoe UI", 10), fg=FG, bg=PANEL).pack(anchor="w")
            return
        got = [a for a in items if a["unlocked"]]
        score = sum(int(a["gamerscore"]) for a in got)
        total = sum(int(a["gamerscore"]) for a in items)
        tk.Label(box, text=tr("{got} of {total} unlocked    {score} of {max} G", got=len(got), total=len(items),
                              score=score, max=total), font=("Segoe UI", 11, "bold"),
                 fg=FG, bg=PANEL, anchor="w").pack(fill="x", pady=(0, 8))
        outer = tk.Frame(box, bg=PANEL)
        outer.pack(fill="both", expand=True)
        canvas = tk.Canvas(outer, bg=PANEL, highlightthickness=0)
        bar = SlimScrollbar(outer, canvas.yview, PANEL)
        rows = tk.Frame(canvas, bg=PANEL)
        rows.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        window = canvas.create_window((0, 0), window=rows, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.scrollers["Achievements"] = canvas  # the wheel scrolls it (_wheel)
        self.achievement_images = []  # keep the icons alive
        items = sorted(got, key=lambda a: time.mktime(a["unlocked"]), reverse=True) + [a for a in items if not a["unlocked"]]
        for i, a in enumerate(items):
            bg = BG if a["unlocked"] else PANEL
            row = tk.Frame(rows, bg=bg, padx=8, pady=6)
            row.pack(fill="x", pady=2)
            icon = None
            if a.get("icon_path") and a["icon_path"].is_file():
                try:
                    icon = tk.PhotoImage(file=str(a["icon_path"]))
                    if icon.width() >= 64:
                        icon = icon.subsample(max(1, icon.width() // 48))
                    self.achievement_images.append(icon)
                except tk.TclError:
                    icon = None
            holder = tk.Frame(row, bg=bg, width=48, height=48)
            holder.grid(row=0, column=0, rowspan=2, padx=(0, 10))
            holder.grid_propagate(False)
            if icon:
                tk.Label(holder, image=icon, bg=bg).place(relx=0.5, rely=0.5, anchor="center")
            dim = not a["unlocked"]
            tk.Label(row, text=a["name"], font=("Segoe UI", 10, "bold"), fg=DIM if dim else FG, bg=bg,
                     anchor="w").grid(row=0, column=1, sticky="w")
            desc = a["description"] if a["unlocked"] or not a.get("locked_description") else a["locked_description"]
            tk.Label(row, text=desc, font=("Segoe UI", 9), fg=DIM, bg=bg, anchor="w", justify="left",
                     wraplength=420).grid(row=1, column=1, sticky="w")
            if a["unlocked"]:
                when = tr("Unlocked {date}", date=self._date(a["unlocked"]))
            else:
                when = tr("Locked")
            tk.Label(row, text=f"{a['gamerscore']} G", font=("Segoe UI", 10, "bold"), fg=ACCENT if a["unlocked"] else DIM,
                     bg=bg).grid(row=0, column=2, sticky="e", padx=(10, 0))
            tk.Label(row, text=when, font=("Segoe UI", 8), fg=DIM, bg=bg).grid(row=1, column=2, sticky="e", padx=(10, 0))
            row.columnconfigure(1, weight=1)

    def crash_report(self):
        try:
            out = save_crash_report(self.info)
        except OSError as e:
            messagebox.showerror(tr("Crash report"), tr("Couldn't save the report: {error}", error=e))
            return
        messagebox.showinfo(tr("Crash report"), tr("Saved {file} to {folder}.\n\nAttach it when you report a problem. "
                                                   "It contains the game log, your launcher settings and any crash "
                                                   "dump (no game files).", file=out.name, folder=out.parent))

    def quit_launcher(self):
        if self.confirm_close():
            self.winfo_toplevel().destroy()

    def play(self):
        if self.needs_rebuild and not messagebox.askyesno(
                tr("Play"), tr("The game hasn't been rebuilt for {version} yet, so this version's changes aren't "
                               "in it, and its new settings may not work.\n\nPlay anyway? (Reinstall now to rebuild "
                               "it.)", version=VERSION)):
            return
        if self.exe_mismatch and not messagebox.askyesno(
                tr("Play"), tr("tbc.exe isn't the game this install built, so settings and fixes may not match.\n\n"
                               "Play anyway? (Reinstall now to rebuild it.)")):
            return
        s = self.collect()
        save_settings(s)
        self.saved = self._snapshot()
        exe, game = Path(self.info["exe"]), Path(self.info["game"])
        try:
            summary = apply_game_config(game, s)
        except PermissionError:
            messagebox.showerror(tr("Play"), tr("Couldn't update the game's config files. Is the game already running?"))
            return
        except Exception as e:  # keep the launcher usable even if config editing fails
            if not messagebox.askyesno(tr("Play"), tr("Couldn't apply the config settings ({error}).\n\nStart the "
                                                      "game with its original config instead?", error=e)):
                return
            summary = tr("config unchanged")
        try:
            apply_intro_skip(game, False)  # undo the removed "skip intro" option, if it was used
        except OSError as e:
            messagebox.showwarning(tr("Play"), tr("Couldn't change the intro movies ({error}). Starting anyway.",
                                                  error=e))
        missing = missing_intro_movies(game)
        if missing and not messagebox.askyesno(
                tr("Play"), tr("The intro videos {names} are missing from the game files. Without them the game can "
                               "get stuck on the loading screen when you continue a save.\n\nPlay anyway?",
                               names=", ".join(missing))):
            return
        log = Path(self.info.get("root", exe.parent)) / "game.log"
        rotate_game_log(log)
        screen = (self.winfo_screenwidth(), self.winfo_screenheight())
        wanted = game_cvars(s, screen)
        force = set(wanted) if FORCE_ALL["on"] else touched_cvars(TOUCHED)
        try:
            s["toml_written"], kept, defaulted = sync_game_toml(exe.parent / "tbc.toml", wanted,
                                                                s.get("toml_written") or {}, force)
        except OSError as e:
            messagebox.showerror(tr("Play"), tr("Couldn't write the game's settings file, tbc.toml ({error}). Is the "
                                                "game already running?", error=e))
            return
        TOUCHED.clear()
        FORCE_ALL["on"] = False
        save_settings(s)
        self.saved = self._snapshot()
        self.refresh_overrides()
        if kept:
            summary += "; " + tr("from tbc.toml: {names}", names=", ".join(kept))
        if defaulted:
            summary += "; " + tr("{count} at the game's defaults (left out of tbc.toml)", count=len(defaulted))
        args = [str(exe), "--game_data_root", str(game)] + game_args(s, screen) + ["--log_file", str(log)]
        args += user_data_args(self.info, exe)
        try:
            if not (any(exe.parent.glob("rexgpu-native*.dll")) or any(exe.parent.glob("librexgpu-native*.so"))):
                messagebox.showerror(tr("Play"), tr("The renderer isn't installed next to the game (rexgpu-native is "
                                                    "missing). Repair the install from the Game setup tab."))
                return
            start_game(args, exe.parent, game_env(s))
        except OSError as e:
            messagebox.showerror(tr("Play"), tr("Couldn't start the game: {error}", error=e))
            return
        self.status.set(tr("Started with {summary}.", summary=summary))
        if s["close_on_play"]:
            self.after(800, self.winfo_toplevel().destroy)


# The window's size: fixed (user, 12 Dec), 1000 by 790 as the mockup (14 Dec), never more than the screen allows;
# the pages scroll when they don't fit.
WINDOW_WIDTH, WINDOW_HEIGHT = 1000, 790


class Launcher:
    def __init__(self):
        self.root = make_root(APP_NAME)
        self.base_height = min(WINDOW_HEIGHT, self.root.winfo_screenheight() - 80)
        self.root.geometry(f"{WINDOW_WIDTH}x{self.base_height}")
        self.root.resizable(False, False)
        # Tk makes the window's frame again when it stops being resizable, and the new frame has Windows' plain title
        # bar: the theme's colours put back on it.
        style_title_bar(self.root)
        self.view = None
        s = load_settings()
        launcher_text.set_language(launcher_language(s, load_install()))
        info = load_install()
        if info:
            threading.Thread(target=repair_launcher_and_shortcut, args=(info,), daemon=True).start()
            self.show_settings(info)
        else:
            self.show_install(first_time=True)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _swap(self, view):
        # The window's title in the launcher's language, set again each time a screen is drawn (the language can
        # change: RU | EN, a reinstall in Windows' language).
        self.root.title(tr(APP_NAME))
        if self.view:
            self.view.destroy()
        self.view = view
        view.pack(fill="both", expand=True)

    def show_settings(self, info, settings=None, saved=None):
        self._swap(SettingsView(self.root, info, on_reinstall=lambda: self.show_install(), on_locate=self.locate,
                                on_language=lambda s, done: self._relabel(info, s, done), settings=settings,
                                saved=saved))

    def _relabel(self, info, s, saved):
        """The launcher in another language: the settings screen drawn again with the settings as they stood."""
        launcher_text.set_language(launcher_language(s, info))
        self.show_settings(info, settings=s, saved=saved)

    def show_install(self, first_time=False, iso="", folder=None, game_language=None):
        info = load_install()
        s = load_settings()
        default = Path(info["root"]) if info and info.get("root") else None
        back = None if first_time else (lambda: (self._launcher_language(), self.show_settings(load_install())))
        # The game's language in step 1: the launcher's setting once installed (a first install starts in Windows'
        # language). The install screen itself is in Windows' language (user, 5 Dec): no language picker there.
        game_language = game_language or (s.get("language") if info else None)
        # Windows' language decides the installer's (user, 6 Dec), a reinstall of the Russian disc too; the game's
        # language then decides the launcher's and the game's (installed()).
        launcher_text.set_language(launcher_text.system_language())
        view = InstallView(self.root, on_installed=self.installed, on_back=back, default_dir=default, iso=iso,
                           game_language=game_language)
        if folder:
            view.dir_var.set(folder)
        if first_time:
            self._link_locate(view)
        self._swap(view)

    @staticmethod
    def _launcher_language():
        """Back from the install screen (which is in Windows' language): the launcher's own language again."""
        launcher_text.set_language(launcher_language(load_settings(), load_install()))

    def _link_locate(self, view):
        link_button(view, tr("Already installed? Locate tbc.exe..."), self.locate).pack(anchor="w", padx=28, pady=(8, 0))

    def installed(self, exe, game, root):
        # The game's language picked in the installer: the launcher's Game language setting, written at the next Play.
        # After an install the launcher starts in the game's language (as the 007 launcher's, user 6 Dec).
        language = getattr(self.view, "game_language", None)
        info = save_install(exe, game, root)
        s = load_settings()
        if language and s.get("language") != language:
            s["language"] = language
            TOUCHED.add("language")
        s["launcher_language"] = launcher_choices(s, info)[0]
        try:
            save_settings(s)
        except OSError:
            pass
        self._launcher_language()
        self.show_settings(info)

    def locate(self):
        exe = filedialog.askopenfilename(title=tr("Locate tbc.exe"),
                                         filetypes=[("tbc.exe", "tbc.exe"), (tr("Programs"), "*.exe")] if IS_WINDOWS
                                         else [(EXE_NAME, EXE_NAME), (tr("All files"), "*")])
        if not exe:
            return
        game = filedialog.askdirectory(title=tr("Choose the extracted game folder (the one with default.xex)"))
        if not game:
            return
        if not (Path(game) / "default.xex").is_file():
            messagebox.showerror(tr("Locate"), tr("That folder doesn't contain default.xex."))
            return
        info = save_install(exe, game)
        self._launcher_language()
        self.show_settings(info)

    def on_close(self):
        if isinstance(self.view, SettingsView) and not self.view.confirm_close():
            return
        if isinstance(self.view, InstallView) and self.view.busy():
            if not messagebox.askyesno(tr("Install running"), tr("An install is still running. Quit anyway?\nRunning "
                                                                 "the launcher again will pick up where it left off.")):
                return
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Launcher().run()
