// tbc - watchdog for scripted moments that stall (script_watchdog.cpp).
#pragma once

#include <cstdint>

struct PPCContext;

namespace tbc::watchdog {
// From UObject::ProcessEvent (script_trace.cpp), before the event runs, on the game thread.
void OnProcessEvent(const PPCContext& ctx, uint8_t* base);
// From the frame limiter (fps_unlock.cpp): the rate to hold this frame. 60 while a retry is
// running and the set rate is above 60 (or unlimited); fps otherwise.
int32_t Rate(int32_t fps);
}  // namespace tbc::watchdog
