**Graphics crash checks now show which draw the graphics card stopped on.** You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

**Updating?** Click **Download and update** in the launcher (or download `BourneConspiracy.exe` and run it), then **Reinstall now**: the graphics code changed. Your settings and saves are kept.

### RTX 50 series: please send one more report
Thanks to the RTX 50 players who sent crash reports with 0.3.15: the graphics driver's report shows the card tried to read from memory that wasn't there, but not which part of the scene it was drawing. This version adds that. If the game closes with a graphics driver reset for you:
1. In the launcher, **Game files** tab, turn on **Graphics crash checks**.
2. Play to that spot until it crashes again.
3. **Game files > Save crash report**, and send it to us.

The report now names the draw the card was on when it stopped, and its shaders. Turn the checks off again afterwards if you like.

### Supported discs
| Disc | Media ID |
| --- | --- |
| Retail disc (region-free) | 36BCBAA4 |
| Russian edition | 4DE6B22E |

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause).

Full list in [CHANGELOG.md](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/CHANGELOG.md).
