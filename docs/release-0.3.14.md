**The mission 2 boat fight no longer gets stuck above 30 FPS.** You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

**Updating?** Click **Download and update** in the launcher (or download `BourneConspiracy.exe` and run it), then **Reinstall now**: the game's code changed. Your settings and saves are kept.

### Fixed
- **Boat fight softlock (mission 2).** Above 30 FPS, one enemy of the support ship's second wave could be thrown into the gap between the ships while running to his jump, and stay on the support ship, so the fight never ended. Enemies' scripted moves now run in 30 FPS-sized steps at any frame rate; everything else keeps your frame rate. Tested at Unlimited on the retail and Russian discs.

### Crash reports
- **When the graphics driver resets**, the crash report now lists the last graphics pipelines the game built before it, to help track down the cause.

### Known issue
Above 30 FPS a scripted scene can still stall now and then, rarely at 60 (Solomon's warehouse takedown is the known one). If one does, load the last checkpoint and play that part at 30.

### Supported discs
| Disc | Media ID |
| --- | --- |
| Retail disc (region-free) | 36BCBAA4 |
| Russian edition | 4DE6B22E |

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause).

Full list in [CHANGELOG.md](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/CHANGELOG.md).
