**Alt+Tab in Fullscreen works again.** You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

**Updating?** Click **Download and update** in the launcher (or download `BourneConspiracy.exe` and run it), then **Reinstall now**: the game's runtime changed. Your settings and saves are kept.

### Fixed
- **Alt+Tab in Fullscreen:** switching to another window and back while the display mode was **Fullscreen** could leave the picture black or frozen, while the game and its sound kept running. The game now restores the picture as soon as you switch back. (Borderless and Windowed weren't affected.)

### RTX 50 series crash
Thank you to everyone who sent crash reports. A player with an RTX 50 card confirms that 0.3.18 fixed the crash for them. If you have an RTX 50 card and it still crashes on 0.3.19, please turn on **Graphics crash checks** (Game files tab), play to that spot, and send the report (**Game files > Save crash report**).

### Supported discs
| Disc | Media ID |
| --- | --- |
| Retail disc (region-free) | 36BCBAA4 |
| Russian edition | 4DE6B22E |

GPU crash dumps use NVIDIA Nsight Aftermath (`GFSDK_Aftermath_Lib.x64.dll`, under NVIDIA's licence: see the `licenses` folder).

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause).

Full list in [CHANGELOG.md](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/CHANGELOG.md).
