**A likely fix for the RTX 50 series crash.** You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

**Updating?** Click **Download and update** in the launcher (or download `BourneConspiracy.exe` and run it), then **Reinstall now**: the graphics code changed. Your settings and saves are kept.

### RTX 50 series crash: found, and hopefully fixed
Thank you to the players who sent crash reports with 0.3.17. NVIDIA's crash recorder pointed straight at the cause: a few of the game's shaders hide pixels in a way (Vulkan's "demote to helper") that RTX 50 cards stumble on, at the end of the shader. RTX 40 cards run the very same shader code without trouble.

This version hides those pixels a different way on RTX 50 cards only. The picture is the same, and nothing changes on other graphics cards.

**If you have an RTX 50 card:** update, press **Reinstall now**, and play the spot where it used to crash (the Paris car chase, the yacht's submarine button). If it still crashes, please leave **Graphics crash checks** on (Game files tab) and send the report (**Game files > Save crash report**): it will tell us what's left.

### Supported discs
| Disc | Media ID |
| --- | --- |
| Retail disc (region-free) | 36BCBAA4 |
| Russian edition | 4DE6B22E |

GPU crash dumps use NVIDIA Nsight Aftermath (`GFSDK_Aftermath_Lib.x64.dll`, under NVIDIA's licence: see the `licenses` folder).

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause).

Full list in [CHANGELOG.md](https://github.com/thegh0sts/bourne-conspiracy-x360-recomp/blob/main/CHANGELOG.md).
