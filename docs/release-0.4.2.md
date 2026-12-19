**Fixes a crash when restarting a checkpoint.** Run the launcher: it offers the update, then click **Reinstall now** (the game's code changed). Your settings and saves are kept. You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

### Fixed
- **Restarting a checkpoint could crash the game** in 0.4.1, for example in the embassy after a gunfight.
  - **The cause was 0.4.1's fight fix.** The boat-fight fix keeps a list of the characters it is moving, and a character killed during a scripted animation stayed on that list. 0.4.1 started moving listed characters when a fight began, and during a checkpoint restart that could reach a character that no longer existed.
  - **Now** only characters still in play are moved, and the list is cleared whenever a checkpoint or level loads. The boat fight and the fight fix from 0.4.1 work as before.
- **Linux: the installer stopped while preparing the project files** with `TypeError: write_text() got an unexpected keyword argument 'newline'` (since 0.3.10). The Linux launcher is built with Python 3.9, and that call needs 3.10. The Linux download on this release was replaced on 20 December with a fixed build: if you downloaded `BourneConspiracy-linux-x86_64` before then, download it again. Windows is unaffected.

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause). GPU crash dumps use NVIDIA Nsight Aftermath (`GFSDK_Aftermath_Lib.x64.dll`, under NVIDIA's licence: see the `licenses` folder).
