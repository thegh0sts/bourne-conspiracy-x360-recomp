**The launcher and `tbc.toml` now agree, warnings for setups that cause trouble, and faster updates.** You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

**Updating?** Click **Download and update** in the launcher (or download `BourneConspiracy.exe` and run it), then **Reinstall now** when the launcher asks: the game code changed. Your settings and saves are kept.

### Fixes
- **A setting changed back to its default in the game's debug menu now stays that way**, instead of the launcher putting its own value back at the next Play. ([#24](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/issues/24))
- **Clicking a setting in the launcher makes the game use it again**, even if you click the value it already shows. Before, a value saved from the debug menu could keep winning, so the launcher could say 30 FPS while the game ran at 60.

### New
- **See where `tbc.toml` overrides the launcher.** A red note under the setting shows the value the game will use. **Use the launcher's settings** (Game files tab) puts all of the launcher's settings back at the next Play.
- **Warnings for setups that cause trouble:**
  - the intro logo videos missing from the game files (without them, Continue can hang on the loading screen);
  - `tbc.exe` not being the one this install built (for example, copied from an older install);
  - installing inside another install or build folder, or into a very long path.
- **The game log and the install log name your CPU, its cores and threads, and your RAM**, which helps with bug reports.

### Changed
- **Faster updates.** Updating no longer recompiles everything from scratch, and the game code is generated once instead of twice.

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause).

Full list in [CHANGELOG.md](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/CHANGELOG.md).
