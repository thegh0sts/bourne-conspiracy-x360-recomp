**Your own settings now stick, install from a folder, smaller logs and a smaller download.** You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

**Updating?** Click **Download and update** in the launcher (or download `BourneConspiracy.exe` and run it), then **Reinstall now** when the launcher asks: the bundled renderer and SDK changed. Your settings and saves are kept.

### New
- **Install from an extracted game folder.** Next to **Choose ISO...** there's now **Folder...**: pick the folder you extracted your disc into (the one with `default.xex`). The installer checks it's The Bourne Conspiracy, then copies the game files into the install, so your folder is never changed. Installing from the `.iso` works as before.
- **Detailed logs** (Game files tab), off by default: turn it on when you're asked for logs for a bug report.

### Fixes
- **Settings in `tbc.toml` and the game's debug menu now stick.** The launcher used to pass its settings on the command line, which overrode `tbc.toml` (next to `tbc.exe`) at every start. It now writes its settings into `tbc.toml`, and the most recent change wins: a setting you change in `tbc.toml` or the debug menu is kept until you change it again in the launcher. Settings the launcher doesn't have (for example `audio_maxqframes`) are left alone.
- **Folder settings in `tbc.toml` work** (`user_data_root`, `cache_root` and the others were read before the file was loaded).
- **Logs no longer grow forever.** The game added every session to the same `game.log` (some reached 150 MB). Each start now begins a new log; the session before is kept as `game.previous.log`. The renderer's status lines come once a minute instead of every 10 seconds.

### Changed
- **Smaller download:** the bundled renderer and SDK went from 57 MB to 35 MB. The unused Xenos renderer is gone from it entirely (its settings, such as `texture_cache_memory_limit_*` and `render_target_path_d3d12`, never did anything with the native renderer).

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause).

Full list in [CHANGELOG.md](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/CHANGELOG.md).
