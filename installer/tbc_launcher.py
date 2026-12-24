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
from tkinter import filedialog, messagebox
from tkinter import font as tkfont

import launcher_text
import launcher_ui as ui
import problem_report
import tbc_config as cfg
import tbc_reticle
import xex_achievements
from launcher_text import tr, tr_label
from tbc_installer import (APP_NAME, EXE_NAME, IS_WINDOWS, hardware_summary, LAUNCHER_EXE_NAME, LAUNCHER_HOME,
                           InstallView, data_home, desktop_dir, game_languages, install_info_path, make_root,
                           open_path, resource_dir, shortcut_path, shortcut_target, start_game, style_title_bar,
                           write_shortcut)

VERSION = "0.4.3"
# Update check: the newest release on GitHub, asked once when the launcher opens.
RELEASES_API = "https://api.github.com/repos/thegh0sts/bourne-conspiracy-x360-recomp/releases/latest"
RELEASES_URL = "https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/releases/latest"
# The keyboard-and-mouse layout, explained (the "Key binds" window's full-page link).
CONTROLS_URL = "https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/docs/keyboard-and-mouse.md"
SETTINGS_PATH = LAUNCHER_HOME / "settings.json"
# The colours, fonts and controls are launcher_ui.py's (the 007 launcher's design in Bourne's colours, 24 Dec).
# The last launcher version whose changes need the game rebuilt (src/, the SDK, the build). A
# launcher-only release leaves this alone, so games built with it aren't asked to reinstall.
GAME_VERSION = "0.4.3"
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
# Where the achievement pop-up shows, in the order of the game's --popup_position (1 to 6; from the 007 launcher, 24
# Dec: the native renderer's new pop-up, native-plugin/patches/0045).
POPUP_POSITIONS = ["Top left", "Top", "Top right", "Bottom left", "Bottom", "Bottom right"]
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
    "overlay_opacity": 75,  # the detailed FPS counter's box (--overlay_opacity, 50-100)
    "achievement_popups": True,
    "popup_position": "Bottom right",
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
    # Cheats (src/cheats.cpp; user, 24 Dec, as the 007 port's): with any on, achievements can't be earned.
    "cheat_infinite_health": False,
    "cheat_infinite_ammo": False,
    "cheat_bottomless_clips": False,
    "cheat_one_hit_kills": False,
    "cheat_infinite_adrenaline": False,
    "cheat_infinite_instinct": False,
    "cheat_auto_qte": False,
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
    if s.get("popup_position") not in POPUP_POSITIONS:
        s["popup_position"] = DEFAULTS["popup_position"]
    try:
        s["overlay_opacity"] = min(100, max(50, int(s.get("overlay_opacity", 75))))
    except (TypeError, ValueError):
        s["overlay_opacity"] = DEFAULTS["overlay_opacity"]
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


# Copy report (from the 007 launcher's 0.5.0, 24 Dec): the launcher settings it doesn't list.
NOT_REPORTED = ("language", "launcher_language", "kbm", "auto_input", "toml_written", "tab", "open_page")


def changed_settings(s) -> list:
    """"name: value" for every launcher setting that isn't at its default, by its name in settings.json."""
    return [f"{key}: {s.get(key, default)}" for key, default in DEFAULTS.items()
            if s.get(key, default) != default and key not in NOT_REPORTED]


def report_text(info, s, screen, kept=()) -> str:
    """What a bug report needs, short enough to paste into one: the versions, the PC, the settings that were changed
    and the end of the last log. In English whatever the launcher's language, and without anything personal
    (problem_report.py's clean). kept: "name = value" for settings the game takes from tbc.toml instead."""
    gpus = vulkan_gpus()
    used = game_gpu(s.get("gpu", "Auto"))
    card = f"{used[0]}, {used[1] / 2 ** 30:.0f} GB" if used else "no Vulkan graphics card found"
    others = [g for g in gpus if not used or g != used[0]]
    exe = Path(info["exe"])
    lines = [
        "The Bourne Conspiracy - problem report",
        f"Launcher {VERSION}, game built with {built_version(info)}" +
        (f", tbc.exe {exe_version(exe)}" if exe.is_file() and exe_version(exe) else ""),
        f"Game language: {game_language(s, info)} (disc: {', '.join(disc_languages(info))})",
        f"System: {problem_report.system_name()}",
        f"PC: {hardware_summary()}",
        f"Graphics: {card}" + (f" (also: {', '.join(others)})" if others else ""),
        "Screen: {} x {}".format(*screen) + (f", {monitor_count()} screens" if monitor_count() > 1 else ""),
    ]
    mismatch = exe_mismatch(info)
    if mismatch:
        lines.append(f"The game program isn't this install's: found {mismatch[0] or 'an unmarked build'}, "
                     f"expected {mismatch[1]}")
    lines += ["", "Changed settings:"] + ([f"- {x}" for x in changed_settings(s)] or ["- none"])
    if kept:
        lines += ["", "Taken from tbc.toml instead of the launcher:"] + [f"- {x}" for x in kept]
    log = logs_dir(info) / "game.log"
    log = log if log.is_file() else None
    exe_logs = exe.parent / "logs"
    crashes = sorted(exe_logs.glob("crash-*.txt"), key=lambda p: p.stat().st_mtime) if exe_logs.is_dir() else []
    # Only a crash of the session the log is from, not one from weeks ago.
    if crashes and (log is None or crashes[-1].stat().st_mtime > log.stat().st_mtime - 600):
        crash = [x[:problem_report.LINE_LENGTH] for x in problem_report.read_end(crashes[-1])[:40]]
        lines += ["", "Crash:", "```"] + crash + ["```"]
    if log is None:
        lines += ["", "No log: the game hasn't been started from the launcher yet."]
    else:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(log.stat().st_mtime))
        lines += ["", f"End of {log.name}, {when}:", "```"] + problem_report.log_head(log) + ["..."] + \
            problem_report.log_end(log) + ["```"]
    folders = [info.get("root"), info.get("exe"), exe.parent, info.get("game"), user_data_dir(info), documents_dir(),
               desktop_dir(), LAUNCHER_HOME, Path.home()]
    return problem_report.clean("\n".join(lines), folders) + "\n"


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
    c["overlay_opacity"] = int(s.get("overlay_opacity", 75))
    c["achievement_popups"] = bool(s.get("achievement_popups", True))
    c["popup_position"] = POPUP_POSITIONS.index(s.get("popup_position", "Bottom right")) + 1
    c["discord_presence"] = bool(s.get("discord_presence", True))
    c["cheat_infinite_health"] = bool(s.get("cheat_infinite_health"))
    c["cheat_infinite_ammo"] = bool(s.get("cheat_infinite_ammo"))
    c["cheat_bottomless_clips"] = bool(s.get("cheat_bottomless_clips"))
    c["cheat_one_hit_kills"] = bool(s.get("cheat_one_hit_kills"))
    c["cheat_infinite_adrenaline"] = bool(s.get("cheat_infinite_adrenaline"))
    c["cheat_infinite_instinct"] = bool(s.get("cheat_infinite_instinct"))
    c["cheat_auto_qte"] = bool(s.get("cheat_auto_qte"))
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
    "overlay_opacity": ("overlay_opacity",),
    "popup_position": ("popup_position",),
    "discord_presence": ("discord_presence",),
    "cheat_infinite_health": ("cheat_infinite_health",),
    "cheat_infinite_ammo": ("cheat_infinite_ammo",),
    "cheat_bottomless_clips": ("cheat_bottomless_clips",),
    "cheat_one_hit_kills": ("cheat_one_hit_kills",),
    "cheat_infinite_adrenaline": ("cheat_infinite_adrenaline",),
    "cheat_infinite_instinct": ("cheat_infinite_instinct",),
    "cheat_auto_qte": ("cheat_auto_qte",),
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


# --------------------------------------------------------------------------
# UI
# --------------------------------------------------------------------------

# The launcher's layout since 24 Dec (user: "import the new launcher design from QOS while keeping the original bourne
# colour theme"; the 007 launcher's 0.5.0, after the NHL 19 launcher): the title and the pages across the top,
# Settings' tabs under them, one list of rows with the control at the right (every choice and on/off a selector), a
# column of cards beside it that explains the row the mouse is on, and a bar at the bottom with the version, the status
# and Play. launcher_ui.py has the controls and the window (Shell). The Play page and the sidebar are gone: the last
# save, the graphics card and an update are cards, "Close launcher when the game starts" is on Game setup.
NAV = ("Settings", "Saves", "Achievements", "Credits")
SETTINGS_TABS = ("Game setup", "Display", "Graphics", "Audio", "Camera", "Controls", "Key binds", "Cheats")
# The card beside a page's rows while no row with more to say is pointed at.
ABOUT = {
    "Game setup": ("Your install", "Saves and settings stay when you install again."),
    "Graphics": ("Original look", "The defaults keep the picture as the game drew it in 2008."),
    "Audio": ("Sound", "Changes are heard the next time the game starts."),
    "Camera": ("Camera", "For the controller and the mouse alike, except where a setting says otherwise."),
    "Controls": ("In the game", "The buttons on screen change with the device you use."),
    "Cheats": ("Achievements", "While any cheat is on, achievements can't be earned. The ones you have stay."),
    "Key binds": ("Good to know", "The layout is fixed: the prompts and the key images in the game are drawn for it."),
    "Saves": ("Backups", "Restore keeps a copy of the saves it replaces. Double-click a save to open its folder."),
    "Achievements": ("Unlocked as you play", "Kept on this PC."),
    "Credits": ("Trademarks", "The Bourne Conspiracy is a trademark of its owners. This project is not affiliated with "
                              "or endorsed by Microsoft, Activision, High Moon Studios or the Ludlum estate."),
}


