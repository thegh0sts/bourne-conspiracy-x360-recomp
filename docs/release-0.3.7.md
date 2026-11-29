**SMAA, a faster renderer, no more shader stutter on first visits, and a first Linux build.** You need your own copy of the game (Xbox 360 disc image); nothing from the game is included.

**Updating?** Click **Download and update** in the launcher (or download `BourneConspiracy.exe` and run it), then **Reinstall now** when the launcher asks: the game itself changed this time. Your settings and saves are kept.

### New
- **SMAA anti-aliasing**, now the default (Display tab: Off | FXAA | SMAA). Cleaner edges than FXAA, keeps text and textures sharp, and leaves subtitles alone (FXAA turned them into specks). FXAA strong is gone.
- **Shaders are built when the game starts, not while you play.** The first visit to a level no longer stutters while the renderer builds its shaders: the game ships a list of the shaders a full playthrough needs, as pointers into your own game files, and builds them at the first start (a few seconds, once).
- **Faster native renderer**, with speed-ups from the 007 port. **Render threads** (Graphics tab): Auto picks 1-4 from your CPU.
- **Screen ratio** (Display tab): 16:9 or 21:9, with each ratio's own resolutions (UW 720p to UW 1600p render sizes).
- **Clear shader cache** (Game files tab), for glitches after an update.
- **Linux (experimental):** `BourneConspiracy-linux-x86_64`, for glibc 2.31 or newer and the Steam Deck. It builds the game in a container, so you need Podman (or Docker). Please report what works and what doesn't.

### Fixes
- **No more grid of dots around bright lights** in depth of field above 720p render resolution (the museum's screens and lamps).
- **VSync now works** (it did nothing with the native renderer).
- **Quit Game no longer shows in Extras.**
- **A graphics driver reset now closes the game with a message** saying what to try, instead of leaving a frozen or black window.
- The desktop shortcut and crash reports go to the desktop Windows actually shows (OneDrive desktops included), and a launcher-only update now sticks.

### Changed
- **Xenos is removed:** the native renderer is the only renderer.
- **Depth of Field / Bloom** is one switch (Bloom alone changed nothing).
- **Original Xbox 360 frame pacing** is removed (it only made the game slower).
- The launcher has a new layout: button groups instead of drop-downs, slim scroll bars, a language picker in the header (Game, EN, DE, FR, ES, IT), and it opens on the Game files tab.

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause). SMAA by Jorge Jimenez et al. (MIT).

Full list in [CHANGELOG.md](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/CHANGELOG.md).
