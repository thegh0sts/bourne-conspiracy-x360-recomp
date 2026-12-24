// tbc - cheats from the launcher (cheats.cpp): infinite health, infinite ammo; with any on, no achievements.
#pragma once

#include <cstdint>

struct PPCContext;
namespace rex::system {
class AchievementManager;
}

namespace tbc::cheats {
// Whether any cheat is on (the launcher's switches).
bool Active();
// With a cheat on: empties the runtime's achievement list, so none can be earned (achievement_list.cpp, once the
// launcher's copy of the list is written).
void BlockAchievements(rex::system::AchievementManager& achievements);
// From UObject::ProcessEvent (script_trace.cpp): holds the cheats, at most every 100 ms.
void OnProcessEvent(const PPCContext& ctx, uint8_t* base);
}  // namespace tbc::cheats
