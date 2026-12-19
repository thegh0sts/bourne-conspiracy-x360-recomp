// tbc - which input the player is using: keyboard and mouse, a controller, or both (Auto) (input_mode.cpp).
#pragma once

#include <cstdint>

struct PPCContext;

namespace tbc::input {
// Auto input (--input_auto, with --mnk_mode): keyboard and mouse and controllers at once.
bool AutoMode();
// Whether the keyboard's prompts and handling apply now: with keyboard and mouse alone, always; with a controller
// alone, never; in Auto, while keyboard and mouse was used last (the SDK's LastInputKind).
bool KeyboardActive();
// Keyboard and mouse input the SDK doesn't see as a pad state (mouse look's movement, the scroll wheel).
void UsedKeyboardMouse();
// From UObject::ProcessEvent (script_trace.cpp), before the event runs: notes the player's fights.
void OnProcessEvent(const PPCContext& ctx, uint8_t* base);
// From the game's XInputGetState (input_trace.cpp), before the QTE handling: Auto's fight attacks on the mouse
// buttons.
void OnControllerState(uint8_t* base, uint32_t state);
}  // namespace tbc::input
