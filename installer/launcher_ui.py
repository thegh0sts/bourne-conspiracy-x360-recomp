# The look the launcher and the installer share: colours, fonts, controls, and the window's layout (Shell).
#
# From the 007 port's launcher (its 0.5.0, 24 Dec; user: "import the new launcher design from QOS while keeping the
# original bourne colour theme"): the title and the pages across the top, Settings' tabs under them, one list of rows
# with the control at the right, a column of cards beside it that stays while the list scrolls, and a bar at the bottom.
# The colours are Bourne's own (the "Revived" key art): near-black navy, amber, and its electric blue for the keyboard.
#
# Sizes are written for a screen at 100% and go through px() to follow Windows' display scaling (user, 24 Dec). Left to
# itself, Windows enlarges the finished window as a picture: soft text, and a faint line round the inside of the frame
# where the window's hidden edge is blended in. Fonts are negative numbers, which is how Tk takes pixels.

import os
import tkinter as tk
from tkinter import font as tkfont

import launcher_text

TITLE_TEXT = "The Bourne Conspiracy"  # tbc_installer.APP_NAME; the header has it as on the box (Shell)

WINDOW = (1280, 836)      # the opening size and the smallest, without the title bar (as the NHL 19 launcher)
CONTENT_WIDTH = 1400       # a bigger window: more rows, this much width at most, centred
GUTTER = 44
ASIDE_WIDTH = 330
CONTROL_WIDTH = 290
ROW_HEIGHT = 60

# Colours: Bourne's, as the launcher had them before (tbc_installer.py's palette, the "Revived" key art): near-black
# navy, amber (dark text on it, ON_ACCENT) and the key art's electric blue for keyboard focus (FOCUS). One theme: the
# 007 launcher's light one and its sun / moon button aren't here.
PALETTE = {
    "BG": "#0b0f16",       # the window
    "PANEL": "#131a25",    # cards and selectors
    "FIELD": "#1b2431",    # what can be typed in
    "FG": "#eef2f6", "DIM": "#93a1b3",
    "ACCENT": "#f0a00a", "ACCENT_HOVER": "#ffb52e", "ON_ACCENT": "#0b0f16",
    "BUTTON": "#1b2431", "BUTTON_HOVER": "#253042",
    "EDGE": "#33415a", "EDGE_HOVER": "#4a5a76", "TRACK": "#2c3748", "KNOB": "#eef2f6",
    "GREEN": "#7fbf6a", "WARN": "#ff7a4d", "FOCUS": "#1ea7e8",
}
BG = PANEL = FIELD = FG = DIM = ACCENT = ACCENT_HOVER = ON_ACCENT = BUTTON = BUTTON_HOVER = EDGE = EDGE_HOVER = ""
TRACK = KNOB = GREEN = WARN = FOCUS = ""
globals().update(PALETTE)
DARK_MODE = True  # Windows' dark title bar (tbc_installer.style_title_bar)


SCALE = 1.0


def follow_screen():
    """Before the first window: tells Windows this program draws at the screen's own size, and takes its scaling."""
    global SCALE
    if os.name != "nt":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # one scale for all screens: the main one's
    except (AttributeError, OSError):
        pass
    try:
        SCALE = max(1.0, ctypes.windll.user32.GetDpiForSystem() / 96)
    except (AttributeError, OSError):
        SCALE = 1.0


def px(n):
    """A size (or a pair of them, for padx and pady) at the screen's scaling."""
    return tuple(px(x) for x in n) if isinstance(n, tuple) else round(n * SCALE)


def text(size, bold=False):
    return ("Segoe UI Semibold" if bold else "Segoe UI", -px(size))


_CONDENSED = None


def condensed(size):
    """Titles and headings: Windows' own condensed face, or its normal width where the condensed one isn't listed."""
    global _CONDENSED
    if _CONDENSED is None:
        wanted = "Bahnschrift SemiBold Condensed"
        _CONDENSED = wanted if wanted in tkfont.families() else "Bahnschrift SemiBold"
    return (_CONDENSED, -px(size))


