// tbc - scripted moves in 30 FPS-sized physics steps (scripted_moves.cpp).
#pragma once

#include <cstdint>

struct PPCContext;

namespace tbc::scripted {
// From UObject::ProcessEvent (script_trace.cpp), before the event runs.
void OnProcessEvent(PPCContext& ctx, uint8_t* base);
}  // namespace tbc::scripted
