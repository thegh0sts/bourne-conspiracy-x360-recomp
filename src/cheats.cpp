// tbc - cheats from the launcher: infinite health and infinite ammo (user, 24 Dec, as the 007 port's).
//
// Unreal Engine 3 keeps an actor's variables at offsets the engine lays out when it loads the script classes, so
// they're found by name through the engine's own reflection, never hard-coded:
//   GObjObjects (0x83655774: data, count) -> each UObject: Class +0x30
//   UStruct: SuperField +0x3C, Children +0x44 (the first UField); UField: Next +0x40
//   UProperty: Offset +0x60; UBoolProperty: BitMask +0x80; a property's kind is its class's name (Core.IntProperty...)
// (docs: project notes bourne-n1-feasibility / bourne-boat-collision). Names come from the game's GetPathName
// (prompts.h), cached per object.
//
// The player: the live BourneNative.BnPlayerController (as mouse_look.cpp finds it), its Pawn (the controller's
// "Pawn" property) and the pawn's "Weapon". Checked every 100 ms from UObject::ProcessEvent (script_trace.cpp), on
// the game thread.
//
//   --cheat_infinite_health   the controller's bGodMode (the engine's god mode, which GameInfo.ReduceDamage reads),
//                             and every int / float property of the pawn named *Health* (not *Max*) held at the
//                             highest value it has had: hits still land, health never goes down
//   --cheat_infinite_ammo     every int property of the weapon named *Ammo* or *Clip* (not *Max*) held at the
//                             highest value it has had, per weapon
//   --cheat_probe             development: logs the controller's, pawn's and weapon's properties (name, kind,
//                             offset) once each, then every change of their numbers, so the right ones can be found
//
// Achievements: with any cheat on, the runtime's achievement list is emptied once the launcher's copy is written
// (achievement_list.cpp calls BlockAchievements), so an achievement the game awards is ignored ("unknown
// achievement"). Ones already earned stay earned. Off again at the next start without cheats.

#include "generated/default/tbc_pch.h"

#include "cheats.h"

#include <cctype>
#include <chrono>
#include <cstdint>
#include <initializer_list>
#include <cstring>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include <rex/cvar.h>
#include <rex/logging.h>
#include <rex/runtime.h>
#include <rex/system/achievement_manager.h>
#include <rex/system/xmemory.h>

#include "prompts.h"

REXCVAR_DEFINE_BOOL(cheat_infinite_health, false, "Cheats",
                    "Infinite health: god mode, and Bourne's health never goes down (achievements can't be earned)");
REXCVAR_DEFINE_BOOL(cheat_infinite_ammo, false, "Cheats",
                    "Infinite ammo: the weapon's ammo never goes down (achievements can't be earned)");
REXCVAR_DEFINE_BOOL(cheat_probe, false, "Debug",
                    "Development: log the player's controller, pawn and weapon properties and their changes");

