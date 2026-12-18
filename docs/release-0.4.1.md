**Bourne no longer slides back in fights above 30 FPS, new frame rates 40 and 50, and smoother enemies in the boat fight.** Run the launcher: it offers the update, then click **Reinstall now** (the game's code changed). Your settings and saves are kept. You need your own copy of the game (Xbox 360 disc image, or a folder you extracted it into); nothing from the game is included.

### Frame rate
- **40 and 50** join 30, 60 and the experimental 120, 144 and Unlimited.
- **Above 60 is experimental**, and the launcher now says so more clearly: scripted scenes can now and then stall there, and fights may still go wrong. If something goes wrong, play that part at 30.

### Fixed
- **Fights above 30 FPS:** Bourne no longer slides back from his opponent at the start of a fight, and enemies should no longer seem to teleport. It happened a little at 60 and more the higher the frame rate. Thanks to the player who reported it.
  - **The cause was the boat-fight fix from 0.3.14.** To keep the mission 2 boat fight from stalling above 30 FPS, it moves any character in a scripted animation 30 times a second, as on the Xbox 360, for a few seconds afterwards. It did that everywhere in the game, so enemies who enter a fight through a scripted animation, like the lone marine in the embassy, were still moving 30 times a second when the fight started, while Bourne moved every frame. The fight keeps the two fighters a set distance apart, and with them out of step it kept pushing Bourne back.
  - **Now** a character leaves those steps as soon as they start fighting, and stays out while the fight goes on. The boat fight keeps its fix: both waves still cross.
- **Boat fight (mission 2):** above 30 FPS, the enemies jumping across from the support ship now move smoothly instead of 30 times a second.

Native renderer by the [Skullburglar](https://github.com/nlwstein/skullburglar) project (BSD 3-Clause). GPU crash dumps use NVIDIA Nsight Aftermath (`GFSDK_Aftermath_Lib.x64.dll`, under NVIDIA's licence: see the `licenses` folder).