def screen_size(widget):
    """The main screen's own size in pixels, asked of Windows itself."""
    if IS_WINDOWS:
        import ctypes
        mode = ctypes.create_string_buffer(220)  # DEVMODEW: dmSize at 68, dmPelsWidth at 172, dmPelsHeight at 176
        ctypes.c_uint16.from_buffer(mode, 68).value = 220
        try:
            if ctypes.windll.user32.EnumDisplaySettingsW(None, -1, mode):  # -1: ENUM_CURRENT_SETTINGS
                w, h = (ctypes.c_uint32.from_buffer(mode, at).value for at in (172, 176))
                if w and h:
                    return w, h
        except (AttributeError, OSError):
            pass
    return widget.winfo_screenwidth(), widget.winfo_screenheight()


class Group:
    """Rows of a page that show and hide together. items: its rows, headings and remarks, and the groups in it."""

    def __init__(self, parent, page):
        self.frame = tk.Frame(parent.frame if parent else page.column.inner, bg=ui.BG)
        self.frame.columnconfigure(0, weight=1)
        self.page, self.parent, self.shown, self.items, self.next = page or self, parent, True, [], 0
        self.gridded = True
        if parent:
            parent.place(self.frame)
            parent.items.append(self)

    def place(self, widget, **kw):
        widget.grid(row=self.next, column=0, sticky="ew", **kw)
        self.next += 1
        return widget

    def walk(self, shown=True):
        """(item, whether its groups are shown) for everything in it."""
        shown = shown and self.shown
        for item in self.items:
            if isinstance(item, Group):
                yield from item.walk(shown)
            else:
                yield item, shown

    def lay_out(self):
        """Shows what's on (item.on) and hides the rest; a group with nothing on is hidden itself, as an emptied
        frame would keep its height. True when anything is on."""
        any_on = False
        for item in self.items:
            on = item.lay_out() if isinstance(item, Group) else item.on
            any_on = any_on or on
            show(item, on)
        return any_on


def show(item, on):
    if on != item.gridded:
        item.gridded = on
        item.frame.grid() if on else item.frame.grid_remove()


class Page(Group):
    """A page's rows, in a column of its own (Settings' tabs share one). keys: the settings on it."""

    def __init__(self, name, column):
        self.column, self.name, self.keys, self.section = column, name, [], None
        super().__init__(None, self)
        self.page = self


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


# Button texts for the settings' choices: shorter than the saved values (which stay as they were, so existing
# settings keep working). Translated with tr_label.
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

# The Credits page: (name, what it gave the port, website or None), as in the README's Credits. Names aren't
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
    ("Inter", "The font of the FPS counter and the achievement pop-ups. SIL Open Font License.",
     "https://github.com/rsms/inter"),
]


def unit_less(name):
    """A slider's name without "(%)": its value shows the unit (the translations keep the same brackets)."""
    return re.sub(r"\s*\(%\)", "", name)


