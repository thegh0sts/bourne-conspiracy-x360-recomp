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
//                             highest value it has had, per weapon (found: HmWeapon.AmmoClipCount +0x2B4,
//                             ReserveAmmoCount +0x2B8)
//   --cheat_bottomless_clips  only the clip (names with *Clip*): no reloads, the spare ammo still goes down
//   --cheat_one_hit_kills     every other pawn's Pawn.Health (found: IntProperty +0x2CC) set to 1 (once it's above
//                             1), so any hit kills it through the game's own damage and death
//   --cheat_infinite_adrenaline  BnPlayerPawn.CurrentOverdrive (the meter takedowns spend) held at MaximumOverdrive
//   --cheat_infinite_instinct    the controller's bBourneInstinctEnabled kept on (Instinct's radar spends the
//                             adrenaline meter: Infinite adrenaline keeps it going)
// (Found in the user's English runs, 24 Dec: HmPawn.HealthRemainder +0x480, Pawn.Health +0x2CC,
// BnPlayerPawn.CurrentOverdrive +0x5FC / MaximumOverdrive +0x5E4, BnPlayerController.bBourneInstinctEnabled.)
//   --cheat_probe             development: logs the controller's, pawn's and weapon's properties (name, kind,
//                             offset) once each, then every change of their numbers, so the right ones can be found
//
// Achievements: with any cheat on, the runtime's achievement list is emptied once the launcher's copy is written
// (achievement_list.cpp calls BlockAchievements), so an achievement the game awards is ignored ("unknown
// achievement"). Ones already earned stay earned. Off again at the next start without cheats.

#include "generated/default/tbc_pch.h"

#include "cheats.h"

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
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
REXCVAR_DEFINE_BOOL(cheat_bottomless_clips, false, "Cheats",
                    "Bottomless clips: no reloads, the spare ammo still goes down (achievements can't be earned)");
REXCVAR_DEFINE_BOOL(cheat_one_hit_kills, false, "Cheats",
                    "One-hit kills: any hit takes an enemy down (achievements can't be earned)");
REXCVAR_DEFINE_BOOL(cheat_infinite_adrenaline, false, "Cheats",
                    "Infinite adrenaline: the takedown meter stays full (achievements can't be earned)");
REXCVAR_DEFINE_BOOL(cheat_infinite_instinct, false, "Cheats",
                    "Unlimited Bourne Instinct (achievements can't be earned)");
