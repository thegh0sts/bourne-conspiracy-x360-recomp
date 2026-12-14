**The RTX 50 series graphics crash is fixed, the launcher has a new layout, and Discord can show what you're playing.** Run the launcher: it offers the update, then click **Reinstall now** (the game's runtime changed). Your settings and saves are kept. You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

### Fixed
- **RTX 50 series:** the graphics driver reset (game closing) at the same spot each time, such as the Paris car chase, is fixed. RTX 50 cards now end hidden pixels with a different GPU instruction; a player who crashed in the car chase every time finished the game with it. Other cards are unchanged. If it still happens to you, turn on **Graphics crash checks** and send the crash report (**Game setup > Save crash report**).

### Launcher
- **New layout**: a sidebar (Play, Settings, Saves, Achievements, Credits), a **Play** page with your last save, quick settings and the graphics card the game will use, and one **Play** button at the bottom right.
- **Settings** in rows, each with its description, a **search** box and **Reset tab**. Settings are saved as you change them.
- **Saves**: a Mission column, and **Restore saves...** puts a saves backup back (your current saves are backed up first).
- New settings: **Screen** (for PCs with more than one screen), **16:10** screen ratio (1280x800 for the Steam Deck, 1920x1200, 2560x1600; experimental), **Shadow resolution**, **Black bars in in-game cutscenes**.

### Discord
- **Discord activity:** while Discord is running, your profile shows the mission you're playing and its difficulty. Turn it off in **Game setup > Discord activity**.

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause). GPU crash dumps use NVIDIA Nsight Aftermath (`GFSDK_Aftermath_Lib.x64.dll`, under NVIDIA's licence: see the `licenses` folder).
