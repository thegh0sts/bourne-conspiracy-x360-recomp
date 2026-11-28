// tbc - when the graphics driver resets, say so and close.
#pragma once

namespace tbc::gpu_lost {

// Watches the log for the presenter failing to submit frame after frame (what follows a GPU hang that Windows
// recovered from by resetting the driver: the game can't draw any more). Then logs it, writes
// logs\crash-<pid>.txt (picked up by the launcher's Save crash report), shows a message and closes the game.
void Install();

}  // namespace tbc::gpu_lost