namespace tbc::cheats {
namespace {

constexpr uint32_t kObjects = 0x83655774;  // GObjObjects {data, count, max}
constexpr uint32_t kClass = 0x30, kSuper = 0x3C, kNext = 0x40, kChildren = 0x44, kOffset = 0x60, kBitMask = 0x80;

uint32_t Load32(const uint8_t* base, uint32_t a) {
  return uint32_t(base[a]) << 24 | uint32_t(base[a + 1]) << 16 | uint32_t(base[a + 2]) << 8 | base[a + 3];
}
void Store32(uint8_t* base, uint32_t a, uint32_t v) {
  base[a] = uint8_t(v >> 24), base[a + 1] = uint8_t(v >> 16), base[a + 2] = uint8_t(v >> 8), base[a + 3] = uint8_t(v);
}
float AsFloat(uint32_t v) {
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}

bool Readable(uint32_t addr) {
  static std::unordered_map<uint32_t, bool> pages;
  const uint32_t page = addr >> 12;
  if (const auto it = pages.find(page); it != pages.end()) return it->second;
  bool ok = false;
  auto* runtime = rex::Runtime::instance();
  if (runtime && runtime->memory()) {
    if (auto* heap = runtime->memory()->LookupHeap(addr)) {
      uint32_t protect = 0;
      ok = heap->QueryProtect(addr, &protect) && (protect & rex::memory::kMemoryProtectRead);
    }
  }
  pages.emplace(page, ok);
  return ok;
}
bool IsObject(uint32_t a) {
  return a >= 0x40000000 && a < 0xE0000000 && (a & 3) == 0 && Readable(a) && Readable(a + 0x100);
}

enum class Kind { kInt, kFloat, kBool, kByte, kObject, kOther };
struct Prop {
  std::string name, type;  // "Health", "IntProperty"
  Kind kind = Kind::kOther;
  uint32_t offset = 0, mask = 0;
  std::string owner;  // the class that declares it
};

std::unordered_map<uint32_t, std::string> g_names;  // object -> path name
const std::string& PathName(const PPCContext& ctx, uint8_t* base, uint32_t object) {
  auto it = g_names.find(object);
  if (it == g_names.end()) it = g_names.emplace(object, tbc::prompts::ObjectPathName(ctx, base, object)).first;
  return it->second;
}
std::string Tail(const std::string& path) {
  const size_t at = path.find_last_of(".:");
  return at == std::string::npos ? path : path.substr(at + 1);
}

// Every property of a class and its supers (cached per class).
std::unordered_map<uint32_t, std::vector<Prop>> g_class_props;
const std::vector<Prop>& Props(const PPCContext& ctx, uint8_t* base, uint32_t cls) {
  if (const auto it = g_class_props.find(cls); it != g_class_props.end()) return it->second;
  std::vector<Prop> out;
  std::unordered_set<uint32_t> seen;
  for (uint32_t s = cls; IsObject(s) && seen.insert(s).second && seen.size() < 32; s = Load32(base, s + kSuper)) {
    const std::string owner = Tail(PathName(ctx, base, s));
    int guard = 0;
    for (uint32_t f = Load32(base, s + kChildren); IsObject(f) && ++guard < 2000; f = Load32(base, f + kNext)) {
      const uint32_t fc = Load32(base, f + kClass);
      if (!IsObject(fc)) break;
      const std::string type = Tail(PathName(ctx, base, fc));
      if (type.size() < 8 || type.compare(type.size() - 8, 8, "Property") != 0) continue;  // functions, states...
      Prop p;
      p.name = Tail(PathName(ctx, base, f));
      p.type = type;
      p.offset = Load32(base, f + kOffset);
      p.owner = owner;
      p.kind = type == "IntProperty" ? Kind::kInt : type == "FloatProperty" ? Kind::kFloat
             : type == "BoolProperty" ? Kind::kBool : type == "ByteProperty" ? Kind::kByte
             : type == "ObjectProperty" || type == "ClassProperty" ? Kind::kObject : Kind::kOther;
      if (p.kind == Kind::kBool) p.mask = Load32(base, f + kBitMask);
      if (p.offset < 0x10000) out.push_back(std::move(p));
    }
  }
  return g_class_props.emplace(cls, std::move(out)).first->second;
}

const Prop* Find(const PPCContext& ctx, uint8_t* base, uint32_t object, const char* name) {
  for (const Prop& p : Props(ctx, base, Load32(base, object + kClass)))
    if (p.name == name) return &p;
  return nullptr;
}

bool Contains(const std::string& text, const char* part) {
  std::string a = text, b = part;
  for (char& c : a) c = char(std::tolower(uint8_t(c)));
  for (char& c : b) c = char(std::tolower(uint8_t(c)));
  return a.find(b) != std::string::npos;
}

// The player's controller: the BnPlayerController whose Pawn is set, newest first (a checkpoint reload makes a new
// one while the old lingers until garbage collection). Looked for again when it stops being one.
struct Player {
  uint32_t controller = 0, controller_class = 0;
  std::chrono::steady_clock::time_point next_scan{};
};
Player g_player;

uint32_t PawnOf(const PPCContext& ctx, uint8_t* base, uint32_t controller) {
  const Prop* p = Find(ctx, base, controller, "Pawn");
  const uint32_t pawn = p ? Load32(base, controller + p->offset) : 0;
  return IsObject(pawn) ? pawn : 0;
}

uint32_t FindController(const PPCContext& ctx, uint8_t* base) {
  Player& pl = g_player;
  if (IsObject(pl.controller) && Load32(base, pl.controller + kClass) == pl.controller_class &&
      PawnOf(ctx, base, pl.controller))
    return pl.controller;
  const auto now = std::chrono::steady_clock::now();
  if (now < pl.next_scan) return 0;
  pl.next_scan = now + std::chrono::seconds(1);
  const uint32_t data = Load32(base, kObjects), count = Load32(base, kObjects + 4);
  if (!Readable(data) || count > 2000000) return 0;
  for (uint32_t i = count; i-- > 0;) {
    const uint32_t o = Load32(base, data + 4 * i);
    if (!IsObject(o)) continue;
    const uint32_t cls = Load32(base, o + kClass);
    if (!IsObject(cls) || PathName(ctx, base, cls) != "BourneNative.BnPlayerController") continue;
    if (PathName(ctx, base, o).find("Default__") != std::string::npos) continue;
    if (!PawnOf(ctx, base, o)) continue;
    if (o != pl.controller) REXLOG_INFO("cheats: player controller {:08X}, pawn {:08X}", o, PawnOf(ctx, base, o));
    pl.controller = o, pl.controller_class = cls;
    return o;
  }
  return 0;
}

// The highest value each held number has had: object -> offset -> value bits.
std::unordered_map<uint32_t, std::unordered_map<uint32_t, uint32_t>> g_best;
std::unordered_set<std::string> g_logged;

void LogOnce(const std::string& key, const std::string& line) {
  if (g_logged.insert(key).second) REXLOG_INFO("{}", line);
}

// Holds the matching numbers of `object` at the highest they've been. names: parts of a name to hold; never one
// with "Max" in it (the cap itself).
void Hold(const PPCContext& ctx, uint8_t* base, uint32_t object, std::initializer_list<const char*> names,
          bool ints_only, const char* what) {
  auto& best = g_best[object];
  for (const Prop& p : Props(ctx, base, Load32(base, object + kClass))) {
    if (p.kind != Kind::kInt && (ints_only || p.kind != Kind::kFloat)) continue;
    bool wanted = false;
    for (const char* n : names) wanted = wanted || Contains(p.name, n);
    if (!wanted || Contains(p.name, "Max") || Contains(p.name, "Regen") || Contains(p.name, "Rate") ||
        Contains(p.name, "Time") || Contains(p.name, "Delay"))
      continue;
    const uint32_t now = Load32(base, object + p.offset);
    auto [it, fresh] = best.emplace(p.offset, now);
    if (fresh) {
      LogOnce(std::string(what) + p.owner + p.name,
              "cheats: " + std::string(what) + ": holding " + p.owner + "." + p.name + " (" + p.type + " +" +
                  std::to_string(p.offset) + ")");
      continue;
    }
    const bool higher = p.kind == Kind::kInt ? int32_t(now) > int32_t(it->second) : AsFloat(now) > AsFloat(it->second);
    if (higher) {
      it->second = now;
    } else if (now != it->second) {
      Store32(base, object + p.offset, it->second);
    }
  }
}

void SetBool(const PPCContext& ctx, uint8_t* base, uint32_t object, const char* name, bool on) {
  const Prop* p = Find(ctx, base, object, name);
  if (!p || p->kind != Kind::kBool || !p->mask) {
    LogOnce(std::string("nobool") + name, std::string("cheats: no ") + name + " on the player controller");
    return;
  }
  const uint32_t v = Load32(base, object + p->offset);
  const uint32_t want = on ? v | p->mask : v & ~p->mask;
  if (want != v) Store32(base, object + p->offset, want);
}

// cheat_probe: the properties once per object, then their numbers' changes (at most 40 lines a second).
std::unordered_map<uint32_t, std::unordered_map<uint32_t, uint32_t>> g_probe_last;
void Probe(const PPCContext& ctx, uint8_t* base, uint32_t object, const char* what) {
  if (!IsObject(object)) return;
  const std::string cls = PathName(ctx, base, Load32(base, object + kClass));
  const auto& props = Props(ctx, base, Load32(base, object + kClass));
  auto [last, fresh] = g_probe_last.try_emplace(object);
  if (fresh) {
    REXLOG_INFO("cheat_probe: {} {:08X} ({}): {} properties", what, object, cls, props.size());
    for (const Prop& p : props) {
      if (p.kind == Kind::kBool) {
        REXLOG_INFO("cheat_probe:   {}.{} {} +0x{:X} mask {:08X}", p.owner, p.name, p.type, p.offset, p.mask);
      } else {
        REXLOG_INFO("cheat_probe:   {}.{} {} +0x{:X}", p.owner, p.name, p.type, p.offset);
      }
    }
  }
  static int lines = 0;
  static auto second = std::chrono::steady_clock::now();
  const auto now = std::chrono::steady_clock::now();
  if (now - second > std::chrono::seconds(1)) second = now, lines = 0;
  for (const Prop& p : props) {
    if (p.kind != Kind::kInt && p.kind != Kind::kFloat && p.kind != Kind::kBool && p.kind != Kind::kByte) continue;
    const uint32_t v = Load32(base, object + p.offset);
    auto [it, first] = last->second.emplace(p.offset, v);
    if (first || it->second == v) continue;
    const uint32_t was = it->second;
    it->second = v;
    if (++lines > 40) continue;
    if (p.kind == Kind::kFloat) {
      REXLOG_INFO("cheat_probe: {} {}.{} {} -> {}", what, p.owner, p.name, AsFloat(was), AsFloat(v));
    } else if (p.kind == Kind::kBool) {
      if ((was ^ v) & p.mask) REXLOG_INFO("cheat_probe: {} {}.{} {} -> {}", what, p.owner, p.name, bool(was & p.mask),
                                          bool(v & p.mask));
    } else if (p.kind == Kind::kByte) {
      if ((was ^ v) >> 24) REXLOG_INFO("cheat_probe: {} {}.{} {} -> {}", what, p.owner, p.name, was >> 24, v >> 24);
    } else {
      REXLOG_INFO("cheat_probe: {} {}.{} {} -> {}", what, p.owner, p.name, int32_t(was), int32_t(v));
    }
  }
}

}  // namespace

bool Active() { return REXCVAR_GET(cheat_infinite_health) || REXCVAR_GET(cheat_infinite_ammo); }

void BlockAchievements(rex::system::AchievementManager& achievements) {
  if (!Active()) return;
  achievements.ReplaceAchievements({});
  REXLOG_INFO("cheats: on, so no achievements can be earned this session (ones already earned stay)");
}

void OnProcessEvent(const PPCContext& ctx, uint8_t* base) {
  const bool health = REXCVAR_GET(cheat_infinite_health), ammo = REXCVAR_GET(cheat_infinite_ammo),
             probe = REXCVAR_GET(cheat_probe);
  if (!health && !ammo && !probe) return;
  static auto next = std::chrono::steady_clock::time_point{};
  const auto now = std::chrono::steady_clock::now();
  if (now < next) return;
  next = now + std::chrono::milliseconds(probe ? 250 : 100);
  const uint32_t controller = FindController(ctx, base);
  if (!controller) return;
  const uint32_t pawn = PawnOf(ctx, base, controller);
  const Prop* weapon_prop = pawn ? Find(ctx, base, pawn, "Weapon") : nullptr;
  const uint32_t weapon = weapon_prop ? Load32(base, pawn + weapon_prop->offset) : 0;
  if (g_best.size() > 64) g_best.clear();  // weapons and pawns come and go
  if (health) {
    SetBool(ctx, base, controller, "bGodMode", true);
    if (pawn) Hold(ctx, base, pawn, {"Health"}, false, "infinite health");
  }
  if (ammo && IsObject(weapon)) Hold(ctx, base, weapon, {"Ammo", "Clip"}, true, "infinite ammo");
  if (probe) {
    if (g_probe_last.size() > 32) g_probe_last.clear();
    Probe(ctx, base, controller, "controller");
    Probe(ctx, base, pawn, "pawn");
    Probe(ctx, base, weapon, "weapon");
  }
}

}  // namespace tbc::cheats