class SettingsView(ui.Shell):
    def __init__(self, master, info, on_reinstall, on_locate, on_language=None, settings=None, saved=None):
        """settings / saved: when drawn again in another launcher language (on_language), the settings as they stood
        and what was saved."""
        super().__init__(master, tabs=True)
        self.info, self.on_reinstall, self.on_locate, self.on_language = info, on_reinstall, on_locate, on_language
        self.s = dict(settings) if settings else load_settings()
        self.s["language"] = game_language(self.s, info)  # a one-language disc: always its language
        self.vars = {}
        self.rows = {}  # each setting's row, for the changed dot and the "set in tbc.toml" note under it
        self.override_labels = {}
        self.controls, self.combo_values, self.combo_texts = {}, {}, {}  # choices whose values can change
        self.pages, self.columns = {}, {}
        self.tip = None
        self.update = None  # (version, its page, its file) once there's a newer one
        self.saves = []
        self._ready = self._layout_pending = False
        self.choices = launcher_choices(self.s, info)
        self.vars["launcher_language"] = tk.StringVar(value=launcher_language(self.s, info))
        # The game was built before the last version with game changes (GAME_VERSION): they aren't in it until
        # it's reinstalled (rebuilt), so say so where it can't be missed.
        self.needs_rebuild = version_key(built_version(info)) < version_key(GAME_VERSION)
        # tbc.exe isn't the build this install made, e.g. copied in from an older install (GitHub issue 24).
        self.exe_mismatch = None if self.needs_rebuild else exe_mismatch(info)
        # The intro logo movies deleted from the game files (GitHub issue 24): Continue can hang without them.
        self.missing_movies = missing_intro_movies(info.get("game", ""))
        self.idle_status = tr("Reinstall needed") if self.needs_rebuild or self.exe_mismatch else tr("Ready to play")
        self.status = tk.StringVar(value=self.idle_status)

        self._build_header()
        self._build_footer()
        if self.needs_rebuild:
            self._banner(tr("Your game was built with {built}; this launcher is {version}. Reinstall to rebuild "
                            "the game with this version's changes.", built=built_version(info), version=VERSION))
        if self.exe_mismatch:
            found, expected = self.exe_mismatch
            self._banner(tr("tbc.exe isn't the game this install built: it's {found}, the install is {expected}. "
                            "It may have been copied from another install. Reinstall to rebuild it.",
                            found=found or tr("an older build"), expected=expected))
        if self.missing_movies:
            self._banner(tr("The intro videos {names} are missing from the game files. Without them the game can "
                            "get stuck on the loading screen when you continue a save. Copy them back from your "
                            "disc (BourneGame\\Movies), or reinstall from a disc image.",
                            names=", ".join(self.missing_movies)), button=False)
        self._build_aside()
        for name in NAV:
            self.columns[name] = ui.Column(self)
        self._build_settings()
        for name in ("Saves", "Achievements"):
            self.pages[name] = Page(name, self.columns[name])
            self.pages[name].frame.grid(row=0, column=0, sticky="ew")
        self.achievements_note, self.achievement_images = "", []
        self._build_credits()

        self.check_updates(manual=False)
        self.check_achievements()
        self.refresh_last_save()
        # Again when the launcher comes back to the front, e.g. after a play session with it left open.
        top_level = self.winfo_toplevel()
        top_level.bind("<FocusIn>", lambda e: self._back_in_front() if e.widget is top_level else None, add="+")
        # A launcher setting clicked is written at the next Play, even if set back to the same value (TOUCHED). Added
        # after the window is built, so only the player's own changes (and what they cause) count. Every change is
        # saved half a second later (no Save settings button).
        self._save_pending = None
        for key, var in self.vars.items():
            if key in LAUNCHER_CVARS:
                var.trace_add("write", lambda *_, k=key: self._touched(k))
            if key != "launcher_language":  # saved on its own (_launcher_language)
                var.trace_add("write", lambda *_: (self._autosave(), self.lay_out_soon()))
        self._override_pending = False
        self.refresh_overrides()
        self.saved = saved if saved is not None else self._snapshot()
        opening = self.s.pop("open_page", None)  # a redraw in another language comes back to the page it was on
        tab = self.s.get("tab")
        self.tab = tab if tab in SETTINGS_TABS else "Display"
        self._ready = True
        self.show_page(opening if opening in NAV else "Settings")

    # the window -----------------------------------------------------------
    def _build_header(self):
        nav = tk.Frame(self.header, bg=ui.BG)
        nav.pack(side="left", padx=ui.px((34, 0)))
        # Longer names (Russian, Spanish) in a smaller size, so they stay on one line.
        size = next((n for n in (23, 21, 19) if sum(ui.Font(self, font=ui.condensed(n)).measure(tr(x)) + 38
                                                    for x in NAV) <= 700), 17)
        self.nav = {}
        for name in NAV:
            self.nav[name] = ui.NavButton(nav, tr(name), lambda n=name: self.show_page(n), size)
            self.nav[name].pack(side="left", padx=ui.px((0, 4)))
        self.search = tk.StringVar()
        find = ui.Field(self.tabs, self.search, tr("Find a setting"), width=230, height=44, icon=True, face=ui.PANEL)
        find.pack(side="right")
        find.entry.bind("<Escape>", lambda _e: self.search.set(""))
        self.only_changed = False
        self.search.trace_add("write", lambda *_: self._searched())
        tabs = tk.Frame(self.tabs, bg=ui.BG)
        tabs.pack(side="left", fill="y")
        size, gap = next(((n, g) for n, g in ((15, 24), (15, 16), (14, 13), (13, 10))
                          if sum(ui.Font(self, font=ui.text(n, True)).measure(tr(x)) + 4 + g
                                 for x in SETTINGS_TABS) <= 900), (12, 8))
        self.tab_buttons = {}
        for name in SETTINGS_TABS:
            self.tab_buttons[name] = ui.TabButton(tabs, tr(name), lambda n=name: self.show_tab(n), size)
            self.tab_buttons[name].pack(side="left", padx=ui.px((0, gap)))

    def _build_footer(self):
        """The version (it checks for updates), the status with the picture and the last save under it, and Play."""
        foot = self.footer
        ui.Button(foot, tr("Play"), self.play, style="accent", font=ui.condensed(26), height=56, padx=34,
                  play=True).pack(side="right", pady=ui.px(13))
        self.version_box = ui.VersionBox(foot, f"v{VERSION}", tr("Check for updates"), self._version_pressed)
        self.version_box.pack(side="left")
        middle = tk.Frame(foot, bg=ui.BG)
        middle.pack(side="left", fill="both", expand=True, padx=ui.px((22, 16)))
        inner = tk.Frame(middle, bg=ui.BG)
        inner.place(relx=0, rely=0.5, anchor="w", relwidth=1)
        line = tk.Frame(inner, bg=ui.BG)
        line.pack(fill="x")
        self.status_dot = tk.Canvas(line, width=ui.px(10), height=ui.px(10), bg=ui.BG, highlightthickness=0)
        self.status_dot.pack(side="left", padx=ui.px((0, 9)))
        self.status_label = tk.Label(line, textvariable=self.status, font=ui.text(15, True), fg=ui.FG, bg=ui.BG,
                                     anchor="w", justify="left")
        self.status_label.pack(side="left")
        if self.needs_rebuild or self.exe_mismatch:
            ui.link(line, tr("Reinstall now"), self.on_reinstall, font=ui.text(14)).pack(side="left",
                                                                                      padx=ui.px((14, 0)))
        self.summary = tk.Label(inner, font=ui.text(13), fg=ui.DIM, bg=ui.BG, anchor="w")
        self.summary.pack(fill="x", pady=ui.px((1, 0)))
        self.foot_middle, self.last_save_text = middle, ""
        self.status.trace_add("write", lambda *_: self.show_status())

    def show_status(self):
        try:
            words = self.status.get()
            self.status_dot.delete("all")
            self.status_dot.create_oval(0, 0, ui.px(9), ui.px(9), width=0,
                                        fill=ui.WARN if words == tr("Reinstall needed") else
                                        ui.GREEN if words == self.idle_status else ui.ACCENT)
            room = max(ui.px(260), self.foot_middle.winfo_width() - ui.px(24))
            resting = words == self.idle_status
            # A long message wraps, in place of the line under it.
            long = not resting and tkfont.Font(self, font=ui.text(15, True)).measure(words) > room
            self.status_label.configure(font=ui.text(13 if long else 15, True), wraplength=room if long else 0)
            if long:
                self.summary.pack_forget()
            else:
                self.summary.pack(fill="x", pady=ui.px((1, 0)))
                font = tkfont.Font(self, font=ui.text(13))
                self.summary.configure(text=ui.shorten(" ".join(x for x in (self._sizes(), self.last_save_text) if x),
                                                       font, room))
        except tk.TclError:
            pass

    def _picture(self):
        """(the render resolution, the output resolution, whether they're the same size) as the Display tab names
        them: by height at 16:9, by their sizes at another ratio."""
        resolution = self.vars["resolution"].get()
        scale = self.vars["render_scale"].get()
        height = RES_SIZE.get(resolution, (1280, 720))[1]
        same = abs(scale_factor(scale) * 720 - height) < 1
        if is_ultrawide(resolution):
            return scale.split()[0], "{}×{}".format(*RES_SIZE[resolution]), same
        return render_label(scale), resolution_label(resolution), same

    def _sizes(self):
        render, output, same = self._picture()
        fps = self.vars["fps"].get().split()[0]
        fps = tr("Unlimited") if fps == "Unlimited" else fps
        return tr("{output}, {fps} FPS.", output=output, fps=fps) if same else \
            tr("{render} to {output}, {fps} FPS.", render=render, output=output, fps=fps)

    def _banner(self, words, button=True):
        """An amber box over the page for something the player should fix (rebuild, files missing)."""
        box = tk.Frame(self.banners, bg=ui.ACCENT)
        box.pack(fill="x", pady=ui.px((14, 0)))
        if button:
            ui.Button(box, tr("Reinstall now"), self.on_reinstall, bg=ui.ACCENT).pack(side="right", padx=ui.px(10),
                                                                                     pady=ui.px(8))
        ui.wrapped(box, words, ui.text(13, True), ui.ON_ACCENT, ui.ACCENT, ui.px(960 if button else 1100)).pack(
            side="left", padx=ui.px(16), pady=ui.px(8))

    def _build_aside(self):
        """The cards beside the rows: an update, this PC, the last save, what the pointed row is about; under them
        Show changed and Reset."""
        self.update_card = ui.Card(self.aside, edge=ui.ACCENT)
        self.pc_card = ui.Card(self.aside, tr("This PC"))
        self.save_card = ui.Card(self.aside, tr("Last save"))
        self.tip_card = ui.Card(self.aside)
        self.tip_text = self.tip_card.paragraph("")
        self.tools = tk.Frame(self.aside, bg=ui.BG)
        self.changed_button = ui.Button(self.tools, "", self._flip_changed, style="card", font=ui.text(14, True))
        self.changed_button.pack(side="left")
        self.reset_button = ui.Button(self.tools, "", self.reset_tab, style="bare", font=ui.text(14, True), padx=12)
        self.reset_button.pack(side="left", padx=ui.px((6, 0)))
        self.saved_note = ui.wrapped(self.aside, tr("Saved as you change them. Used the next time the game starts."),
                                     ui.text(13), ui.DIM, ui.BG, ui.px(ui.ASIDE_WIDTH))
        self._tip_heights = {}

    def _pc_lines(self):
        found = game_gpu(self.vars["gpu"].get() if "gpu" in self.vars else self.s.get("gpu", "Auto"))
        card = re.sub(r"^(NVIDIA GeForce|NVIDIA|AMD Radeon(?=\(TM\))|AMD) ", "", found[0]) if found else \
            tr("No Vulkan graphics card found")
        if found and found[1]:
            card += f" · {found[1] / 2 ** 30:.0f} GB"
        build = tr("Reinstall needed") if self.needs_rebuild or self.exe_mismatch else built_version(self.info)
        self.pc_card.lines((
            (tr("Graphics card"), card),
            (tr("Display", "monitor"), "{} × {}".format(*screen_size(self))),
            (tr("Game build"), f"{build}, {tr(game_language(self.s, self.info))}")))

    def _tip_height(self, name):
        """The tallest the page's explanation gets, so the card keeps one height while the mouse moves over rows."""
        if name not in self._tip_heights:
            page = self.pages.get(name)
            probe = ui.wrapped(self, "", ui.text(13), ui.DIM, ui.BG, self.tip_card.inside)
            tallest = 0
            texts = [self._about(name)[1]] + ([i.more for i, _ in page.walk() if getattr(i, "more", "")] if page else [])
            for words in texts:
                probe.configure(text=words)
                tallest = max(tallest, probe.winfo_reqheight())
            probe.destroy()
            self._tip_heights[name] = max(ui.px(116), tallest + ui.px(62))
        return self._tip_heights[name]

    def _about(self, name):
        if name == "Display":
            render, output, same = self._picture()
            scaling = tr_label(CHOICE_LABELS["upscale"].get(self.vars["upscale"].get(), "Bilinear")) \
                if "upscale" in self.vars else tr("Bilinear")
            return tr("Playing at {render}", render=render), \
                tr("The game draws at {render} and the picture is shown at {output}, one to one.", render=render,
                   output=output) if same else \
                tr("The game draws at {render} and the picture is shown at {output}, scaled with {scaling}.",
                   render=render, output=output, scaling=scaling)
        title, words = ABOUT[name]
        return tr(title), tr(words)

    def show_aside(self):
        if not self.aside.winfo_exists():  # the mouse was on a row while the launcher was drawn again
            return
        settings = self.page_name == "Settings"
        name = self.tab if settings else self.page_name
        tip = self.tip if self.tip is not None and self.tip.on and self.tip.more else None
        title, words = (tip.title, tip.more) if tip else self._about(name)
        self.tip_card.title.configure(text=title)
        self.tip_text.configure(text=words)
        self.tip_card.at_least = self._tip_height(tip.page.name if tip else name)
        self.tip_card.fit()
        # In this order, as many as the window has the height for: the update and the explanation always, This PC
        # next, then the last save.
        self.update_idletasks()
        room = self.aside.winfo_height() - int(self.tip_card["height"])
        room -= ui.px(100 if settings and self.tab != "Key binds" else 0)
        cards = []
        if self.update:
            cards.append(self.update_card)
            room -= self.update_card.needed() + ui.px(12)
        for card, wanted in ((self.pc_card, settings and self.tab in ("Game setup", "Display", "Graphics")),
                             (self.save_card, bool(self.saves) and name in ("Saves", "Game setup"))):
            if wanted:
                room -= card.needed() + ui.px(12)
                if room >= 0:
                    cards.append(card)
        wanted = cards + [self.tip_card] + ([self.tools] if settings else []) + \
            ([self.saved_note] if settings and self.tab != "Key binds" else [])
        if wanted != getattr(self, "_aside_now", None):
            for child in self.aside.winfo_children():
                child.pack_forget()
            for child in wanted:
                child.pack(anchor="w", pady=ui.px((0, 12)))
            self._aside_now = wanted

    def sized(self):
        """The window changed size: every row wraps in its new room."""
        for page in self.pages.values():
            for item, _ in page.walk():
                if item.row:
                    item.row.fit(self.list_width)
                elif item.remark:
                    item.frame.configure(wraplength=self.list_width)
        for label in getattr(self, "bind_actions", ()):
            label.configure(wraplength=max(ui.px(160), self.list_width * 5 // 12 - ui.px(12)))
        self.show_status()
        self.show_aside()

    # pages ----------------------------------------------------------------
    def show_page(self, name):
        """Opens a page of the header."""
        self.page_name = name
        for n, button in self.nav.items():
            button.set(on=n == name)
        if name == "Settings":
            self.tabs.master.pack(side="top", fill="x", after=self.header.master)
        else:
            self.tabs.master.pack_forget()
        if name == "Saves":
            self.refresh_saves()
        elif name == "Achievements":
            self.refresh_achievements()
        self.tip = None
        self.show_column(self.columns[name])
        self.lay_out()

    def show_tab(self, name):
        self.tab = self.s["tab"] = name
        self.only_changed = False
        self.tip = None
        if self.search.get():
            self.search.set("")
        self.columns["Settings"].top()
        if self.page_name != "Settings":
            self.show_page("Settings")
        else:
            self.lay_out()

    def _searched(self):
        self.only_changed = False
        self.columns["Settings"].top()
        if self._ready and self.page_name != "Settings":
            self.show_page("Settings")
        self.lay_out()

    def _flip_changed(self):
        on = not self.only_changed
        if self.search.get():
            self.search.set("")
        self.only_changed = on
        self.columns["Settings"].top()
        self.lay_out()

    def lay_out_soon(self):
        """After a setting changed: once, however many changed together."""
        if not self._layout_pending:
            self._layout_pending = True
            self.after_idle(self.lay_out)

    def _is_changed(self, key):
        if key not in self.vars or key not in DEFAULTS or key in ("language", "launcher_language"):
            return False
        try:
            return self.vars[key].get() != DEFAULTS[key]
        except (tk.TclError, ValueError):
            return False

    def lay_out(self):
        """Which rows show: the open tab's, or on a search (or Show changed) every tab's that match; each tab's name
        goes before its headings then. Also the title, the dots, the counts and the cards."""
        self._layout_pending = False
        if not self._ready or not self.winfo_exists():
            return
        words = self.search.get().lower().split()
        finding = bool(words) or self.only_changed
        found = changed_count = 0
        for name, page in self.pages.items():
            tab = name in SETTINGS_TABS
            filtered = tab and finding
            sections = {}
            for item, shown in page.walk():
                if item.row:
                    changed = item.key is not None and self._is_changed(item.key)
                    item.row.set_changed(changed)
                    if tab and shown and changed:
                        changed_count += 1
                    item.on = shown and (not filtered or (changed if self.only_changed else
                                                          all(w in item.text for w in words)))
                    if item.on:
                        found += filtered
                        sections[id(item.section)] = True
                elif item.remark or item.other:
                    item.on = shown and not filtered
            for item, shown in page.walk():
                if item.heading:
                    item.on = shown and (id(item) in sections or (item.other_after and not filtered))
                    item.frame.configure(text=f"{tr(name)} · {item.title}" if filtered else item.title)
            on = page.lay_out()
            if tab:
                show(page, on and (finding or name == self.tab))
        for name, button in self.tab_buttons.items():
            button.set(on=name == self.tab and not finding)
        show(self.nothing, finding and not found)
        self.note.configure(text="")
        if self.page_name != "Settings":
            title = tr(self.page_name)
            if self.page_name == "Achievements":
                self.note.configure(text=self.achievements_note)
        elif words:
            title = tr("Results for “{query}”", query=self.search.get().strip())
        elif self.only_changed:
            title = tr("Changed settings")
        elif self.tab == "Display":
            render, output, same = self._picture()
            title = tr("{render} picture, shown at full size", render=render) if same else \
                tr("{render} picture, scaled to {output}", render=render, output=output)
        else:
            title = tr(self.tab)
        self.title.configure(text=title)
        self.changed_button.on = self.only_changed
        self.changed_button.set_text(tr("Show all") if self.only_changed else
                                     tr("Show changed ({n})", n=changed_count))
        self.reset_button.set_text(tr("Reset {tab}", tab=tr(self.tab)))
        if self.changed_button.w + 6 + self.reset_button.w > ui.ASIDE_WIDTH:  # longer in some languages
            self.reset_button.set_text(tr("Reset tab"))
        if self.tab == "Key binds" or finding:
            self.reset_button.pack_forget()
        else:
            self.reset_button.pack(side="left", padx=ui.px((6, 0)))
        self.show_status()
        self.show_aside()

    def point(self, item):
        """The mouse or the keyboard on a row: the card at the right explains it."""
        if item is not self.tip:
            self.tip = item
            self.show_aside()

    # rows -----------------------------------------------------------------
    def _item(self, group, frame, **kw):
        item = types.SimpleNamespace(frame=frame, row=None, key=None, title="", more="", text="", on=True, gridded=True,
                                     heading=False, remark=False, other=False, other_after=False,
                                     section=group.page.section, page=group.page)
        item.__dict__.update(kw)
        group.items.append(item)
        return item

    def _group(self, parent):
        return Group(parent, parent.page)

    def _group_when(self, parent, key, test):
        """A block of rows shown only while a setting (one that has its row already) passes the test."""
        group = self._group(parent)

        def check(*_):
            group.shown = bool(test(self.vars[key].get()))
        self.vars[key].trace_add("write", check)
        check()
        return group

    def _section(self, group, words):
        label = ui.heading(group.frame, tr(words))
        group.place(label, pady=ui.px((4 if group.next == 0 and group is group.page else 14, 2)))
        item = self._item(group, label, heading=True, title=tr(words), text=f"{tr(words)} {words}".lower())
        group.page.section = item
        return item

    def _remark(self, group, words):
        label = ui.wrapped(group.frame, tr(words), ui.text(13), ui.DIM, ui.BG, self.list_width)
        group.place(label, pady=ui.px((10, 4)))
        self._item(group, label, remark=True)

    def _row(self, group, name, hint=None, more=None, key=None, height=ui.ROW_HEIGHT, context=None):
        """A setting's row: its name, a short line under it, its control at the right (row.ctl). more: what the card
        at the right says while the row is pointed at."""
        title = unit_less(tr(name, context))
        row = ui.Row(group.frame, title, tr(hint) if hint else "", height)
        group.place(row.frame)
        words = [name, title, hint, tr(hint) if hint else "", more, tr(more) if more else ""]
        if group.page.section is not None:  # "controller vibration" finds Vibration under Controller
            words.append(group.page.section.text)
        item = self._item(group, row.frame, row=row, key=key, title=title, more=tr(more) if more else "",
                          text=" ".join(str(w) for w in words if w).lower())
        row.item = item
        row.frame.bind("<Enter>", lambda _e: self.point(item))
        if key:
            self.rows[key] = row
            group.page.keys.append(key)
        return row

    def _choice(self, group, key, name, values, hint=None, more=None, texts=None, context=None):
        """A row choosing one of a few values. The choices show texts(value) (default: CHOICE_LABELS, else the
        value), translated; the variable holds the value itself, so the settings file doesn't change. The values can
        change later (_set_combo_values)."""
        values = list(values)
        fresh = key not in self.vars
        if fresh:
            self.vars[key] = tk.StringVar(value=self.s[key] if self.s[key] in values else DEFAULTS[key])
            self.combo_values[key] = values
            short = CHOICE_LABELS.get(key, {})
            self.combo_texts[key] = texts or (lambda value: short.get(value, value))
            self.controls[key] = []
        v = self.vars[key]
        row = self._row(group, name, hint, more, key if fresh else None, context=context)
        control = ui.Selector(row.ctl, self._choice_labels(key),
                              lambda: self.combo_values[key].index(v.get()) if v.get() in self.combo_values[key] else 0,
                              lambda i: v.set(self.combo_values[key][i]), v)
        self.controls[key].append(control)
        self._put(row, control)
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

    def _toggle(self, group, key, name, hint=None, more=None):
        """On or off, as a choice of the two (the 007 launcher's, 24 Dec)."""
        v = self.vars[key] = tk.BooleanVar(value=bool(self.s[key]))
        row = self._row(group, name, hint, more, key)
        self._put(row, ui.Selector(row.ctl, [tr("Off"), tr("On")], lambda: int(bool(v.get())),
                                   lambda i: v.set(bool(i)), v))
        return row

    def _slider(self, group, key, name, lo, hi, step, unit="%", hint=None, more=None):
        v = self.vars[key] = tk.IntVar(value=int(self.s[key]))
        row = self._row(group, name, hint, more, key)
        self._put(row, ui.Slider(row.ctl, v, lo, hi, step, unit))
        return row

    def _put(self, row, control):
        control.pack()
        for widget in (control, *control.winfo_children()):
            widget.bind("<FocusIn>", lambda _e: self.point(row.item), add="+")

    # settings -------------------------------------------------------------
    def _settings_page(self, name):
        page = self.pages[name] = Page(name, self.columns["Settings"])
        page.frame.grid(row=len(self.pages), column=0, sticky="ew")
        return page

    def _build_settings(self):
        info = self.info
        nothing = ui.wrapped(self.columns["Settings"].inner, tr("Nothing found. Try another word."), ui.text(15),
                             ui.DIM, ui.BG, ui.px(700))
        nothing.grid(row=0, column=0, sticky="ew", pady=ui.px(16))
        self.nothing = types.SimpleNamespace(frame=nothing, gridded=True)

        # Game setup ----------------------------------------------------------
        page = self._settings_page("Game setup")
        self._section(page, "Installation")
        row = self._row(page, "Install location",
                        more="Install again builds the game again from your disc image: after a problem, or from "
                             "another language's disc. Locate install uses a game already installed somewhere else, "
                             "such as after moving it. Your saves and settings stay either way.")
        row.buttons((tr("Install again"), self.on_reinstall), (tr("Locate install"), self.on_locate))
        row.set_hint(str(info["game"]), ui.DIM)
        row.hint.configure(cursor="hand2")
        row.hint.bind("<Button-1>", lambda _e: self._open_folder(Path(self.info["game"])))
        self._section(page, "Game")
        self._toggle(page, "achievement_popups", "Achievement pop-ups", "Shown when you unlock one.")
        self._choice(self._group_when(page, "achievement_popups", bool), "popup_position", "Pop-up position",
                     POPUP_POSITIONS, hint="Where on the screen it shows.",
                     more="At the bottom it can cover subtitles for a moment.")
        self._toggle(page, "discord_presence", "Discord activity", "Your profile shows what you're playing.",
                     "While Discord is running, your profile shows the mission you're playing and its difficulty.")
        row = self._row(page, "Shader cache", "Clear it if the picture glitches after an update.",
                        "The renderer keeps the shaders it builds, so they aren't built again. If the picture shows "
                        "glitches after an update, clearing makes the game build them again as it meets them (some "
                        "stutter at first).")
        row.buttons((tr("Clear shader cache"), self.clear_shader_cache))
        row = self._row(page, "Game settings file (tbc.toml)", "Settings changed in the game are kept.",
                        "A setting changed in tbc.toml or in the game's debug menu is kept until you change it here; "
                        "the setting shows a note while it is. This puts all of the launcher's settings back into it "
                        "at the next Play.")
        row.buttons((tr("Use the launcher's settings"), self.use_launcher_settings))
        self._section(page, "Launcher")
        self._toggle(page, "close_on_play", "Close launcher when the game starts")
        # The launcher's language: the game's language decides it; when that isn't English, English is offered as a
        # backup for the launcher's text only (never the game's). A game in English shows no choice. The Russian
        # disc's by their own names: Русский | English (user, 5 Dec); others by code.
        choices = self.choices
        if len(choices) > 1:
            full = len(disc_languages(info)) == 1
            names = [launcher_text.NATIVE_NAMES.get(c, c.upper()) if full else c.upper() for c in choices]
            row = self._row(page, "Launcher language")
            v = self.vars["launcher_language"]
            self._put(row, ui.Selector(row.ctl, names, lambda: choices.index(v.get()) if v.get() in choices else 0,
                                       lambda i: self._launcher_language(choices[i]), v))
        if launcher_text.language() != "en":
            self._remark(page, "Translated by AI, not yet checked by native speakers.")
        self._section(page, "Help")
        row = self._row(page, "Logs", "What happened, if the game misbehaves.")
        row.buttons((tr("Open logs"), self.open_logs))
        # Copy report (from the 007 launcher's 0.5.0, 24 Dec): the report as text, for a GitHub issue or a message.
        row = self._row(page, "Report a problem", "Copy the report into your message, or attach the crash report.",
                        "Copy report has your version, PC, changed settings and the end of the last log. Folders, "
                        "names and network addresses are taken out. Save crash report puts the full logs and any crash "
                        "dump in one file on your desktop; that one isn't cleaned.")
        row.buttons((tr("Copy report"), self.copy_report), (tr("Save crash report"), self.crash_report))
        self._toggle(page, "detailed_logs", "Detailed logs", "Only when a developer asks for them.",
                     "The renderer's status lines every 10 seconds instead of every minute. Turn on when a developer "
                     "asks for logs. Each start begins a new log; the one before is kept as game.previous.log.")
        self._toggle(page, "crash_checks", "Graphics crash checks", "For a crash with a graphics driver reset.",
                     "If the game closes with a graphics driver reset, turn this on and play to that spot again: the "
                     "crash report then shows what the graphics card was drawing when it stopped (NVIDIA cards). The "
                     "game runs a little slower while it's on.")

        # Display -------------------------------------------------------------
        page = self._settings_page("Display")
        self._section(page, "Window")
        self._choice(page, "display_mode", "Display mode", DISPLAY_MODES, hint="Borderless is quick to Alt+Tab out of.",
                     more="Fullscreen switches your screen to the output resolution: the screen may go black for a "
                          "moment at the start and on Alt+Tab. Borderless covers the screen and keeps your desktop's "
                          "resolution: quick to Alt+Tab out of. Windowed plays in a window the size of the output "
                          "resolution.")
        # The screen the game opens on (user, 12 Dec, as the Wanted launcher; the SDK's monitor): shown with two or
        # more screens, or a screen picked before.
        screens = monitor_count()
        saved_screen = int(self.s.get("monitor", "0"))
        if screens > 1 or saved_screen > 1:
            values = ["0"] + [str(n) for n in range(2, max(screens, saved_screen) + 1)]
            self._choice(page, "monitor", "Screen", values,
                         texts=lambda v: "Main" if v == "0" else tr("Screen {n}", n=v),
                         hint="The screen the game opens on.",
                         more="The screen the game opens on, in Windows' order (Settings > System > Display numbers "
                              "them).")
        else:
            self.vars["monitor"] = tk.StringVar(value=self.s.get("monitor", "0"))
        self._choice(page, "screen_ratio", "Screen ratio", RATIOS,
                     hint="Your screen's shape. 16:10 and 21:9 (ultrawide) are experimental.")
        self._choice(page, "resolution", "Output resolution", self._resolutions(), texts=resolution_label,
                     hint="The size of the picture on your screen.")
        self._toggle(page, "vsync", "VSync", "Off may tear, but can be faster.")
        self._section(page, "Picture")
        self._choice(page, "render_scale", "Render resolution (sharper, slower)", render_scales(self.s["resolution"]),
                     texts=render_label, hint="What the renderer draws the game at.",
                     more="The game draws at 720p; this is the resolution the renderer draws it at. Higher is sharper "
                          "and slower.")
        if IS_WINDOWS:  # Linux: no FidelityFX filters to choose from
            self._choice(page, "upscale", "Upscaling filter", UPSCALE,
                         hint="How the picture is scaled to your screen.",
                         more="How the picture is scaled to your screen. FSR gives sharper 3D but softer text; CAS "
                              "only sharpens.")
        else:
            self.vars["upscale"] = tk.StringVar(value=UPSCALE[0])
        self._choice(page, "aa", "Anti-aliasing", AA, hint="Smooths jagged edges.",
                     more="Smooths jagged edges. SMAA keeps textures and text sharper and handles thin lines better; "
                          "FXAA is softer. Matters most at 720p and 1080p render resolution.")
        self.vars["resolution"].trace_add("write", lambda *_: self._display_changed())
        self.vars["screen_ratio"].trace_add("write", lambda *_: self._display_changed())
        self._section(page, "Frame rate")
        # Above 30, scripted scenes can stall now and then (README, Known issues), rarely at 60. The driver's frame
        # generation on top of 60 is the smooth option.
        self._choice(page, "fps", "Frame rate", FPS, hint="30 is the original.",
                     more="30 is the original. Above 30, a scripted scene can now and then stall, rarely at 60. Above "
                          "60 is experimental: a fight may also misbehave. If something goes wrong, play that part "
                          "at 30. For smoother motion, keep 60 and turn on your graphics driver's frame "
                          "generation (NVIDIA Smooth Motion, AMD Fluid Motion Frames).")
        self._section(page, "Overlays")
        self._choice(page, "fps_counter", "FPS counter", FPS_COUNTER, hint="Shown in the top left corner.",
                     more="Detailed adds frame times, GPU, CPU, memory, resolutions and scaling in a box.")
        self._slider(self._group_when(page, "fps_counter", lambda shown: shown == FPS_COUNTER[2]), "overlay_opacity",
                     "Box opacity", 50, 100, 5, "%", "How solid the box behind the numbers is.")
        self._toggle(page, "cutscene_letterbox", "Black bars in in-game cutscenes", "Off: they stay full screen.",
                     "Off: in-game cutscenes stay full screen. Video cutscenes keep their own bars.")
        self._display_changed()

        # Graphics ------------------------------------------------------------
        page = self._settings_page("Graphics")
        self._section(page, "Effects")
        for key, words in (("motion_blur", "Motion blur"), ("depth_of_field", "Depth of field / Bloom"),
                           ("lens_flares", "Lens flares"), ("distortion", "Heat haze / distortion")):
            self._toggle(page, key, words)
        self._section(page, "Picture")
        self._slider(page, "brightness", "Brightness (%)", 50, 200, 5, "%", "Black and white stay as they are.")
        self._choice(page, "texture_filtering", "Texture filtering", TEXTURE_FILTERING,
                     hint="Sharper floors and walls at an angle.",
                     more="Keeps floors, roads and walls sharp at an angle. The HUD and text keep the game's own "
                          "filtering.")
        self._choice(page, "shadow_resolution", "Shadow resolution", SHADOW_RESOLUTION,
                     hint="Sharper shadows, near and far.",
                     more="Sharper shadows of characters and objects, near and far. Costs some frame rate; 4x the "
                          "most.")
        self._section(page, "Performance")
        self._choice(page, "render_threads", "Render threads", RENDER_THREADS, hint="Auto picks for your PC.",
                     more=tr("2 records the drawing on a second thread: faster in busy scenes. 3 also copies textures "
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
            self._choice(page, "gpu", "Graphics card", values, hint="The one the game runs on.",
                         more="Auto uses a dedicated graphics card before a built-in one. Pick one if the game starts "
                              "on the wrong card (laptops with two).")
            self.vars["gpu"].trace_add("write", lambda *_: self._pc_lines())
        else:
            self.vars["gpu"] = tk.StringVar(value="Auto")
        self._pc_lines()

        # Audio ---------------------------------------------------------------
        page = self._settings_page("Audio")
        # The game's language is chosen when installing (user, 6 Dec); a disc with one (the Russian disc) is always in
        # it. Kept as a variable for the settings and Play.
        self.vars["language"] = tk.StringVar(value=self.s["language"])
        self._section(page, "Sound")
        self._choice(page, "speakers", "Speaker setup", SPEAKERS, hint="Auto follows Windows.",
                     more="Auto follows Windows: 5.1 when your sound device is set up for surround, otherwise stereo. "
                          "Stereo always mixes down to two speakers. Headphones does the same with the sounds from "
                          "behind you quieter.")
        self._choice(page, "audio_buffer", "Audio buffer", AUDIO_BUFFER, hint="Raise if the sound crackles.",
                     more="Raise if the sound crackles or cuts out: the game gets more time to prepare its sound. Each "
                          "step adds a little delay (Normal about 40 ms, Large 85 ms, Largest 170 ms).")
        self._section(page, "Mix")
        self._toggle(page, "dialogue_boost", "Dialogue boost", "Speech clearer over gunfire and music.",
                     "Speech clearer over gunfire and music: voices stay as loud, everything else goes a little "
                     "quieter.")
        self._toggle(page, "background_mute", "Mute in the background", "No sound while you're in another window.",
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
        self._slider(self._group_when(page, "custom_reticle", bool), "reticle_size", "Aiming reticle size (%)", 50,
                     250, 10)

        # Controls ------------------------------------------------------------
        page = self._settings_page("Controls")
        # One choice of input device: only its settings are shown. KBM switches the controllers off (input_backend
        # none, and a config made for the mouse); Auto takes both, with the controller's config, and shows both groups.
        self._section(page, "Input")
        self._choice(page, "input_device", "Input device", INPUT_DEVICES, hint="The buttons on screen follow it.",
                     more="Auto takes a controller and the keyboard and mouse together, the prompts following the one "
                          "you used last. Xbox and PS show that controller's buttons. KBM (keyboard and mouse) turns "
                          "controllers off.")
        pad = self._group_when(page, "input_device", lambda device: device != KBM_DEVICE)
        self._section(pad, "Controller")
        self._slider(pad, "deadzone", "Stick dead zone (%)", 5, 40, 1)
        self._slider(pad, "turn_speed", "Stick turn speed (%)", 50, 300, 10,
                     hint="Also raises the camera's top turn rate (full stick).")
        self._slider(pad, "stick_smoothing", "Stick camera smoothing (%)", 0, 100, 5,
                     hint="How much of the game's camera easing stays: lower is more responsive.")
        self._section(pad, "Vibration")
        self._slider(pad, "vibration_strength", "Controller vibration (%, 0 = off)", 0, 100, 5)
        self._section(pad, "Fighting")
        self._toggle(pad, "trigger_attacks", "Fight attacks on the triggers",
                     more="RT light, LT heavy, instead of X and Y; the prompts follow. With Auto, only the "
                          "controller's: the mouse buttons attack either way.")
        self.rows["trigger_attacks"].set_hint(tr("RT light, LT heavy, instead of X and Y; the prompts follow."))
        kbm = self._group_when(page, "input_device", lambda device: device in (AUTO_DEVICE, KBM_DEVICE))
        self._section(kbm, "Keyboard and mouse")
        row = self._row(kbm, "Keyboard and mouse map",
                        "The layout is fixed: the prompts and the key images in the game are drawn for it.")
        row.buttons((tr("Key binds"), lambda: self.show_tab("Key binds")))
        # Keyboard and mouse alone's config: mouse look and its aim assist. Auto's mouse look is always on and direct
        # (its config keeps the game's camera rates), and its aim assist is the game's: those rows are hidden.
        alone = self._group_when(kbm, "input_device", lambda device: device == KBM_DEVICE)
        self._toggle(alone, "mouse_look", "Mouse turns the camera directly (mouse look)")
        self._toggle(self._group_when(alone, "mouse_look", bool), "mouse_look_direct", "Direct (1:1)",
                     more="The mouse's movement goes straight into the camera's angles. Disabled: it's turned into a "
                          "right-stick push.")
        self._toggle(alone, "kbm_aim_assist", "Aim assist",
                     more="The game's sticky aim, made for a controller: the reticle sticking to a target while you "
                          "strafe. Off by default with keyboard and mouse.")
        self._section(kbm, "Sensitivity")
        self._slider(kbm, "mouse_sensitivity", "Mouse sensitivity (%)", 10, 400, 5)
        self._slider(kbm, "aim_sensitivity", "Aiming sensitivity (% of mouse)", 20, 200, 5,
                     hint="Over the shoulder and when shooting from cover.")
        self._slider(kbm, "mouse_smoothing", "Mouse camera smoothing (%)", 0, 100, 5,
                     hint="How much of the game's camera easing stays with mouse look: lower is more responsive.")
        self._toggle(kbm, "mouse_invert", "Invert mouse up/down")
        self.vars["input_device"].trace_add("write", lambda *_: self._input_device_picked())
        self._build_key_binds()

        # Cheats (user, 24 Dec, as the 007 port's; src/cheats.cpp).
        page = self._settings_page("Cheats")
        self._section(page, "Cheats")
        self._toggle(page, "cheat_infinite_health", "Infinite health", "Hits still land, but Bourne's health never "
                     "goes down.", "God mode, and Bourne's health held at its highest. Scripted deaths (a fall, a "
                     "failed chase) still happen.")
        self._toggle(page, "cheat_infinite_ammo", "Infinite ammo", "Your weapon's ammo never goes down.",
                     "The clip and the spare ammo of the weapon in your hands stay as full as they've been.")
        self._toggle(self._group_when(page, "cheat_infinite_ammo", lambda on: not on), "cheat_bottomless_clips",
                     "Bottomless clips", "No reloads; your spare ammo still goes down.")
        self._toggle(page, "cheat_one_hit_kills", "One-hit kills", "Any hit takes an enemy down.",
                     "Enemies are left with the least health, so one bullet or one blow finishes them. Some scripted "
                     "fights may end sooner than they should.")
        self._toggle(page, "cheat_infinite_adrenaline", "Infinite adrenaline", "The takedown meter stays full.")
        self._toggle(page, "cheat_infinite_instinct", "Unlimited Bourne Instinct", "Instinct whenever you want it.")
        self._toggle(page, "cheat_auto_qte", "Auto-complete QTEs", "The button a prompt asks for is pressed for you.",
                     "Quick-time events and takedown prompts answer themselves a moment after they appear. The "
                     "prompts in shooting takedowns aren't covered yet.")
        self._remark(page, "While any cheat is on, achievements can't be earned. The ones you have stay.")

    def _build_key_binds(self):
        """The Key binds tab: KEY_BIND_ROWS as tables, Action | Xbox | PlayStation | Keyboard and mouse (display only:
        the layout is fixed). The fight attacks follow Fight attacks on the triggers, and the columns of the devices
        the chosen input device uses are bright, the others dim."""
        page = self._settings_page("Key binds")
        self.bind_cells, self.bind_heads, self.bind_actions = [], [], []
        heads = ("Action", "Xbox", "PlayStation", "Keyboard and mouse")
        for section, rows in KEY_BIND_ROWS:
            heading = self._section(page, section)
            heading.other_after = True  # shown with its table, which isn't a row
            table = page.place(tk.Frame(page.frame, bg=ui.BG))
            for c, weight in enumerate((5, 2, 2, 3)):
                table.columnconfigure(c, weight=weight, uniform="binds")
            for c, words in enumerate(heads):
                label = tk.Label(table, text=tr(words), font=ui.text(12, True), fg=ui.DIM, bg=ui.BG, anchor="w")
                label.grid(row=0, column=c, sticky="w", padx=ui.px((0, 12)), pady=ui.px((4, 4)))
                if c:
                    self.bind_heads.append((label, c))
            for r, (action, *controls) in enumerate(rows):
                tk.Frame(table, bg=ui.EDGE, height=1).grid(row=2 * r + 1, column=0, columnspan=4, sticky="ew")
                cell = ui.wrapped(table, tr(action), ui.text(14), ui.FG, ui.BG, ui.px(300))
                cell.grid(row=2 * r + 2, column=0, sticky="ew", padx=ui.px((0, 12)), pady=ui.px(6))
                self.bind_actions.append(cell)
                for c, control in enumerate(controls, start=1):
                    pair = control if isinstance(control, tuple) else None
                    words = pair[0] if pair else control
                    label = tk.Label(table, text=tr(words) if c == 3 else pad_text(words), font=ui.text(14, True),
                                     fg=ui.FG, bg=ui.BG, anchor="w", justify="left")
                    label.grid(row=2 * r + 2, column=c, sticky="w", padx=ui.px((0, 12)), pady=ui.px(6))
                    self.bind_cells.append((label, c, pair))
            self._item(page, table, other=True)
        self._remark(page, "Fight attacks on the triggers (Controls) puts a controller's light and heavy attacks on RT "
                           "and LT (R2 and L2); the mouse buttons attack either way.")
        row = self._row(page, "Keyboard and mouse", more="The layout is fixed: the prompts and the key images in the "
                                                         "game are drawn for it.")
        row.buttons((tr("Full page with notes"), lambda: webbrowser.open(CONTROLS_URL)))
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
            label.configure(fg=ui.FG if used[c] else ui.DIM)
        for label, c in self.bind_heads:
            label.configure(fg=ui.ACCENT if used[c] else ui.DIM)

    def _input_device_picked(self):
        """KBM picked: mouse look and Direct (1:1) start on, as the defaults, whatever they were left at."""
        if self.vars["input_device"].get() == KBM_DEVICE:
            self.vars["mouse_look"].set(True)
            self.vars["mouse_look_direct"].set(True)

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
        for control in self.controls.get("resolution", ()) + self.controls.get("render_scale", ()):
            control.redraw()

    def _build_credits(self):
        """Credits: what the port is built on, as in the README's Credits."""
        page = self.pages["Credits"] = Page("Credits", self.columns["Credits"])
        page.frame.grid(row=0, column=0, sticky="ew")
        self._section(page, "Built on")
        for title, words, url in CREDITS:
            row = self._row(page, title, words)
            if url:
                ui.link(row.ctl, url.split("://", 1)[-1], lambda u=url: webbrowser.open(u)).pack()

    def _empty(self, name):
        """A page about to be filled again."""
        page = self.pages[name]
        for child in page.frame.winfo_children():
            child.destroy()
        page.items, page.section, page.next = [], None, 0
        self.tip = None
        return page

    # saving ---------------------------------------------------------------
    def _autosave(self):
        if self._save_pending:
            self.after_cancel(self._save_pending)
        self._save_pending = self.after(500, self._save_now)

    def _save_now(self):
        self._save_pending = None
        try:
            save_settings(self.collect())
        except OSError as e:
            self.status.set(tr("Couldn't save the settings: {error}", error=e))
            return
        self.saved = self._snapshot()

    def reset_tab(self):
        """Reset <tab>: the open settings tab's settings back to their defaults (asked first)."""
        title = tr("Reset {tab}", tab=tr(self.tab))
        if not messagebox.askyesno(title, tr("Put the {tab} settings back to their defaults?", tab=tr(self.tab))):
            return
        for key in self.pages[self.tab].keys:
            if key in self.vars and key in DEFAULTS and key not in ("launcher_language", "language", "monitor", "gpu"):
                self.vars[key].set(DEFAULTS[key])

    def _touched(self, key):
        TOUCHED.add(key)
        if not self._override_pending:  # once per burst of changes (one click can set several settings)
            self._override_pending = True
            self.after_idle(self.refresh_overrides)

    def _screen(self):
        """The main screen's size after Windows' scaling, which the window size for Windowed is worked out from."""
        return round(self.winfo_screenwidth() / ui.SCALE), round(self.winfo_screenheight() / ui.SCALE)

    def _toml_preview(self):
        """What Play would do to tbc.toml now: (kept names, the file's values)."""
        s = dict(self.collect())
        wanted = game_cvars(s, self._screen())
        force = set(wanted) if FORCE_ALL["on"] else touched_cvars(TOUCHED)
        state, kept, _ = sync_game_toml(Path(self.info["exe"]).parent / "tbc.toml", wanted,
                                        s.get("toml_written") or {}, force, write=False)
        return kept, state["file"]

    def refresh_overrides(self):
        """Under each launcher setting that tbc.toml overrides (a value kept from there), a note with the value the
        game will use (GitHub issue 24: Frame rate showed 30 but tbc.toml's frame_rate = 60 was used)."""
        self._override_pending = False
        try:
            if not self.winfo_exists():  # drawn again since this was scheduled
                return
        except tk.TclError:
            return
        try:
            kept, values = self._toml_preview()
        except (OSError, KeyError, ValueError, IndexError):
            kept, values = [], {}
        for key, row in self.rows.items():
            names = [n for n in LAUNCHER_CVARS.get(key, ()) if n in kept]
            label = self.override_labels.get(key)
            if not names:
                if label:
                    label.pack_forget()
                continue
            words = tr("Set in tbc.toml, which the game uses: {values}. Click this setting to use the launcher's value "
                       "again.", values=", ".join(f"{n} = {values.get(n, '?')}" for n in names))
            if label is None:
                label = self.override_labels[key] = row.note(words, ui.text(12, True), ui.ACCENT_HOVER)
            label.configure(text=words)
            label.pack(fill="x", pady=ui.px((1, 0)))

    def use_launcher_settings(self):
        FORCE_ALL["on"] = True
        self.refresh_overrides()
        self.status.set(tr("At the next Play, all of the launcher's settings go into tbc.toml, replacing settings "
                           "changed there or in the game's debug menu."))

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
        """Closing: a change still waiting for its save is saved first (nothing to ask)."""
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
            s["open_page"] = self.page_name
            self.after(1, self.on_language, s, self.saved)

    def collect(self):
        for k, v in self.vars.items():
            self.s[k] = v.get()
        self.s["kbm"] = self.s.get("input_device") == KBM_DEVICE  # what the rest of the launcher reads
        self.s["auto_input"] = self.s.get("input_device") == AUTO_DEVICE
        return self.s

    def _back_in_front(self):
        if not self.winfo_exists():  # drawn again since
            return
        self.refresh_last_save()
        self.refresh_overrides()
        if self.page_name == "Saves":
            self.refresh_saves()

    def check_achievements(self):
        """On opening: when there's no achievement list yet, or one from before every language was in it, read
        it from the game's default.xex (xex_achievements.py) in a background thread, so the Achievements page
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
            if result.get("path") and self.page_name == "Achievements":
                self.refresh_achievements()
        except tk.TclError:
            pass

    def _version_pressed(self):
        if self.update:
            webbrowser.open(self.update[1])
        else:
            self.check_updates(manual=True)

    def check_updates(self, manual):
        """Asks GitHub for the newest release in a background thread. On opening (manual=False) only a newer release
        shows; from the version box, the status line also says when this is the newest or GitHub couldn't be
        reached."""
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
                    self.status.set(tr("Version {version} is out.", version=found[0].lstrip('vV')))
            elif manual:
                self.status.set(tr("You have the latest version ({version}).", version=VERSION) if found
                                else tr("Couldn't reach GitHub to check for updates."))
        except tk.TclError:  # the view was replaced (reinstall) meanwhile
            pass

    def _show_update(self, tag, url, exe_url=None):
        """An update: a card at the top of the column at the right (Download and update, What's new), and the version
        box says so."""
        if self.update:
            return
        version = tag.lstrip("vV")
        self.update = (tag, url, exe_url)
        self.version_box.set(line=tr("{version} is available", version=version), marked=True)
        card = self.update_card
        card.title.configure(text=tr("{version} is available", version=version))
        card.paragraph(tr("You have {current}. Your saves and settings stay.", current=VERSION))
        buttons = tk.Frame(card.body, bg=ui.PANEL)
        buttons.pack(fill="x", pady=ui.px((12, 2)))
        if exe_url:
            get = ui.Button(buttons, tr("Download and update"), lambda: self.download_update(version, exe_url),
                            bg=ui.PANEL, style="accent")
            news = ui.Button(buttons, tr("What's new"), lambda: webbrowser.open(url), bg=ui.PANEL)
            get.pack(side="left")
            if get.w + news.w + 8 <= ui.ASIDE_WIDTH - 36:
                news.pack(side="left", padx=ui.px((8, 0)))
            else:  # longer words (German, Russian): one under the other
                get.pack_configure(side="top", anchor="w")
                news.pack(side="top", anchor="w", pady=ui.px((8, 0)))
        else:
            ui.Button(buttons, tr("What's new"), lambda: webbrowser.open(url), bg=ui.PANEL).pack(side="left")
        if self._ready:
            self.show_aside()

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

    def _open_folder(self, folder):
        try:
            open_path(str(folder))
        except OSError as e:
            messagebox.showerror(tr("Game folder"), tr("Couldn't open {folder}: {error}", folder=folder, error=e))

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

    # saves ----------------------------------------------------------------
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
        """Restore saves (user, 12 Dec, from the 007 launcher): pick a backup, confirm, and it replaces the saves;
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

    def _mission_of(self, save):
        """(the mission's name, its number) a checkpoint save carries on from, or None."""
        try:
            mission = read_checkpoint(save["path"])
        except OSError:
            mission = None
        return (mission_name(self.info, mission), mission) if mission else None

    def refresh_saves(self):
        """The Saves page: the folder and its buttons, then the saved games, newest first."""
        root = user_data_dir(self.info)
        saves = list_saves(root)
        page = self._empty("Saves")
        self._section(page, "Saves folder")
        size = sum(s["size"] for s in saves) / 1024
        count = (tr("{n} saved game. ", n=1) if len(saves) == 1 else tr("{n} saved games. ", n=len(saves))).strip() \
            if saves else tr("No saved games yet. ").strip()
        if saves:
            count += " " + (f"{size / 1024:.1f} MB" if size >= 1024 else tr("{n} KB", n=f"{size:.0f}"))
        row = self._row(page, "On this PC", more="Back up puts your saves in one zip. Restore puts a backup back, and "
                                                 "keeps a copy of what was there.")
        row.buttons((tr("Open saves folder"), self.open_saves), (tr("Back up saves"), self.backup_saves),
                    (tr("Restore saves..."), self.restore_saves))
        row.set_hint(count)
        if saves:
            self._section(page, "Saved games")
        for save in saves:
            found = self._mission_of(save)
            row = self._row(page, found[0] if found else save["name"])
            tk.Label(row.ctl, text=self._saved_at(save), font=ui.text(14, True), fg=ui.DIM, bg=ui.BG).pack()
            row.set_hint(" · ".join(x for x in (tr("Mission {n} of {total}", n=found[1], total=len(MISSIONS))
                                                if found else "", save["name"]) if x))
            self._opens(row, save["path"])
        for item, _ in page.walk():
            if item.row:
                item.row.fit(self.list_width)
        self.refresh_last_save(saves)
        self.lay_out()

    def _opens(self, row, folder):
        """A double click on the row opens its folder."""
        def go(_e):
            try:
                open_path(str(folder))
            except OSError as e:
                messagebox.showerror(tr("Saves"), tr("Couldn't open the folder: {error}", error=e))
        widgets = [row.frame]
        while widgets:
            w = widgets.pop()
            w.bind("<Double-Button-1>", go)
            widgets += w.winfo_children()

    def _saved_at(self, save):
        t = time.localtime(save["modified"])
        return self._date(t) + time.strftime("  %H:%M", t)

    def refresh_last_save(self, saves=None):
        """Where the campaign carries on: the newest checkpoint save's mission, in the footer and on its card."""
        try:
            if saves is None:
                saves = list_saves(user_data_dir(self.info))
        except OSError:
            saves = []
        self.saves, self.last_save_text = [], ""
        for save in saves:
            found = self._mission_of(save)
            if found:
                self.saves = [save]
                t = time.localtime(save["modified"])
                self.last_save_text = tr("Last save: {mission}", mission=f"{found[0]}, {self._date(t)}")
                self.save_card.lines(((tr("Mission"), found[0]),
                                      (tr("Progress"), tr("Mission {n} of {total}", n=found[1], total=len(MISSIONS))),
                                      (tr("Last saved"), self._saved_at(save))))
                break
        if self._ready:
            self.show_status()
            self.show_aside()

    @staticmethod
    def _date(t):
        """A day in the launcher's language: 17 Nov 2026 (the month's short name from the translations)."""
        months = tr("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec").split()
        return f"{t.tm_mday} {months[t.tm_mon - 1]} {t.tm_year}"

    def refresh_achievements(self):
        """The Achievements page: the unlocked ones, newest first, with their date, then the locked ones in grey. The
        pictures are the game's own, read from the player's copy (xex_achievements.py)."""
        page = self._empty("Achievements")
        self.achievements_note, self.achievement_images = "", []
        try:
            language = self.vars["language"].get()  # the achievements' names: the game's language
            items = load_achievements(self.info, LANGUAGES.get(language, 1))
        except (OSError, ValueError, KeyError) as e:
            self._remark(page, tr("Couldn't read the achievements: {error}", error=e))
            return self.lay_out()
        if not items:
            self._remark(page, "Start the game once (to the title screen) and its achievements appear here.")
            return self.lay_out()
        got = sorted((a for a in items if a["unlocked"]), key=lambda a: time.mktime(a["unlocked"]), reverse=True)
        self.achievements_note = " · ".join(
            x.strip() for x in tr("{got} of {total} unlocked    {score} of {max} G", got=len(got), total=len(items),
                                  score=sum(int(a["gamerscore"]) for a in got),
                                  max=sum(int(a["gamerscore"]) for a in items)).split("    "))
        for title, some in (("Unlocked", got), ("Locked", [a for a in items if not a["unlocked"]])):
            if some:
                self._section(page, title)
            for a in some:
                done = bool(a["unlocked"])
                row = self._row(page, a["name"], height=76)
                row.set_hint(a["description"] if done or not a.get("locked_description") else a["locked_description"])
                row.name.configure(fg=ui.FG if done else ui.DIM)
                tk.Label(row.ctl, text=f"{a['gamerscore']} G", font=ui.text(15, True), bg=ui.BG,
                         fg=ui.ACCENT_HOVER if done else ui.DIM, bd=0, pady=0).pack(anchor="e")
                tk.Label(row.ctl, text=tr("Unlocked {date}", date=self._date(a["unlocked"])) if done else tr("Locked"),
                         font=ui.text(13), fg=ui.DIM, bg=ui.BG, bd=0, pady=0).pack(anchor="e", pady=ui.px((2, 0)))
                icon = self._icon(a.get("icon_path"), done)
                box = tk.Frame(row.frame, bg=ui.PANEL, width=ui.px(66), height=ui.px(66), highlightthickness=1,
                               highlightbackground=ui.EDGE)
                box.grid(row=0, column=0, padx=ui.px((0, 16)))
                box.grid_propagate(False)
                if icon:
                    tk.Label(box, image=icon, bg=ui.PANEL, bd=0).place(relx=0.5, rely=0.5, anchor="center")
                row.fit(self.list_width)
        self.lay_out()

    def _icon(self, path, colour):
        """An achievement's picture (64 pixels), in grey while it's locked."""
        if not path or not Path(path).is_file():
            return None
        try:
            icon = tk.PhotoImage(file=str(path))
            if icon.width() > 64:
                icon = icon.subsample(-(-icon.width() // 64))
            options = ["-format", "ppm", "-background", ui.PANEL] + ([] if colour else ["-grayscale"])
            icon = tk.PhotoImage(data=ui.enlarge(self.tk.call(str(icon), "data", *options), ui.SCALE))
        except tk.TclError:
            return None
        self.achievement_images.append(icon)
        return icon

    def copy_report(self):
        try:
            kept, values = self._toml_preview()
        except (OSError, KeyError, ValueError, IndexError):
            kept, values = [], {}
        try:
            words = report_text(self.info, dict(self.collect()), screen_size(self),
                                [f"{n} = {values.get(n, '?')}" for n in kept])
            self.clipboard_clear()
            self.clipboard_append(words)
            self.update_idletasks()
        except (OSError, tk.TclError) as e:
            messagebox.showerror(tr("Copy report"), tr("Couldn't copy the report: {error}", error=e))
            return
        self.status.set(tr("Report copied. Paste it into your bug report."))

    def crash_report(self):
        try:
            out = save_crash_report(self.info)
        except OSError as e:
            messagebox.showerror(tr("Crash report"), tr("Couldn't save the report: {error}", error=e))
            return
        messagebox.showinfo(tr("Crash report"), tr("Saved {file} to {folder}.\n\nAttach it when you report a problem. "
                                                   "It contains the game log, your launcher settings and any crash "
                                                   "dump (no game files).", file=out.name, folder=out.parent))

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
        screen = self._screen()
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


class Launcher:
    def __init__(self):
        self.root = make_root(APP_NAME, hide_title_text=True)  # the header has the name
        # The opening size is the smallest too, or what a small screen has room for: the list scrolls and the bar at
        # the bottom stays (the 007 launcher's, 24 Dec).
        screen = self.root.winfo_screenwidth(), self.root.winfo_screenheight() - ui.px(80)
        width, height = min(ui.px(ui.WINDOW[0]), screen[0]), min(ui.px(ui.WINDOW[1]), screen[1])
        self.root.geometry(f"{width}x{height}+{(screen[0] - width) // 2}+{max(0, (screen[1] - height) // 2)}")
        self.root.minsize(width, height)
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
        # change: RU | EN, a reinstall in Windows' language). Windows shows it in the taskbar, not the title bar.
        self.root.title(tr(APP_NAME))
        if self.view:
            self.view.destroy()
        self.view = view
        view.pack(fill="both", expand=True)

    def _settings_view(self, info, settings=None, saved=None):
        return SettingsView(self.root, info, on_reinstall=lambda: self.show_install(), on_locate=self.locate,
                            on_language=lambda s, done: self._relabel(info, s, done), settings=settings, saved=saved)

    def show_settings(self, info, settings=None, saved=None):
        self._swap(self._settings_view(info, settings, saved))

    def _relabel(self, info, s, saved):
        """The launcher in another language: the settings screen made again behind the old one, with the settings as
        they stood, so it changes in one go."""
        launcher_text.set_language(launcher_language(s, info))
        self.root.title(tr(APP_NAME))
        old, new = self.view, self._settings_view(info, s, saved)
        new.place(relx=0, rely=0, relwidth=1, relheight=1)
        new.lower()
        self.root.update()
        self.view = new
        new.lift()
        self.root.update()
        old.destroy()
        new.place_forget()
        new.pack(fill="both", expand=True)

    def show_install(self, first_time=False, iso="", folder=None, game_language=None):
        info = load_install()
        s = load_settings()
        default = Path(info["root"]) if info and info.get("root") else None
        back = None if first_time else (lambda: (self._launcher_language(), self.show_settings(load_install())))
        # The game's language: the launcher's setting once installed (a first install starts in Windows' language).
        game_language = game_language or (s.get("language") if info else None)
        # Windows' language decides the installer's (user, 6 Dec), a reinstall of the Russian disc too; the game's
        # language then decides the launcher's and the game's (installed()).
        launcher_text.set_language(launcher_text.system_language())
        view = InstallView(self.root, on_installed=self.installed, on_back=back, default_dir=default, iso=iso,
                           game_language=game_language, on_locate=self.locate if first_time else None)
        if folder:
            view.dir_var.set(folder)
        self._swap(view)

    @staticmethod
    def _launcher_language():
        """Back from the install screen (which is in Windows' language): the launcher's own language again."""
        launcher_text.set_language(launcher_language(load_settings(), load_install()))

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
        # Brought to the front once it's drawn: started from a console, Windows can leave it behind other windows.
        def front():
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.after(300, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
        self.root.after(200, front)
        self.root.mainloop()


if __name__ == "__main__":
    Launcher().run()