def shorten(words, font, width):
    """The text cut with … to fit in width pixels."""
    if font.measure(words) <= width:
        return words
    while words and font.measure(words + "…") > width:
        words = words[:-1]
    return words.rstrip() + "…"


def enlarge(ppm, scale):
    """A picture (binary PPM, as Tk gives it) at another size, smoothly: Tk itself only repeats whole pixels."""
    ppm = bytes(ppm, "latin-1") if isinstance(ppm, str) else bytes(ppm)
    head, size, depth, pixels = ppm.split(b"\n", 3)
    w, h = map(int, size.split())
    if scale == 1:
        return ppm

    def steps(n):
        """For each new pixel: the two old ones it falls between, and how far towards the second (of 256)."""
        for i in range(round(n * scale)):
            at = min(max((i + 0.5) / scale - 0.5, 0), n - 1)
            yield int(at), min(int(at) + 1, n - 1), round((at - int(at)) * 256)
    columns = [(a * 3 + c, b * 3 + c, f) for a, b, f in steps(w) for c in range(3)]
    rows = []
    for y in range(h):
        line = pixels[y * w * 3:(y + 1) * w * 3]
        rows.append([line[a] * (256 - f) + line[b] * f for a, b, f in columns])
    out = b"".join(bytes((p * (256 - f) + q * f) >> 16 for p, q in zip(rows[a], rows[b])) for a, b, f in steps(h))
    return b"P6\n%d %d\n255\n" % (len(columns) // 3, len(out) // len(columns)) + out


def round_rect(canvas, x0, y0, x1, y1, r, **kw):
    """A rectangle with round corners on a canvas (a smoothed polygon)."""
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    points = (x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
              x0, y1 - r, x0, y0 + r, x0, y0)
    kw["tags"] = (kw["tags"], "round") if "tags" in kw else "round"
    return canvas.create_polygon(points, smooth=True, **kw)


def scale_up(canvas):
    """What was drawn at 100%, at the screen's scaling. Rounded boxes go to whole pixels: between two, their straight
    edges come out wavy."""
    if SCALE != 1:
        canvas.scale("all", 0, 0, SCALE, SCALE)
        for item in canvas.find_withtag("round"):
            canvas.coords(item, *[round(c) for c in canvas.coords(item)])


class Font(tkfont.Font):
    """A font for drawing in a Control, measured at 100% like everything else there."""

    def measure(self, words, displayof=None):
        return super().measure(words, displayof) / SCALE


def wrapped(parent, words, font, colour, bg, width):
    return tk.Label(parent, text=words, font=font, fg=colour, bg=bg, anchor="w", justify="left", wraplength=width)


def link(parent, words, cmd, bg=None, font=None):
    label = tk.Label(parent, text=words, font=font or text(13), fg=ACCENT_HOVER, bg=bg or BG, cursor="hand2")
    label.bind("<Button-1>", lambda _e: cmd())
    return label


class Control(tk.Canvas):
    """A drawn control: redraws under the mouse and with the keyboard; Space and Return press it. draw() works in
    sizes at 100% (w, h, at()); redraw() then scales what it drew."""

    def __init__(self, parent, width, height, bg, press=None):
        super().__init__(parent, width=px(width), height=px(height), bg=bg, highlightthickness=0, bd=0,
                         cursor="hand2", takefocus=1)
        self.size = [width, height]
        self.hover = self.focused = False
        self.bind("<Enter>", lambda _e: self.set(hover=True))
        self.bind("<Leave>", lambda _e: self.set(hover=False))
        self.bind("<FocusIn>", lambda _e: self.set(focused=True))
        self.bind("<FocusOut>", lambda _e: self.set(focused=False))
        if press:
            self.bind("<ButtonRelease-1>", lambda e: 0 <= e.x < px(self.w) and 0 <= e.y < px(self.h) and press())
            for key in ("<space>", "<Return>"):
                self.bind(key, lambda _e: (press(), "break")[1])

    @property
    def w(self):
        return self.size[0]

    @property
    def h(self):
        return self.size[1]

    def widen(self, width):
        self.size[0] = width
        self.configure(width=px(width))

    def set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.redraw()

    def redraw(self):
        try:
            self.delete("all")
        except tk.TclError:  # drawn again (theme) since
            return
        self.draw()
        scale_up(self)

    def follow(self, var):
        var.trace_add("write", lambda *_: self.redraw())

    def ring(self, r):
        if self.focused:
            round_rect(self, 1, 1, self.w - 2, self.h - 2, r, fill="", outline=FOCUS)


class Button(Control):
    """style: "plain", "accent" (amber), "outline" (an amber edge), "card" (a card's face with an edge) or "bare"
    (words only)."""

    def __init__(self, parent, words, command, bg=None, style="plain", font=None, height=44, padx=15, play=False):
        """padx and height are at 100%."""
        self.font = Font(parent, font=font or text(13, True))
        self.words, self.command, self.style, self.padx, self.play = words, command, style, padx, play
        self.enabled = self.on = True
        self.on = False
        super().__init__(parent, self.measure(), height, bg or BG, self.press)
        self.redraw()

    def measure(self):
        return self.font.measure(self.words) + 2 * self.padx + (28 if self.play else 0)

    def press(self):
        if self.enabled:
            self.command()

    def set_text(self, words):
        self.words = words
        self.widen(self.measure())
        self.redraw()

    def enable(self, on):
        self.enabled = on
        self.configure(cursor="hand2" if on else "", takefocus=1 if on else 0)
        self.redraw()

    def draw(self):
        lit = self.hover and self.enabled
        fill, edge, ink = {
            "accent": (ACCENT_HOVER if lit else ACCENT, "", ON_ACCENT),
            "outline": (PANEL if lit else self["bg"], ACCENT, FG),
            "card": (BUTTON if lit else PANEL, ACCENT if self.on else EDGE, FG),
            "bare": (self["bg"], "", FG if lit else DIM),
        }.get(self.style, (BUTTON_HOVER if lit else BUTTON, "", FG))
        if not self.enabled:
            fill, edge, ink = PANEL, EDGE, DIM
        round_rect(self, 0, 0, self.w - 1, self.h - 1, 10 if self.h > 50 else 8, fill=fill, outline=edge)
        self.ring(8)
        x = self.w / 2
        if self.play:
            left = self.padx
            self.create_polygon(left, self.h / 2 - 8, left + 14, self.h / 2, left, self.h / 2 + 8, fill=ink,
                                outline="")
            x += 14
        self.create_text(x, self.h / 2, text=self.words, fill=ink, font=self.font)


class NavButton(Control):
    """A page's name in the header; the open one on amber."""

    def __init__(self, parent, words, command, size=23):
        self.font = Font(parent, font=condensed(size))
        self.words, self.on = words, False
        super().__init__(parent, self.font.measure(words) + 34, 44, BG, command)
        self.redraw()

    def draw(self):
        if self.on or self.hover:
            round_rect(self, 0, 0, self.w - 1, self.h - 1, 9, fill=ACCENT if self.on else PANEL, outline="")
        self.ring(9)
        self.create_text(self.w / 2, self.h / 2, text=self.words, fill=ON_ACCENT if self.on else FG, font=self.font)


class TabButton(Control):
    """A Settings tab: its name, over an amber line when open."""

    def __init__(self, parent, words, command, size=15):
        self.font = Font(parent, font=text(size, True))
        self.words, self.on = words, False
        super().__init__(parent, self.font.measure(words) + 4, 55, BG, command)
        self.redraw()

    def draw(self):
        self.create_text(self.w / 2, self.h / 2, text=self.words, fill=FG if self.on or self.hover else DIM,
                         font=self.font)
        if self.on or self.focused:
            self.create_rectangle(2, self.h - 3, self.w - 2, self.h, fill=ACCENT if self.on else FOCUS, width=0)


class Selector(Control):
    """One of a few choices: its name between two arrows, with a small mark for each choice under it. Goes round at
    the ends. current() gives the chosen index and choose(i) picks one; drawn again when var changes. Left and Right
    when it has the keyboard."""

    def __init__(self, parent, labels, current, choose, var=None, bg=None):
        self.labels, self.current, self.choose, self.over = list(labels), current, choose, 0
        self.font = Font(parent, font=text(14, True))
        super().__init__(parent, CONTROL_WIDTH, 48, bg or BG)
        self.bind("<Motion>", lambda e: self.set(over=self.side(e.x)))
        self.bind("<Leave>", lambda _e: self.set(over=0, hover=False))
        self.bind("<Button-1>", lambda e: (self.focus_set(), self.step(self.side(e.x)), "break")[2])
        self.bind("<Double-Button-1>", lambda e: (self.step(self.side(e.x)), "break")[1])
        self.bind("<Left>", lambda _e: (self.step(-1), "break")[1])
        self.bind("<Right>", lambda _e: (self.step(1), "break")[1])
        for key in ("<space>", "<Return>"):
            self.bind(key, lambda _e: (self.step(1), "break")[1])
        if var is not None:
            self.follow(var)
        self.redraw()

    def set_labels(self, labels):
        """Other choices (Bourne: the output resolutions follow the screen ratio)."""
        self.labels = list(labels)
        self.redraw()

    def side(self, x):
        return -1 if x < px(56) else 1 if x > px(self.w - 56) else 0

    def step(self, d):
        if d and len(self.labels) > 1:
            self.choose((self.current() + d) % len(self.labels))
            self.redraw()

    def draw(self):
        w, h, n, at = self.w, self.h, len(self.labels), self.current()
        round_rect(self, 0, 0, w - 1, h - 1, 9, fill=PANEL, outline=FOCUS if self.focused else EDGE)
        for d, x in ((-1, 22), (1, w - 22)):
            self.create_line(x + 3 * -d, h / 2 - 5, x + 2 * d, h / 2, x + 3 * -d, h / 2 + 5, width=px(2), capstyle="round",
                             joinstyle="round", fill=ACCENT_HOVER if self.over == d else ACCENT)
        words = self.labels[at] if 0 <= at < n else ""
        self.create_text(w / 2, h / 2 - 5, text=shorten(words, self.font, w - 88), font=self.font, fill=FG)
        size = min(16, (w - 100) / max(n, 1) - 4)
        x = w / 2 - (n * (size + 4) - 4) / 2
        for i in range(n):
            self.create_rectangle(x, h - 14, x + size, h - 11, width=0, fill=ACCENT if i == at else EDGE)
            x += size + 4


class Slider(tk.Frame):
    """A value in a range: click or drag; Left and Right when it has the keyboard."""

    def __init__(self, parent, var, lo, hi, step, unit="", bg=None):
        bg = bg or BG
        super().__init__(parent, bg=bg, width=px(CONTROL_WIDTH), height=px(44))
        self.pack_propagate(False)
        self.var, self.lo, self.hi, self.step, self.unit = var, lo, hi, step, unit
        self.value = tk.Label(self, font=text(14, True), fg=FG, bg=bg, anchor="e")
        self.value.pack(side="right", fill="y")
        self.bar = tk.Canvas(self, width=px(CONTROL_WIDTH - 64), height=px(44), bg=bg, highlightthickness=0, bd=0,
                             cursor="hand2", takefocus=1)
        self.bar.pack(side="left")
        for event in ("<Button-1>", "<B1-Motion>"):
            self.bar.bind(event, self.pick)
        self.bar.bind("<Left>", lambda _e: self.nudge(-1))
        self.bar.bind("<Right>", lambda _e: self.nudge(1))
        self.bar.bind("<FocusIn>", lambda _e: self.draw())
        self.bar.bind("<FocusOut>", lambda _e: self.draw())
        var.trace_add("write", lambda *_: self.draw())
        self.draw()

    def clamp(self, x):
        return max(self.lo, min(self.hi, self.lo + round((x - self.lo) / self.step) * self.step))

    def pick(self, e):
        width = CONTROL_WIDTH - 64 - 18
        self.var.set(self.clamp(self.lo + (e.x / SCALE - 9) / width * (self.hi - self.lo)))
        self.bar.focus_set()
        return "break"

    def nudge(self, d):
        self.var.set(self.clamp(int(self.var.get()) + d * self.step))
        return "break"

    def draw(self):
        try:
            now = self.clamp(int(self.var.get()))
            self.bar.delete("all")
        except (tk.TclError, ValueError):
            return
        width, y = CONTROL_WIDTH - 64, 22
        x = 9 + (width - 18) * (now - self.lo) / (self.hi - self.lo)
        round_rect(self.bar, 2, y - 3, width - 2, y + 3, 3, fill=TRACK, outline="")
        round_rect(self.bar, 2, y - 3, max(8, x), y + 3, 3, fill=ACCENT, outline="")
        focused = self.bar.focus_get() is self.bar if self.bar.winfo_exists() else False
        self.bar.create_oval(x - 8, y - 8, x + 8, y + 8, fill=ACCENT, outline=FOCUS if focused else KNOB, width=px(2))
        scale_up(self.bar)
        self.value.configure(text=f"{now}{self.unit}")


class Field(tk.Canvas):
    """Something to type in. hint shows while it's empty. width 0: as wide as it's given."""

    def __init__(self, parent, var, hint="", bg=None, width=CONTROL_WIDTH, height=48, icon=False, face=None,
                 font=None):
        super().__init__(parent, width=px(width or 100), height=px(height), bg=bg or BG, highlightthickness=0, bd=0)
        self.face, self.icon, self.var, self.tall = face or FIELD, icon, var, height
        self.entry = tk.Entry(self, textvariable=var, font=font or text(14), bg=self.face, fg=FG, bd=0, relief="flat",
                              insertbackground=FG, highlightthickness=0, disabledbackground=self.face,
                              disabledforeground=DIM)
        self.hint = tk.Label(self, text=hint, font=font or text(14), fg=DIM, bg=self.face, cursor="xterm")
        self.hint.bind("<Button-1>", lambda _e: self.entry.focus_set())
        self.entry.bind("<FocusIn>", lambda _e: self.draw(True))
        self.entry.bind("<FocusOut>", lambda _e: self.draw(False))
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<Button-1>", lambda _e: self.entry.focus_set())
        var.trace_add("write", lambda *_: self.show_hint())
        self.focused = False

    def draw(self, focused=None):
        if focused is not None:
            self.focused = focused
        self.delete("all")
        w, h, left = self.winfo_width() / SCALE, self.tall, 38 if self.icon else 14
        round_rect(self, 0, 0, w - 1, h - 1, 9, fill=self.face, outline=FOCUS if self.focused else EDGE)
        if self.icon:
            y = h / 2
            self.create_oval(14, y - 7, 25, y + 4, outline=DIM, width=px(2))
            self.create_line(24, y + 3, 28, y + 7, fill=DIM, width=px(2), capstyle="round")
        scale_up(self)
        self.entry.place(x=px(left), y=px(8), width=px(w - left - 12), height=px(h - 16))
        self.show_hint()

    def show_hint(self):
        try:
            if self.var.get() or self.focused:
                self.hint.place_forget()
            else:
                self.hint.place(in_=self.entry, x=0, rely=0.5, anchor="w")
        except tk.TclError:
            pass


class Progress(tk.Canvas):
    def __init__(self, parent, bg=None):
        super().__init__(parent, height=px(12), bg=bg or BG, highlightthickness=0, bd=0)
        self.part = 0.0
        self.bind("<Configure>", lambda _e: self.set(self.part))

    def set(self, part):
        self.part = max(0.0, min(1.0, float(part)))
        self.delete("all")
        w = self.winfo_width() / SCALE
        round_rect(self, 0, 0, w - 1, 11, 6, fill=FIELD, outline=EDGE)
        if self.part > 0:
            round_rect(self, 0, 0, max(12, (w - 1) * self.part), 11, 6, fill=ACCENT, outline="")
        scale_up(self)


class Card(tk.Canvas):
    """A rounded box in the column at the right. body holds what's in it; at_least keeps it from changing height."""

    def __init__(self, parent, title="", edge=None):
        self.inside = px(ASIDE_WIDTH - 36)
        super().__init__(parent, width=px(ASIDE_WIDTH), height=px(40), bg=BG, highlightthickness=0, bd=0)
        self.edge, self.at_least = edge or EDGE, 0
        self.body = tk.Frame(self, bg=PANEL)
        self.create_window(px(18), px(15), window=self.body, anchor="nw", width=self.inside, tags="body")
        self.title = wrapped(self.body, title, text(16, True), FG, PANEL, self.inside)
        self.title.pack(fill="x")
        self.body.bind("<Configure>", lambda _e: self.fit())

    def needed(self):
        self.body.update_idletasks()
        return max(self.at_least, self.body.winfo_reqheight() + px(31))

    def fit(self):
        height = max(self.at_least, self.body.winfo_reqheight() + px(31))
        self.configure(height=height)
        self.delete("box")
        self.tag_lower(round_rect(self, 0, 0, px(ASIDE_WIDTH) - 1, height - 1, px(12), fill=PANEL, outline=self.edge,
                                  tags="box"))

    def clear(self):
        for child in self.body.winfo_children():
            if child is not self.title:
                child.destroy()

    def lines(self, pairs):
        """Two columns: what it is, and its value at the right."""
        self.clear()
        bold = tkfont.Font(self, font=text(13, True))
        plain = tkfont.Font(self, font=text(13))
        for name, value in pairs:
            row = tk.Frame(self.body, bg=PANEL)
            row.pack(fill="x", pady=px((6, 0)))
            tk.Label(row, text=name, font=plain, fg=DIM, bg=PANEL).pack(side="left")
            room = self.inside - plain.measure(name) - px(18)
            tk.Label(row, text=shorten(str(value), bold, room), font=bold, fg=FG, bg=PANEL).pack(side="right")

    def paragraph(self, words, colour=None):
        label = wrapped(self.body, words, text(13), colour or DIM, PANEL, self.inside)
        label.pack(fill="x", pady=px((6, 0)))
        return label


class SlimScrollbar(tk.Canvas):
    """A vertical scroll bar: a thin thumb, amber while dragged, hidden when everything fits; no arrows. A click on
    the track pages up or down."""

    WIDTH = 12

    def __init__(self, parent, command, bg=None):
        super().__init__(parent, width=px(self.WIDTH), height=1, bg=bg or BG, highlightthickness=0, bd=0)
        self.command, self.first, self.last = command, 0.0, 1.0
        self.over, self.dragging = False, None
        self.thumb = self.create_rectangle(0, 0, 0, 0, width=0)
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Enter>", lambda e: self._over(True))
        self.bind("<Leave>", lambda e: self._over(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self.draw()

    def draw(self):
        height = max(1, self.winfo_height())
        if self.first <= 0 and self.last >= 1:
            self.coords(self.thumb, -9, -9, -9, -9)
            return
        top = int(self.first * height)
        bottom = max(top + px(24), int(self.last * height))
        self.coords(self.thumb, px(4), top + 2, px(self.WIDTH - 3), min(height, bottom) - 2)
        self.itemconfigure(self.thumb, fill=ACCENT if self.dragging is not None else
                           EDGE_HOVER if self.over else EDGE)

    def _over(self, on):
        self.over = on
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


class Row:
    """A row of the list: a name with a dot when it's changed from its default, a short line under it, and what it's
    set with at the right (ctl). under(): room below for more (the DLC packs, a note)."""

    def __init__(self, parent, name, hint="", height=ROW_HEIGHT):
        self.frame = tk.Frame(parent, bg=BG)
        self.frame.columnconfigure(1, weight=1)
        tk.Frame(self.frame, bg=BG, width=0, height=px(height)).grid(row=0, column=0)
        self.words = tk.Frame(self.frame, bg=BG)
        self.words.grid(row=0, column=1, sticky="ew")
        self.ctl = tk.Frame(self.frame, bg=BG)
        self.ctl.grid(row=0, column=2, sticky="e", padx=px((24, 0)))
        top = tk.Frame(self.words, bg=BG)
        top.pack(fill="x")
        self.name = tk.Label(top, text=name, font=text(15, True), fg=FG, bg=BG, anchor="w", justify="left", bd=0,
                             pady=0)
        self.name.pack(side="left")
        self.dot = tk.Canvas(top, width=px(9), height=px(9), bg=BG, highlightthickness=0, bd=0)
        self.dot.pack(side="left", padx=px((9, 0)))
        self.changed = False
        self.hint = None
        self.notes = []
        if hint:
            self.set_hint(hint)

    def set_hint(self, words, colour=None):
        if self.hint is None:
            self.hint = self.note(words, text(13), colour or DIM)
        self.hint.configure(text=words, fg=colour or DIM)

    def note(self, words, font, colour):
        """Another line under the name; it wraps in the room the control leaves (fit)."""
        label = wrapped(self.words, words, font, colour, BG, px(400))
        label.configure(bd=0, pady=0)
        label.pack(fill="x", pady=px((1, 0)))
        self.notes.append(label)
        self.fit(getattr(self, "width", px(818)))
        return label

    def under(self):
        frame = tk.Frame(self.frame, bg=BG)
        frame.grid(row=1, column=1, columnspan=2, sticky="ew", pady=px((0, 8)))
        return frame

    def fit(self, width):
        self.width = width
        room = max(px(200), width - self.ctl.winfo_reqwidth() - px(30))
        for label in self.notes:
            label.configure(wraplength=room)
        self.name.configure(wraplength=room - px(20))

    def set_changed(self, on):
        if on != self.changed:
            self.changed = on
            self.dot.delete("all")
            if on:
                self.dot.create_oval(0, 0, px(8), px(8), fill=ACCENT, outline="")

    def buttons(self, *buttons):
        for i, (words, command) in enumerate(buttons):
            Button(self.ctl, words, command).pack(side="left", padx=px((0 if i == 0 else 8, 0)))


def heading(parent, words):
    return tk.Label(parent, text=words, font=condensed(21), fg=FG, bg=BG, anchor="w", bd=0, pady=0)


class Column:
    """A page's list: scrolls with the wheel and the window's scroll bar (Shell)."""

    def __init__(self, shell):
        self.shell, self.view = shell, (0.0, 1.0)
        self.canvas = tk.Canvas(shell.list_area, bg=BG, highlightthickness=0, bd=0)
        self.canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.inner = tk.Frame(self.canvas, bg=BG)
        self.inner.columnconfigure(0, weight=1)
        self.window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self._moved, yscrollincrement=px(20))
        self.inner.bind("<Configure>", lambda _e: self.measure())
        self.canvas.bind("<Configure>", lambda _e: self.measure())

    def _moved(self, first, last):
        self.view = (float(first), float(last))
        if self.shell.column is self:
            self.shell.bar.set(first, last)

    def measure(self):
        self.canvas.itemconfigure(self.window, width=self.canvas.winfo_width())
        height = self.inner.winfo_reqheight()
        self.canvas.configure(scrollregion=(0, 0, 1, max(height, self.canvas.winfo_height())))

    def top(self):
        self.canvas.yview_moveto(0)

    def wheel(self, delta):
        if self.view[0] > 0 or self.view[1] < 1:
            self.canvas.yview_scroll(-3 * (int(delta / 120) or (1 if delta > 0 else -1)), "units")


class Shell(tk.Frame):
    """The window: header (the title; the caller adds to header_right), tabs (when wanted), the page's title with a
    note at its right, the list (Column) with the cards beside it (aside), and the footer. sized() is called after the
    window changes size, with list_width up to date: rows wrap to that, never to what the layout gives them, which
    could go round for ever."""

    def __init__(self, master, tabs=False):
        super().__init__(master, bg=BG)
        self.column, self.list_width, self.gutter, self._size = None, px(818), px(GUTTER), None
        self.header = self._band(78, "top")
        block = tk.Frame(self.header, bg=BG)
        block.pack(side="left")
        # The title as on the box, as the sidebar had it before: "Robert Ludlum's" over the name, and PC PORT.
        tr = launcher_text.tr
        for line, size, colour in ((tr("Robert Ludlum's").upper(), 15, ACCENT), (tr(TITLE_TEXT).upper(), 26, FG),
                                   (tr("PC PORT"), 15, DIM)):
            tk.Label(block, text=line, font=condensed(size), fg=colour, bg=BG, anchor="w", bd=0, padx=0, pady=0,
                     highlightthickness=0).pack(fill="x", pady=px((0, 0)))
        self.tabs = None
        if tabs:
            self.tabs = self._band(56, "top", line="bottom")
        self.footer = self._band(84, "bottom", line="top")
        self.banners = self._band(None, "top")
        main = tk.Frame(self, bg=BG)
        main.pack(side="top", fill="both", expand=True)
        self.bar = SlimScrollbar(main, lambda *a: self.column and self.column.canvas.yview(*a))
        self.bar.pack(side="right", fill="y", pady=px(2))
        self.main = tk.Frame(main, bg=BG)
        self.main.pack(side="left", fill="both", expand=True)
        head = tk.Frame(self.main, bg=BG)
        head.pack(fill="x", pady=px((18, 6)))
        self.title = tk.Label(head, font=condensed(36), fg=FG, bg=BG, anchor="w", bd=0, pady=0)
        self.title.pack(side="left")
        self.note = tk.Label(head, font=text(13), fg=DIM, bg=BG, anchor="e")
        self.note.pack(side="right", anchor="s", pady=px((0, 5)))
        body = tk.Frame(self.main, bg=BG)
        body.pack(fill="both", expand=True)
        self.aside = tk.Frame(body, bg=BG, width=px(ASIDE_WIDTH))
        self.aside.pack(side="right", fill="y", padx=px((44, 0)), pady=px((8, 0)))
        self.aside.pack_propagate(False)
        self.list_area = tk.Frame(body, bg=BG)
        self.list_area.pack(side="left", fill="both", expand=True)
        self.bind("<Configure>", self._resized)
        self.bind_all("<MouseWheel>", lambda e: self._wheel(e.delta))
        self.bind_all("<Button-4>", lambda _e: self._wheel(120))
        self.bind_all("<Button-5>", lambda _e: self._wheel(-120))

    def _band(self, height, side, line=None):
        outer = tk.Frame(self, bg=BG)
        outer.pack(side=side, fill="x")
        if height:
            outer.configure(height=px(height))
            outer.pack_propagate(False)
        if line:
            tk.Frame(outer, bg=EDGE, height=1).pack(side=line, fill="x")
        inner = tk.Frame(outer, bg=BG, padx=px(GUTTER), height=1)
        inner.pack(fill="both", expand=True)
        self.__dict__.setdefault("_bands", []).append(inner)
        return inner

    def _resized(self, event):
        if event.widget is not self or (event.width, event.height) == self._size:
            return
        self._size = (event.width, event.height)
        self.gutter = max(px(GUTTER), (event.width - px(CONTENT_WIDTH)) // 2)
        for band in self._bands:
            band.configure(padx=self.gutter)
        self.main.pack_configure(padx=(self.gutter, self.gutter - px(SlimScrollbar.WIDTH)))
        self.list_width = event.width - 2 * self.gutter - px(ASIDE_WIDTH + 44)
        self.after_idle(self._after_resize)

    def _after_resize(self):
        try:
            if self.winfo_exists():
                self.update_idletasks()
                self.sized()
        except tk.TclError:
            pass

    def sized(self):
        pass

    def show_column(self, column):
        self.column = column
        tk.Misc.tkraise(column.canvas)
        self.bar.set(*column.view)

    def _wheel(self, delta):
        try:
            if self.winfo_exists() and self.column:
                self.column.wheel(delta)
        except tk.TclError:  # a view the launcher has already swapped out
            pass


class VersionBox(Control):
    """The footer's version, with what a click does (or that there's an update) under it."""

    def __init__(self, parent, version, line, command):
        self.version, self.line, self.marked = version, line, False
        self.top, self.low = Font(parent, font=text(14, True)), Font(parent, font=text(13))
        super().__init__(parent, 100, 54, BG, command)
        self.redraw()

    def draw(self):
        width = max(self.top.measure(self.version), self.low.measure(self.line)) + 34
        if width != self.w:
            self.widen(width)
        round_rect(self, 0, 0, width - 1, 53, 10, fill=BUTTON if self.hover else PANEL,
                   outline=ACCENT if self.marked else "")
        self.ring(9)
        self.create_text(16, 18, text=self.version, font=self.top, fill=FG, anchor="w")
        self.create_text(16, 37, text=self.line, font=self.low, fill=ACCENT_HOVER if self.marked else DIM, anchor="w")
