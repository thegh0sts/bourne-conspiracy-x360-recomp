**A new look for the launcher, a new FPS counter and achievement pop-up, and Auto input: a controller and the keyboard and mouse together.** Run the launcher: it offers the update, then click **Reinstall now** (the game's code and the renderer changed). Your settings and saves are kept. You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

### Input
- **Input device: Auto | Xbox | PS | KBM** (Settings > Controls). **Auto** (the new default) plays with a controller and the keyboard and mouse at once: the button prompts and the keyboard's handling follow whichever you used last. **Xbox** and **PS** are controllers only, with that controller's buttons in the prompts. **KBM** is keyboard and mouse alone.
- **In fights with Auto**, the mouse buttons attack while you play on the keyboard, and a controller attacks on X / Y as on the Xbox 360 (or on the triggers with **Fight attacks on the triggers**).
- **New Key binds tab:** every action on the Xbox and PlayStation controllers and the keyboard and mouse, side by side.
- **Fixed: with keyboard and mouse picked, a controller still worked.** Now KBM turns the controllers off, as it should.

### FPS counter and achievement pop-ups
- **Drawn with a proper font** (Inter), sharp at any resolution, with letters for all six of the game's languages, Russian included.
- **FPS counter > Detailed** is now a box with the frame time and a line of the last frames, GPU and CPU load, RAM and VRAM, the render and display resolutions, the scaling and the anti-aliasing. **Box opacity** sets how solid it is.
- **The achievement pop-up** shows the achievement's icon, its name and its gamerscore. **Pop-up position** (Game setup) puts it in any corner, or at the top or bottom.

### Launcher
- **New look**, in the same navy and amber: the pages across the top, the settings in one list with **Find a setting**, and cards beside it explaining the setting under the mouse, with your graphics card, your last save and any update. **Show changed** lists what you changed; **Reset** puts a tab back. The window can be resized and stays sharp with Windows' display scaling. The install screen has the same layout.
- **Copy report** (Game setup > Help > Report a problem): copies a report to paste into a bug report, with your versions, PC, changed settings and the end of the last log. Folders, names and network addresses are taken out.
- The Play page and the sidebar are gone: **Play** is at the bottom right, **Close launcher when the game starts** is on Game setup.

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause). The overlay's font is [Inter](https://github.com/rsms/inter) (SIL Open Font License). GPU crash dumps use NVIDIA Nsight Aftermath (`GFSDK_Aftermath_Lib.x64.dll`, under NVIDIA's licence: see the `licenses` folder).
