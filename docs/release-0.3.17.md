**NVIDIA's own crash recorder, to find the RTX 50 series crash.** You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

**Updating?** Click **Download and update** in the launcher (or download `BourneConspiracy.exe` and run it), then **Reinstall now**: the game's code changed. Your settings and saves are kept.

### RTX 50 series crash: where we are
If you have an RTX 5060 Ti, 5070 or 5070 Ti, the game may close with a graphics driver reset at certain spots, such as the Paris car chase or the yacht's submarine button. We know how frustrating that is, and it's our top priority. We'd rather tell you where things stand than go quiet.

**What we know so far**, thanks to your crash reports:
- It's the same crash every time: the graphics card tries to read from memory that isn't there.
- It only happens on RTX 50 cards. RTX 40 cards play the same scenes without a problem.
- It isn't caused by your settings (field of view, resolution, frame rate or anti-aliasing), by overlays, or by your driver version.
- Vulkan's own checking tools find nothing wrong on an RTX 40 card, so the cause can only be seen on an RTX 50 card.

**Why there's no fix yet:** we don't have an RTX 50 card to reproduce it on, and so far the crash reports could only narrow it down to about 24 things the card was drawing at the time.

**What this version adds:** NVIDIA's own crash recorder (Nsight Aftermath). When the crash happens, it records exactly which shader failed and what it was trying to read. One report with this should be enough to find the cause and fix it.

**How you can help** (it takes a few minutes):
1. Update and press **Reinstall now**.
2. **Game files** tab: turn on **Graphics crash checks**.
3. Play to the spot where it crashes.
4. **Game files > Save crash report**, and send us the zip.

Right now there's no setting that avoids it. Turning the checks on doesn't make the crash more likely; it just records it.

### Supported discs
| Disc | Media ID |
| --- | --- |
| Retail disc (region-free) | 36BCBAA4 |
| Russian edition | 4DE6B22E |

GPU crash dumps use NVIDIA Nsight Aftermath (`GFSDK_Aftermath_Lib.x64.dll`, under NVIDIA's licence: see the `licenses` folder).

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause).

Full list in [CHANGELOG.md](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/CHANGELOG.md).
