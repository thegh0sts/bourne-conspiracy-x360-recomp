// tbc - cheats from the launcher (cheats.cpp): health, ammo, kills, adrenaline, Instinct, QTEs; with any on, no
// achievements.
#pragma once

#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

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
// Auto-complete quick-time events (qte.cpp presses the button).
bool AutoQte();
// Development logging on (cheat_probe).
bool Probing();
// A class's quick-action button: its first ByteProperty named *Button* and, per value, the face button its enum
// name says (XInput mask: A 0x1000, B 0x2000, X 0x4000, Y 0x8000; 0 unknown). Cached per class; logs it once.
struct ButtonField {
  std::string name;
  uint32_t offset = 0;
  uint16_t masks[16] = {};
  bool ok = false;
};
ButtonField ButtonFieldOf(const PPCContext& ctx, uint8_t* base, uint32_t cls);
// The button a name stands for (kInputKey_Y, ..._X, _RT, _LT, _RS, Triangle...): its press mask (XInput's, or
// kPressRT / kPressLT below), 0 when it names none.
uint16_t ButtonOfName(std::string name);
// Triggers in an auto-QTE press mask: bits XInput's buttons don't use, turned into a fully pressed trigger when the
// press is applied (qte.cpp AutoPress). RS (the right stick's click) is XInput's own 0x0080.
constexpr uint16_t kPressRT = 0x0400, kPressLT = 0x0800, kPressRS = 0x0080;
// Development: logs an object and every object inside it (its UI widgets and their components), with their set
// values, object references and strings.
void DumpTree(const PPCContext& ctx, uint8_t* base, uint32_t root, const char* what);
// The button a QTE screen (QuickActionUI) shows: its button image's material ButtonIndex, -1 when not found.
float QteButtonIndex(const PPCContext& ctx, uint8_t* base, uint32_t scene);
// The button a multi-takedown prompt shows: BourneHUD.ButtonPresses1_M's ButtonIndex, -1 when not found.
float HudButtonIndex(const PPCContext& ctx, uint8_t* base);
// Development: logs every material's ButtonIndex and the UI scenes open.
void LogButtonMaterials(const PPCContext& ctx, uint8_t* base, const char* when);
// Every input-key ByteProperty of a class (enum kInputKey_*), with the face button of each value.
struct KeyField {
  std::string owner, name;
  uint32_t offset = 0, count = 0;
  uint16_t masks[16] = {};
};
const std::vector<KeyField>& KeyFieldsOf(const PPCContext& ctx, uint8_t* base, uint32_t cls);
// Development (auto QTE): snapshot an object's property values (snapshot), or log the ones changed since.
void DiffObject(const PPCContext& ctx, uint8_t* base, uint32_t obj, const char* what,
                std::unordered_map<uint32_t, uint32_t>& last, bool snapshot);
// Development: logs an object's numbers, flags and names (one line).
void DumpObject(const PPCContext& ctx, uint8_t* base, uint32_t obj, const char* what);
// An object property's value by name (0: none).
uint32_t ObjectProp(const PPCContext& ctx, uint8_t* base, uint32_t obj, const char* name);
// The player's controller and pawn as the cheats last found them (0: none yet).
uint32_t PlayerController();
uint32_t PlayerPawn(const PPCContext& ctx, uint8_t* base);
// From UObject::ProcessEvent (script_trace.cpp): holds the cheats, at most every 100 ms.
void OnProcessEvent(const PPCContext& ctx, uint8_t* base);
}  // namespace tbc::cheats