REXCVAR_DEFINE_BOOL(cheat_auto_qte, false, "Cheats",
                    "Auto-complete quick-time events: the button a prompt asks for is pressed for you "
                    "(achievements can't be earned)");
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
          bool ints_only, const char* what, bool lowest = false) {
  auto& best = g_best[lowest ? object ^ 1 : object];
  for (const Prop& p : Props(ctx, base, Load32(base, object + kClass))) {
    if (p.kind != Kind::kInt && (ints_only || p.kind != Kind::kFloat)) continue;
    bool wanted = false;
    for (const char* n : names) wanted = wanted || Contains(p.name, n);
    if (!wanted || Contains(p.name, "Max") || Contains(p.name, "Regen") || Contains(p.name, "Rate") ||
        (!lowest && (Contains(p.name, "Time") || Contains(p.name, "Delay") || Contains(p.name, "Cooldown") ||
                     Contains(p.name, "Recharge"))))
      continue;
    const uint32_t now = Load32(base, object + p.offset);
    // Its cap, when the class has one (MaxAdrenaline / AdrenalineMax...): held there from the start, not only once it
    // has been reached (user, 24 Dec: the meter had to be filled first).
    if (!lowest) {
      const Prop* cap = nullptr;
      for (const Prop& q : Props(ctx, base, Load32(base, object + kClass))) {
        if (q.kind != p.kind || !Contains(q.name, "Max")) continue;
        std::string bare = q.name;
        for (const char* m : {"Max", "max", "MAX"})
          if (const size_t at = bare.find(m); at != std::string::npos) bare.erase(at, 3);
        if (bare == p.name) cap = &q;
      }
      if (cap) {
        const uint32_t top = Load32(base, object + cap->offset);
        const bool sane = p.kind == Kind::kInt ? int32_t(top) > 0 : AsFloat(top) > 0.0f && AsFloat(top) < 1e7f;
        if (sane) {
          LogOnce(std::string(what) + "cap" + p.owner + p.name,
                  "cheats: " + std::string(what) + ": " + p.owner + "." + p.name + " held at its cap " + cap->name);
          best[p.offset] = top;
          if (now != top) Store32(base, object + p.offset, top);
          continue;
        }
      }
    }
    auto [it, fresh] = best.emplace(p.offset, now);
    if (fresh) {
      LogOnce(std::string(what) + p.owner + p.name,
              "cheats: " + std::string(what) + ": holding " + p.owner + "." + p.name + " (" + p.type + " +" +
                  std::to_string(p.offset) + ")");
      continue;
    }
    bool higher = p.kind == Kind::kInt ? int32_t(now) > int32_t(it->second) : AsFloat(now) > AsFloat(it->second);
    if (lowest) higher = now != it->second && !higher;  // keep the lowest: a cooldown at its shortest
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

// One-hit kills: the pawns in the world (rescanned every 2 s; a class's "is a Pawn" cached), each other one's Health
// set to 1 while it's above 1. The player's (and whatever the player controls) is left alone.
std::unordered_map<uint32_t, bool> g_is_pawn;  // class -> derives from Engine.Pawn
std::vector<uint32_t> g_pawns;
auto g_pawn_scan = std::chrono::steady_clock::time_point{};
bool IsPawnClass(const PPCContext& ctx, uint8_t* base, uint32_t cls) {
  if (const auto it = g_is_pawn.find(cls); it != g_is_pawn.end()) return it->second;
  bool pawn = false;
  int guard = 0;
  for (uint32_t s = cls; IsObject(s) && ++guard < 32; s = Load32(base, s + kSuper)) {
    if (PathName(ctx, base, s) == "Engine.Pawn") {
      pawn = true;
      break;
    }
  }
  g_is_pawn.emplace(cls, pawn);
  return pawn;
}
void OneHitKills(const PPCContext& ctx, uint8_t* base, uint32_t player_pawn) {
  const auto now = std::chrono::steady_clock::now();
  if (now >= g_pawn_scan) {
    g_pawn_scan = now + std::chrono::seconds(2);
    g_pawns.clear();
    const uint32_t data = Load32(base, kObjects), count = Load32(base, kObjects + 4);
    if (!Readable(data) || count > 2000000) return;
    for (uint32_t i = 0; i < count; ++i) {
      const uint32_t o = Load32(base, data + 4 * i);
      if (!IsObject(o)) continue;
      const uint32_t cls = Load32(base, o + kClass);
      if (IsObject(cls) && IsPawnClass(ctx, base, cls) && PathName(ctx, base, o).find("Default__") == std::string::npos)
        g_pawns.push_back(o);
    }
  }
  int set = 0;
  for (const uint32_t pawn : g_pawns) {
    if (pawn == player_pawn || !IsObject(pawn)) continue;
    const Prop* health = Find(ctx, base, pawn, "Health");
    if (!health || health->kind != Kind::kInt) continue;
    const int32_t h = int32_t(Load32(base, pawn + health->offset));
    // Boss fights are scripted on the boss's health (mission 1's broke with it held at 1: 25 Dec): bosses are left
    // alone. Each pawn class is logged once, to find the ones that need skipping.
    const std::string& cls = PathName(ctx, base, Load32(base, pawn + kClass));
    const bool boss = Contains(cls, "Boss") || Contains(PathName(ctx, base, pawn), "Boss");
    LogOnce("onehitclass" + cls, "cheats: one-hit kills: pawn class " + cls + " (" + Tail(PathName(ctx, base, pawn)) +
                                     ", health " + std::to_string(h) + ")" + (boss ? ": a boss, left alone" : ""));
    if (boss) continue;
    if (h > 1) Store32(base, pawn + health->offset, 1), ++set;
  }
  if (set) LogOnce("onehit", "cheats: one-hit kills: other pawns' Pawn.Health set to 1 (" + std::to_string(set) +
                                 " now, of " + std::to_string(g_pawns.size()) + " pawns)");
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

bool Active() {
  return REXCVAR_GET(cheat_infinite_health) || REXCVAR_GET(cheat_infinite_ammo) || REXCVAR_GET(cheat_bottomless_clips) ||
         REXCVAR_GET(cheat_one_hit_kills) || REXCVAR_GET(cheat_infinite_adrenaline) ||
         REXCVAR_GET(cheat_infinite_instinct) || REXCVAR_GET(cheat_auto_qte);
}

bool AutoQte() { return REXCVAR_GET(cheat_auto_qte); }
bool Probing() { return REXCVAR_GET(cheat_probe); }

// A ByteProperty's enum (+0x80) and its value names (UEnum +0x44: TArray of FNames, each index << 14 | number; the
// name table at 0x836556E0, an entry's UTF-16 text at +0x10), each name turned into the face button it names.
uint16_t ButtonOfName(std::string name) {
  for (char& c : name) c = char(std::toupper(uint8_t(c)));
  if (Contains(name, "TRIANGLE")) return 0x8000;
  if (Contains(name, "SQUARE")) return 0x4000;
  if (Contains(name, "CIRCLE")) return 0x2000;
  if (Contains(name, "CROSS")) return 0x1000;
  const size_t at = name.find_last_of('_');
  const std::string last = at == std::string::npos ? name : name.substr(at + 1);
  const std::string tail = last.size() >= 1 ? last.substr(last.size() - 1) : "";
  if (last == "Y" || last == "BUTTONY" || (last.size() <= 7 && tail == "Y" && Contains(last, "BUTTON"))) return 0x8000;
  if (last == "X" || last == "BUTTONX" || (last.size() <= 7 && tail == "X" && Contains(last, "BUTTON"))) return 0x4000;
  if (last == "B" || last == "BUTTONB" || (last.size() <= 7 && tail == "B" && Contains(last, "BUTTON"))) return 0x2000;
  if (last == "A" || last == "BUTTONA" || (last.size() <= 7 && tail == "A" && Contains(last, "BUTTON"))) return 0x1000;
  return 0;
}

std::string FNameText(uint8_t* base, uint32_t fname) {
  constexpr uint32_t kNames = 0x836556E0;  // FName::Names {data, count}
  const uint32_t index = fname >> 14, data = Load32(base, kNames), count = Load32(base, kNames + 4);
  if (!Readable(data) || index >= count) return {};
  const uint32_t entry = Load32(base, data + 4 * index);
  // Entries are packed 2-byte aligned (not every one is 4-aligned like an object).
  if (entry < 0x40000000 || entry >= 0xE0000000 || (entry & 1) || !Readable(entry) || !Readable(entry + 0x90)) return {};
  std::string out;
  for (uint32_t a = entry + 0x10; out.size() < 64; a += 2) {
    const uint16_t c = uint16_t(base[a] << 8 | base[a + 1]);
    if (!c) break;
    out += c < 0x80 ? char(c) : '?';
  }
  return out;
}

// The first ByteProperty of a class (and its supers) that names a button: by its name (*Button*), or by its enum
// (kInputKey_None, kInputKey_A, ...; SeqAct_BnQuickAction's has no "Button" in its name: 24 Dec).
ButtonField ButtonFieldOf(const PPCContext& ctx, uint8_t* base, uint32_t cls) {
  static std::unordered_map<uint32_t, ButtonField> cache;
  if (const auto it = cache.find(cls); it != cache.end()) return it->second;
  ButtonField field;
  std::string all;  // every byte property seen, for the log when none fits
  std::unordered_set<uint32_t> seen;
  for (uint32_t s = cls; IsObject(s) && seen.insert(s).second && seen.size() < 32 && !field.ok;
       s = Load32(base, s + kSuper)) {
    int guard = 0;
    for (uint32_t f = Load32(base, s + kChildren); IsObject(f) && ++guard < 2000 && !field.ok;
         f = Load32(base, f + kNext)) {
      const uint32_t fc = Load32(base, f + kClass);
      if (!IsObject(fc) || Tail(PathName(ctx, base, fc)) != "ByteProperty") continue;
      const std::string name = Tail(PathName(ctx, base, f));
      const uint32_t uenum = Load32(base, f + kBitMask);  // UByteProperty::Enum
      std::vector<std::string> values;
      if (IsObject(uenum)) {
        const uint32_t names = Load32(base, uenum + 0x44), count = std::min<uint32_t>(Load32(base, uenum + 0x48), 16);
        for (uint32_t i = 0; i < count && Readable(names); ++i) values.push_back(FNameText(base, Load32(base, names + 4 * i)));
      }
      char at[16];
      std::snprintf(at, sizeof(at), " +0x%X", Load32(base, f + kOffset));
      all += (all.empty() ? "" : ", ") + name + at +
             (values.empty() ? "" : " (" + values.front() + "...)");
      const bool keys = !values.empty() && (Contains(values.front(), "InputKey") || Contains(values.front(), "Button"));
      if (!Contains(name, "Button") && !keys) continue;
      field.name = name;
      field.offset = Load32(base, f + kOffset);
      std::string list;
      for (size_t i = 0; i < values.size(); ++i) {
        field.masks[i] = ButtonOfName(values[i]);
        list += (i ? ", " : "") + values[i];
      }
      field.ok = !values.empty();
      REXLOG_INFO("cheats: auto QTE: {} reads {} (+0x{:X}), values {}", Tail(PathName(ctx, base, cls)), field.name,
                  field.offset, list);
    }
  }
  if (!field.ok) {
    REXLOG_INFO("cheats: auto QTE: no button setting found on {}; its byte properties: {}", PathName(ctx, base, cls),
                all.empty() ? "none" : all);
    std::string props;
    for (const Prop& p : Props(ctx, base, cls)) {
      char at[16];
      std::snprintf(at, sizeof(at), " +0x%X", p.offset);
      props += (props.empty() ? "" : ", ") + p.owner + "." + p.name + " " + p.type + at;
    }
    REXLOG_INFO("cheats: auto QTE: {} properties: {}", Tail(PathName(ctx, base, cls)), props);
  }
  cache.emplace(cls, field);
  return field;
}

// Every ByteProperty of a class whose enum is the game's input keys (kInputKey_None, _A, _B, _X, _Y, _RT, _LT, _RS,
// _MAX), with each value's face button. A QTE's key is random unless its RandomKeyOverride is set, so the one it
// picked is looked for on the action, the controller and the pawn (qte.cpp).
const std::vector<KeyField>& KeyFieldsOf(const PPCContext& ctx, uint8_t* base, uint32_t cls) {
  static std::unordered_map<uint32_t, std::vector<KeyField>> cache;
  if (const auto it = cache.find(cls); it != cache.end()) return it->second;
  std::vector<KeyField> out;
  std::unordered_set<uint32_t> seen;
  for (uint32_t s = cls; IsObject(s) && seen.insert(s).second && seen.size() < 32; s = Load32(base, s + kSuper)) {
    int guard = 0;
    for (uint32_t f = Load32(base, s + kChildren); IsObject(f) && ++guard < 4000; f = Load32(base, f + kNext)) {
      const uint32_t fc = Load32(base, f + kClass);
      if (!IsObject(fc) || Tail(PathName(ctx, base, fc)) != "ByteProperty") continue;
      const uint32_t uenum = Load32(base, f + kBitMask);
      if (!IsObject(uenum)) continue;
      const uint32_t names = Load32(base, uenum + 0x44), count = std::min<uint32_t>(Load32(base, uenum + 0x48), 16);
      if (!count || !Readable(names) || !Contains(FNameText(base, Load32(base, names)), "InputKey")) continue;
      KeyField k;
      k.owner = Tail(PathName(ctx, base, s));
      k.name = Tail(PathName(ctx, base, f));
      k.offset = Load32(base, f + kOffset);
      k.count = count;
      for (uint32_t i = 0; i < count; ++i) k.masks[i] = ButtonOfName(FNameText(base, Load32(base, names + 4 * i)));
      out.push_back(std::move(k));
    }
  }
  std::string list;
  for (const KeyField& k : out) list += (list.empty() ? "" : ", ") + k.owner + "." + k.name;
  REXLOG_INFO("cheats: auto QTE: key settings on {}: {}", PathName(ctx, base, cls), list.empty() ? "none" : list);
  return cache.emplace(cls, std::move(out)).first->second;
}

// Auto QTE, development: the 4-byte values of an object's properties, and later the ones that changed (with their
// names, kinds and, for a name, its text), to find where a QTE's random key is kept (24 Dec).
void DiffObject(const PPCContext& ctx, uint8_t* base, uint32_t obj, const char* what,
                std::unordered_map<uint32_t, uint32_t>& last, bool snapshot) {
  if (!IsObject(obj) || !IsObject(Load32(base, obj + kClass))) return;
  int lines = 0;
  for (const Prop& p : Props(ctx, base, Load32(base, obj + kClass))) {
    if (p.offset > 0x4000) continue;
    const uint32_t v = Load32(base, obj + p.offset);
    if (snapshot) {
      last[p.offset] = v;
      continue;
    }
    const auto it = last.find(p.offset);
    if (it == last.end() || it->second == v) continue;
    if (p.kind == Kind::kBool && !((it->second ^ v) & p.mask)) continue;
    if (p.kind == Kind::kByte && !((it->second ^ v) >> 24)) continue;
    std::string now;
    if (p.kind == Kind::kFloat) now = std::to_string(AsFloat(it->second)) + " -> " + std::to_string(AsFloat(v));
    else if (p.kind == Kind::kByte) now = std::to_string(it->second >> 24) + " -> " + std::to_string(v >> 24);
    else if (p.type == "NameProperty") now = FNameText(base, it->second) + " -> " + FNameText(base, v);
    else if (p.kind == Kind::kBool) now = std::string((it->second & p.mask) ? "1" : "0") + " -> " + ((v & p.mask) ? "1" : "0");
    else now = std::to_string(int32_t(it->second)) + " -> " + std::to_string(int32_t(v));
    if (++lines <= 60) REXLOG_INFO("cheats: auto QTE probe: {} {}.{} ({} +0x{:X}) {}", what, p.owner, p.name, p.type,
                                   p.offset, now);
    it->second = v;
  }
}

void DumpObject(const PPCContext& ctx, uint8_t* base, uint32_t obj, const char* what) {
  if (!IsObject(obj) || !IsObject(Load32(base, obj + kClass))) return;
  std::string line;
  for (const Prop& p : Props(ctx, base, Load32(base, obj + kClass))) {
    if (p.offset > 0x4000 || p.owner == "Object" || p.owner == "SequenceObject") continue;
    const uint32_t v = Load32(base, obj + p.offset);
    std::string text;
    if (p.kind == Kind::kInt) text = std::to_string(int32_t(v));
    else if (p.kind == Kind::kByte) text = std::to_string(v >> 24);
    else if (p.kind == Kind::kFloat) text = std::to_string(AsFloat(v));
    else if (p.kind == Kind::kBool) text = (v & p.mask) ? "1" : "0";
    else if (p.type == "NameProperty") text = FNameText(base, v);
    else continue;
    line += (line.empty() ? "" : ", ") + p.owner + "." + p.name + "=" + text;
  }
  REXLOG_INFO("cheats: auto QTE probe: {} {:08X}: {}", what, obj, line);
}

void LogButtonMaterials(const PPCContext& ctx, uint8_t* base, const char* when) {
  // Development: every material instance with a ButtonIndex scalar (the QTE screen's way of drawing its button), and
  // the UI scenes open, to find a multi-takedown's button (25 Dec).
  const uint32_t data = Load32(base, kObjects), count = Load32(base, kObjects + 4);
  if (!Readable(data) || count > 2000000) return;
  std::string scenes;
  int found = 0;
  for (uint32_t i = 0; i < count; ++i) {
    const uint32_t o = Load32(base, data + 4 * i);
    if (!IsObject(o)) continue;
    const uint32_t cls = Load32(base, o + kClass);
    if (!IsObject(cls)) continue;
    const std::string cls_name = Tail(PathName(ctx, base, cls));
    if (cls_name == "UIScene" || cls_name.ends_with("Scene")) {
      const std::string& path = PathName(ctx, base, o);
      if (path.starts_with("Transient.") && scenes.size() < 600) scenes += (scenes.empty() ? "" : ", ") + Tail(path);
      continue;
    }
    if (!cls_name.starts_with("MaterialInstance")) continue;
    const Prop* p = Find(ctx, base, o, "ScalarParameterValues");
    if (!p || p->type != "ArrayProperty") continue;
    const uint32_t values = Load32(base, o + p->offset), n = Load32(base, o + p->offset + 4);
    if (!n || n > 64 || !Readable(values) || !Readable(values + 24 * n)) continue;
    for (uint32_t k = 0; k < n; ++k) {
      if (FNameText(base, Load32(base, values + 24 * k)) != "ButtonIndex") continue;
      if (++found <= 20)
        REXLOG_INFO("cheats: auto QTE probe: {}: {} ButtonIndex {}", when, PathName(ctx, base, o),
                    AsFloat(Load32(base, values + 24 * k + 4)));
      break;
    }
  }
  REXLOG_INFO("cheats: auto QTE probe: {}: {} button materials; scenes open: {}", when, found, scenes);
}

float QteButtonIndex(const PPCContext& ctx, uint8_t* base, uint32_t scene) {
  // The QTE screen's QuickActionButton image draws a material instance (ButtonPresses1_M) whose ButtonIndex scalar
  // picks the button (24 Dec). ScalarParameterValues elements: name, value, a 16-byte GUID (24 bytes).
  if (!IsObject(scene)) return -1.f;
  const uint32_t data = Load32(base, kObjects), count = Load32(base, kObjects + 4);
  if (!Readable(data) || count > 2000000) return -1.f;
  for (uint32_t i = 0; i < count; ++i) {
    const uint32_t o = Load32(base, data + 4 * i);
    if (!IsObject(o) || Load32(base, o + 0x28) == 0) continue;
    bool inside = false;
    uint32_t outer = Load32(base, o + 0x28);
    for (int depth = 0; !inside && depth < 4 && IsObject(outer); ++depth, outer = Load32(base, outer + 0x28))
      inside = outer == scene;
    if (!inside || !IsObject(Load32(base, o + kClass))) continue;
    const std::string& path = PathName(ctx, base, o);
    if (path.find(":QuickActionButton.") == std::string::npos ||
        Tail(PathName(ctx, base, Load32(base, o + kClass))) != "UITexture")
      continue;
    const uint32_t material = ObjectProp(ctx, base, o, "ImageTexture");
    if (!material) return -1.f;
    const Prop* p = Find(ctx, base, material, "ScalarParameterValues");
    if (!p || p->type != "ArrayProperty") return -1.f;
    const uint32_t values = Load32(base, material + p->offset), n = Load32(base, material + p->offset + 4);
    if (n > 64 || !Readable(values) || !Readable(values + 24 * n)) return -1.f;
    for (uint32_t k = 0; k < n; ++k)
      if (FNameText(base, Load32(base, values + 24 * k)) == "ButtonIndex") return AsFloat(Load32(base, values + 24 * k + 4));
    return -1.f;
  }
  return -1.f;
}

void DumpTree(const PPCContext& ctx, uint8_t* base, uint32_t root, const char* what) {
  if (!IsObject(root)) return;
  const uint32_t data = Load32(base, kObjects), count = Load32(base, kObjects + 4);
  if (!Readable(data) || count > 2000000) return;
  int logged = 0;
  for (uint32_t i = 0; i < count && logged < 80; ++i) {
    const uint32_t o = Load32(base, data + 4 * i);
    if (!IsObject(o)) continue;
    bool inside = o == root;
    uint32_t outer = Load32(base, o + 0x28);
    for (int depth = 0; !inside && depth < 6 && IsObject(outer); ++depth, outer = Load32(base, outer + 0x28))
      inside = outer == root;
    if (!inside || !IsObject(Load32(base, o + kClass))) continue;
    const std::string& path = PathName(ctx, base, o);
    if (path.find("SceneContextMenu") != std::string::npos || path.find("UIState") != std::string::npos ||
        path.find("UISequence") != std::string::npos || path.find("UIEvent") != std::string::npos ||
        path.find("Event_") != std::string::npos || path.find("StateEvent") != std::string::npos)
      continue;
    ++logged;
    std::string line;
    for (const Prop& p : Props(ctx, base, Load32(base, o + kClass))) {
      if (p.offset > 0x4000 || p.owner == "Object") continue;
      const uint32_t v = Load32(base, o + p.offset);
      std::string text;
      if (p.kind == Kind::kInt) { if (v) text = std::to_string(int32_t(v)); }
      else if (p.kind == Kind::kByte) { if (v >> 24) text = std::to_string(v >> 24); }
      else if (p.kind == Kind::kFloat) { if (v) text = std::to_string(AsFloat(v)); }
      else if (p.kind == Kind::kBool) { if (v & p.mask) text = "1"; }
      else if (p.kind == Kind::kObject) {
        if (IsObject(v) && v != root) text = Tail(PathName(ctx, base, v)) + "<" + Tail(PathName(ctx, base, Load32(base, v + kClass))) + ">";
      } else if (p.type == "NameProperty") { if (v) text = FNameText(base, v); }
      else if (p.type == "StrProperty") {
        const uint32_t chars = Load32(base, o + p.offset + 4);
        if (Readable(v) && chars > 0 && chars < 200) {
          for (uint32_t k = 0; k + 1 < chars; ++k) {
            const uint16_t ch = uint16_t(base[v + 2 * k] << 8 | base[v + 2 * k + 1]);
            text += ch >= 0x20 && ch < 0x7F ? char(ch) : '?';
          }
          text = "\"" + text + "\"";
        }
      }
      if (!text.empty()) line += (line.empty() ? "" : ", ") + p.name + "=" + text;
    }
    REXLOG_INFO("cheats: auto QTE probe: {} {}<{}>: {}", what, PathName(ctx, base, o),
                Tail(PathName(ctx, base, Load32(base, o + kClass))), line);
  }
}

uint32_t ObjectProp(const PPCContext& ctx, uint8_t* base, uint32_t obj, const char* name) {
  if (!IsObject(obj)) return 0;
  const Prop* p = Find(ctx, base, obj, name);
  const uint32_t v = p && p->kind == Kind::kObject ? Load32(base, obj + p->offset) : 0;
  return IsObject(v) ? v : 0;
}

uint32_t PlayerController() { return IsObject(g_player.controller) ? g_player.controller : 0; }
uint32_t PlayerPawn(const PPCContext& ctx, uint8_t* base) {
  return IsObject(g_player.controller) ? PawnOf(ctx, base, g_player.controller) : 0;
}

void BlockAchievements(rex::system::AchievementManager& achievements) {
  if (!Active()) return;
  achievements.ReplaceAchievements({});
  REXLOG_INFO("cheats: on, so no achievements can be earned this session (ones already earned stay)");
}

void OnProcessEvent(const PPCContext& ctx, uint8_t* base) {
  const bool health = REXCVAR_GET(cheat_infinite_health), ammo = REXCVAR_GET(cheat_infinite_ammo),
             clips = REXCVAR_GET(cheat_bottomless_clips), one_hit = REXCVAR_GET(cheat_one_hit_kills),
             adrenaline = REXCVAR_GET(cheat_infinite_adrenaline), instinct = REXCVAR_GET(cheat_infinite_instinct),
             probe = REXCVAR_GET(cheat_probe);
  if (!Active() && !probe) return;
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
  if (ammo && IsObject(weapon)) {
    Hold(ctx, base, weapon, {"Ammo", "Clip"}, true, "infinite ammo");
  } else if (clips && IsObject(weapon)) {
    Hold(ctx, base, weapon, {"Clip"}, true, "bottomless clips");
  }
  // The pawn's components that run fights (BnPlayerFightingComponent: its Outer is the pawn): the takedown meter may
  // be kept there.
  std::vector<uint32_t> holders = {pawn, controller};
  if (IsObject(pawn) && (adrenaline || instinct || probe)) {
    for (const Prop& p : Props(ctx, base, Load32(base, pawn + kClass))) {
      if (p.kind != Kind::kObject) continue;
      const uint32_t o = Load32(base, pawn + p.offset);
      if (!IsObject(o) || !IsObject(Load32(base, o + kClass))) continue;
      const std::string& cls = PathName(ctx, base, Load32(base, o + kClass));
      if ((Contains(cls, "Fight") || Contains(cls, "Adrenaline") || Contains(cls, "Instinct")) &&
          std::find(holders.begin(), holders.end(), o) == holders.end())
        holders.push_back(o);
    }
  }
  for (const uint32_t who : holders) {
    if (!IsObject(who)) continue;
    if (adrenaline && who != pawn) Hold(ctx, base, who, {"Adrenaline"}, false, "infinite adrenaline");
  }
  // The adrenaline meter is BnPlayerPawn.CurrentOverdrive (float +0x5FC), its top MaximumOverdrive (+0x5E4; 90 in the
  // first level): a takedown spends 30 (found with --cheat_probe, 24 Dec). Kept at the top.
  if (adrenaline && IsObject(pawn)) {
    const Prop* now = Find(ctx, base, pawn, "CurrentOverdrive");
    const Prop* top = Find(ctx, base, pawn, "MaximumOverdrive");
    if (now && top && now->kind == Kind::kFloat && top->kind == Kind::kFloat) {
      const uint32_t full = Load32(base, pawn + top->offset);
      if (AsFloat(full) > 0.0f && AsFloat(full) < 1e6f && Load32(base, pawn + now->offset) != full) {
        Store32(base, pawn + now->offset, full);
        LogOnce("overdrive", "cheats: infinite adrenaline: BnPlayerPawn.CurrentOverdrive held at MaximumOverdrive (" +
                                 std::to_string(AsFloat(full)) + ")");
      }
    } else {
      Hold(ctx, base, pawn, {"Adrenaline"}, false, "infinite adrenaline");
    }
  }
  // Bourne Instinct: the controller's bBourneInstinctEnabled (+0x5E0), which levels switch off at times, kept on.
  // Using it drains the adrenaline meter (InstinctRadarOverdriveDrainTimer), which Infinite adrenaline covers.
  if (instinct) SetBool(ctx, base, controller, "bBourneInstinctEnabled", true);
  if (one_hit) OneHitKills(ctx, base, pawn);
  if (probe) {
    if (g_probe_last.size() > 32) g_probe_last.clear();
    Probe(ctx, base, controller, "controller");
    Probe(ctx, base, pawn, "pawn");
    Probe(ctx, base, weapon, "weapon");
    for (size_t i = 2; i < holders.size(); ++i) Probe(ctx, base, holders[i], "component");
  }
}

}  // namespace tbc::cheats
