// tbc - the game's UnrealScript events, by name (development tool, and the base for detecting
// what's on screen: QTEs, fights, menus).
//
// UObject::ProcessEvent (sub_828B8750) is how the engine runs a script function from C++:
// every event (Touch, Timer, BeginState, the input events, Kismet actions, ...) goes through
// it. r3 = the object, r4 = the UFunction, r5 = its parameters, r6 = the return value. Found
// as the one function with a runtime-sized stack frame (alloca of UFunction +72,
// PropertiesSize) that 1,143 vtables share: ProcessEvent is virtual and nearly every class
// inherits it. Its body matches UE3's: the function flags (+128) and probe-mask checks, the
// remote-call path (vtable +252), ++ScriptEntryTag (0x835CC908), then an FFrame on the
// alloca'd locals, the parameters copied in (ParmsSize, +142) and the rest zeroed.
//
//   --script_trace=true            log each script function the first time it runs, with the
//                                  object it ran on, numbered in order: do something in the
//                                  game (a QTE) and the functions first seen then are its own
//   --script_trace_filter=Qte|Quick   also log every call of functions whose name contains one
//                                  of these (case-sensitive), at most 50 lines a second
//   --script_trace_kismet=true     log every call of a Kismet handler (a script event named On...,
//                                  which a level's Kismet calls on its target: OnToggle,
//                                  OnBnAiMoveToActor, ...) with the target's and the Kismet
//                                  action's names. Those names are the same every run, so a run
//                                  at 60 fps and one above it can be compared line by line.
//   --script_trace_dump=OnBnQuickAction   for functions whose name contains one of these, also
//                                  log the parameters (UFunction +142 = ParmsSize) and, when the
//                                  first parameter is an object (Kismet handlers get their
//                                  action: OnX(SeqAct_X Action)), its name and first 0x200 bytes
//   --kismet_skip=Support_Ship_Wave_2.SeqAct_Toggle_0   (testing) don't run Kismet handler calls whose
//                                  Kismet action's path contains one of these (separated by |): each
//                                  skip is logged. For the boat fight's stuck enemy (7 Dec): wave 2
//                                  switches BlockingVolume_4924 before the jumps and again 7.7 s later
//                                  on a fixed timer; skipping the second switch shows whether a jumper
//                                  still on the support ship then is shut in by it.
//   --kismet_delay=Support_Ship_Wave_2.SeqAct_Toggle_0@10   (testing) run Kismet handler calls whose
//                                  action's path contains PART (before the @) SECONDS later instead of
//                                  at once (several separated by |): kept with their parameters and run
//                                  from a later ProcessEvent call. For the boat fight (8 Dec): the wall
//                                  BlockingVolume_4924 then switches back later, giving late jumpers
//                                  more time to cross. Logged "kismet_delay: ...".
//   --kismet_watch=Support_Ship_Wave_2   (testing) for 60 s after a Kismet action whose path contains
//                                  this tells a controller to play an animation (OnPlayAnimation), log
//                                  its pawn's position once a second ("kismet_watch: ..."), to see
//                                  where an enemy stops. The position's offset in the pawn isn't
//                                  known: it's found as the FVector before Rotation, DrawScale and
//                                  DrawScale3D (four 1.0 floats after six words), and logged with it.
//   --native_map                   (testing) once 20 script functions have been seen, walk their
//                                  classes' fields through Unreal's object system and log every native
//                                  function's path and C++ address ("native_map: ..."), to name engine
//                                  functions in the generated code (the build has no native name
//                                  tables; collision work for the boat fight, 9 Dec).
//   --kismet_watch_rate=10         (testing) samples a second for --kismet_watch (1-60; default 1).
//                                  Each sample also logs the pawn's Rotation (the three ints after
//                                  Location; yaw in degrees) and its speed since the last sample, to
//                                  see how a scripted move turns and runs (boat fight, 9 Dec).

#include "generated/default/tbc_pch.h"

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

#include <rex/cvar.h>
#include <rex/logging.h>

#include "input_mode.h"
#include "cheats.h"
#include "prompts.h"
#include "qte.h"
#include "scripted_moves.h"

REXCVAR_DEFINE_BOOL(script_trace, false, "Debug",
                    "Log each UnrealScript event the first time it runs (ProcessEvent); "
                    "development only");
REXCVAR_DEFINE_STRING(script_trace_filter, "", "Debug",
                      "Also log every call of script events whose name contains one of these "
                      "(separated by |); development only");

REXCVAR_DEFINE_BOOL(script_trace_kismet, false, "Debug",
                    "Log every Kismet handler call (script events named On...) with its target "
                    "and Kismet action by name; development only");

REXCVAR_DEFINE_STRING(script_trace_dump, "", "Debug",
                      "For script events whose name contains one of these (separated by |), "
                      "log their parameters and the object passed first; development only");

REXCVAR_DEFINE_STRING(kismet_skip, "", "Debug",
                      "Testing: don't run Kismet handler calls whose action's path contains one of these "
                      "(separated by |)");
REXCVAR_DEFINE_STRING(kismet_delay, "", "Debug",
                      "Testing: run Kismet handler calls whose action's path contains PART later: PART@SECONDS "
                      "(several separated by |)");
REXCVAR_DEFINE_STRING(kismet_watch, "", "Debug",
                      "Testing: log the position of pawns told to play an animation by Kismet actions whose path "
                      "contains this, once a second for 60 s");
REXCVAR_DEFINE_BOOL(native_map, false, "Debug",
                    "Testing: log Unreal's native function names and addresses once (from the game's image)");
REXCVAR_DEFINE_INT32(kismet_watch_rate, 1, "Debug",
                     "Testing: --kismet_watch samples a second (1-60), each with the pawn's rotation and speed");

REX_EXTERN(__imp__sub_828B8750);  // UObject::ProcessEvent(UFunction*, void* Parms, void* Result)

namespace {

struct Trace {
  std::mutex mutex;
  std::unordered_map<uint32_t, std::string> names;  // UFunction -> path name
  uint32_t first_seen = 0;
  std::string filter_text;
  std::vector<std::string> filter;
  std::chrono::steady_clock::time_point second{};
  int lines_this_second = 0;
};

Trace& T() {
  static Trace t;
  return t;
}

std::vector<std::string> Split(const std::string& text) {
  std::vector<std::string> out;
  size_t start = 0;
  while (start <= text.size()) {
    const size_t end = std::min(text.find('|', start), text.size());
    if (end > start) out.push_back(text.substr(start, end - start));
    start = end + 1;
  }
  return out;
}

uint32_t Load32(const uint8_t* base, uint32_t addr) {
  return uint32_t(base[addr]) << 24 | uint32_t(base[addr + 1]) << 16 | uint32_t(base[addr + 2]) << 8 |
         base[addr + 3];
}

std::string Hex(const uint8_t* base, uint32_t addr, uint32_t size) {
  std::string out;
  char buf[16];
  for (uint32_t i = 0; i < size; i += 4) {
    if (i % 32 == 0) {
      std::snprintf(buf, sizeof(buf), "%s    +%03X", i ? "\n" : "", i);
      out += buf;
    }
    std::snprintf(buf, sizeof(buf), " %08X", Load32(base, addr + i));
    out += buf;
  }
  return out;
}

// Parameters of a matching event, and the object passed first (see --script_trace_dump).
void Dump(PPCContext& ctx, uint8_t* base, const std::string& name, uint32_t object, uint32_t function) {
  static int dumps = 0;
  if (dumps >= 40) return;
  ++dumps;
  const uint32_t parms = ctx.r5.u32;
  const uint32_t size = std::min<uint32_t>(uint32_t(base[function + 142]) << 8 | base[function + 143], 64);
  REXLOG_INFO("script_trace dump: {} on {:08X} parms {:08X} ({} bytes)\n{}", name, object, parms, size,
              parms && size ? Hex(base, parms, (size + 3) & ~3u) : std::string("    (none)"));
  if (!parms || size < 4) return;
  const uint32_t first = Load32(base, parms);
  if (first < 0x40000000 || first >= 0x80000000) return;
  const std::string first_name = tbc::prompts::ObjectPathName(ctx, base, first);
  REXLOG_INFO("script_trace dump: first parameter {:08X} = {}\n{}", first, first_name, Hex(base, first, 0x200));
}

// A Kismet handler: the function's own name (after the class or state) starts with "On".
bool IsHandler(const std::string& name) {
  const size_t cut = name.find_last_of(":.");
  const size_t at = cut == std::string::npos ? 0 : cut + 1;
  if (!(name.size() > at + 2 && name[at] == 'O' && name[at + 1] == 'n' && std::isupper(uint8_t(name[at + 2])))) {
    return false;
  }
  // Called every frame or by animation, not by a level's Kismet: matinee property tracks
  // (a cutscene's light brightness, about 120 calls a second) and the animation callbacks.
  for (const char* noise : {"OnUpdateProperty", "OnEnterAnimState", "OnMotionStateTransition", "OnFightStrafeAttachTree"}) {
    if (name.find(noise, at) == at) return false;
  }
  return true;
}

// The Kismet action a handler call was given (its first parameter, when that's an object whose class is an
// object), from the level's sequence on; "" when none. Names cached by object (once per action).
std::string ActionName(PPCContext& ctx, uint8_t* base, uint32_t function) {
  static std::unordered_map<uint32_t, std::string> names;
  auto heap = [](uint32_t a) { return a >= 0x40000000 && a < 0x80000000; };
  const uint32_t parms = ctx.r5.u32;
  const uint32_t size = uint32_t(base[function + 142]) << 8 | base[function + 143];
  if (!parms || size < 4) return {};
  const uint32_t first = Load32(base, parms);
  if (!heap(first)) return {};
  const uint32_t cls = Load32(base, first + 0x30);
  if (!heap(cls) || !heap(Load32(base, cls + 0x30))) return {};
  if (const auto it = names.find(first); it != names.end()) return it->second;
  if (names.size() > 8192) names.clear();  // objects are reused after a level change
  std::string action = tbc::prompts::ObjectPathName(ctx, base, first);
  if (const size_t at = action.find("Main_Sequence"); at != std::string::npos) action = action.substr(at);
  return names.emplace(first, action).first->second;
}

bool ContainsAny(const std::string& text, const std::string& parts) {
  for (const std::string& part : Split(parts)) {
    if (text.find(part) != std::string::npos) return true;
  }
  return false;
}

float F32(const uint8_t* base, uint32_t addr) {
  const uint32_t v = Load32(base, addr);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}

// --kismet_delay: a handler call held back, run again from a later ProcessEvent call (game thread only).
struct Delayed {
  uint32_t object = 0, function = 0, object_class = 0;
  std::vector<uint8_t> parms;
  std::chrono::steady_clock::time_point due{};
  std::string text;
};
std::vector<Delayed> g_delayed;
bool g_running_delayed = false;

// The delay for an action, from --kismet_delay ("PART@SECONDS|..."); < 0 when none matches.
double DelayFor(const std::string& action, const std::string& spec) {
  for (const std::string& item : Split(spec)) {
    const size_t at = item.rfind('@');
    if (at == std::string::npos || at == 0) continue;
    if (action.find(item.substr(0, at)) != std::string::npos) return std::atof(item.c_str() + at + 1);
  }
  return -1;
}

// Run the held calls that are due: UObject::ProcessEvent(object, function, parms) as a guest call on a copy of the
// registers, the parameters copied below the current guest stack. Not when the object is gone (its class changed).
void RunDelayed(PPCContext& ctx, uint8_t* base) {
  if (g_delayed.empty() || g_running_delayed) return;
  const auto now = std::chrono::steady_clock::now();
  for (size_t i = 0; i < g_delayed.size();) {
    if (now < g_delayed[i].due) {
      ++i;
      continue;
    }
    Delayed d = std::move(g_delayed[i]);
    g_delayed.erase(g_delayed.begin() + i);
    if (Load32(base, d.object + 0x30) != d.object_class) {
      REXLOG_WARN("kismet_delay: {} not run: its object is gone", d.text);
      continue;
    }
    REXLOG_INFO("kismet_delay: running {} now", d.text);
    PPCContext tmp = ctx;
    const uint32_t size = uint32_t(d.parms.size());
    const uint32_t parms = (ctx.r1.u32 - 0x400 - size) & ~0xFu;
    if (size) std::memcpy(base + parms, d.parms.data(), size);
    tmp.r1.u32 = parms - 0x200;
    tmp.r3.u64 = d.object;
    tmp.r4.u64 = d.function;
    tmp.r5.u64 = size ? parms : 0;
    tmp.r6.u64 = 0;
    g_running_delayed = true;
    __imp__sub_828B8750(tmp, base);
    g_running_delayed = false;
  }
}

// --kismet_watch: pawns told to play an animation by a watched Kismet action, logged once a second.
struct Watched {
  std::string label;
  uint32_t object_class = 0;
  std::chrono::steady_clock::time_point until{};
  float last[3] = {};
  int32_t last_yaw = 0;
  std::chrono::steady_clock::time_point last_time{};
  bool seen = false;
};
std::unordered_map<uint32_t, Watched> g_watched;  // pawn -> (game thread only)

// The pawn's Location: an FVector followed by Rotation (three ints), then DrawScale and DrawScale3D (four floats of
// 1.0 for a pawn drawn at its normal size). Returns its offset, or 0.
uint32_t LocationOffset(const uint8_t* base, uint32_t pawn) {
  for (uint32_t off = 0x40; off < 0x400; off += 4) {
    if (F32(base, pawn + off) == 1.0f && F32(base, pawn + off + 4) == 1.0f && F32(base, pawn + off + 8) == 1.0f &&
        F32(base, pawn + off + 12) == 1.0f) {
      return off >= 0x18 ? off - 0x18 : 0;
    }
  }
  return 0;
}

// A UE rotation unit (65536 a turn) in degrees, -180 to 180.
float Degrees(int32_t r) { return float(int16_t(uint16_t(r))) * (360.0f / 65536.0f); }

void WatchTick(uint8_t* base) {
  static std::chrono::steady_clock::time_point next{};
  const auto now = std::chrono::steady_clock::now();
  if (g_watched.empty() || now < next) return;
  const int32_t rate = std::clamp<int32_t>(REXCVAR_GET(kismet_watch_rate), 1, 60);
  next = now + std::chrono::microseconds(1000000 / rate);
  for (auto it = g_watched.begin(); it != g_watched.end();) {
    const uint32_t pawn = it->first;
    Watched& w = it->second;
    if (now > w.until || Load32(base, pawn + 0x30) != w.object_class) {
      REXLOG_INFO("kismet_watch: pawn {:08X} ({}): {}", pawn, w.label,
                  now > w.until ? "60 s done" : "gone");
      it = g_watched.erase(it);
      continue;
    }
    const uint32_t off = LocationOffset(base, pawn);
    if (off) {
      const float p[3] = {F32(base, pawn + off), F32(base, pawn + off + 4), F32(base, pawn + off + 8)};
      const int32_t pitch = int32_t(Load32(base, pawn + off + 12));
      const int32_t yaw = int32_t(Load32(base, pawn + off + 16));
      const float moved = w.seen ? std::sqrt((p[0] - w.last[0]) * (p[0] - w.last[0]) +
                                             (p[1] - w.last[1]) * (p[1] - w.last[1]) +
                                             (p[2] - w.last[2]) * (p[2] - w.last[2]))
                                 : 0.0f;
      const float dt = w.seen ? std::chrono::duration<float>(now - w.last_time).count() : 0.0f;
      if (rate == 1) {
        REXLOG_INFO("kismet_watch: pawn {:08X} ({}) at {:.0f} {:.0f} {:.0f} (+{:X}), yaw {:.0f}, moved {:.0f} in 1 s",
                    pawn, w.label, p[0], p[1], p[2], off, Degrees(yaw), moved);
      } else {
        // Physics mode (+5C: 1 walking, 2 falling, 7 interpolating, 10 rigid body...), Velocity (+F0) and
        // Acceleration (+FC, which AActor::autonomousPhysics, sub_82C74F38, rounds).
        REXLOG_INFO("kismet_watch: pawn {:08X} ({}) at {:.0f} {:.0f} {:.0f}, yaw {:.0f} (turned {:.0f}), pitch {:.0f}, "
                    "speed {:.0f}/s, physics {}, velocity {:.0f} {:.0f} {:.0f}, acceleration {:.0f} {:.0f} {:.0f}",
                    pawn, w.label, p[0], p[1], p[2], Degrees(yaw), w.seen ? Degrees(yaw - w.last_yaw) : 0.0f,
                    Degrees(pitch), dt > 0 ? moved / dt : 0.0f, base[pawn + 0x5C], F32(base, pawn + 0xF0),
                    F32(base, pawn + 0xF4), F32(base, pawn + 0xF8), F32(base, pawn + 0xFC), F32(base, pawn + 0x100),
                    F32(base, pawn + 0x104));
      }
      std::memcpy(w.last, p, sizeof(p));
      w.last_yaw = yaw;
      w.last_time = now;
      w.seen = true;
    } else {
      REXLOG_INFO("kismet_watch: pawn {:08X} ({}): position not found", pawn, w.label);
    }
    ++it;
  }
}

// --native_map: native functions named through Unreal's object system. Script functions already seen here (the
// cache of ProcessEvent's UFunctions and their path names) give their classes (Outer); each class's fields are
// walked (Children, then each field's Next) and every function's Func pointer is read: for script functions it's the
// same interpreter entry, for native ones the C++ exec function. Offsets are found from the objects themselves:
// Outer is the word whose object's path prefixes the function's; Children the class word pointing at an object whose
// Outer is the class; Next the field word pointing at another field of the same class; Func the offset holding code
// addresses in every function. Logged "native_map: PATH -> FUNC".
// The image's code and data sections, from its PE header (little-endian) at the image base; read once. Not
// written as addresses here, so the same code works for every edition of the game.
struct ImageRanges {
  uint32_t code_lo = 0, code_hi = 0, data_lo = 0, data_hi = 0;
};
const ImageRanges& Ranges(const uint8_t* base) {
  static ImageRanges r;
  static bool done = false;
  if (done) return r;
  done = true;
  constexpr uint32_t kImageBase = 0x82000000;
  const uint8_t* img = base + kImageBase;
  auto le32 = [](const uint8_t* p) { return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24; };
  if (img[0] != 'M' || img[1] != 'Z') return r;
  const uint32_t pe = le32(img + 0x3C);
  if (pe > 0x1000 || std::memcmp(img + pe, "PE\0\0", 4) != 0) return r;
  const uint32_t sections = img[pe + 6] | img[pe + 7] << 8, optional = img[pe + 20] | img[pe + 21] << 8;
  for (uint32_t i = 0; i < sections && i < 64; ++i) {
    const uint8_t* sh = img + pe + 24 + optional + 40 * i;
    const uint32_t lo = kImageBase + le32(sh + 12), hi = lo + std::max(le32(sh + 8), le32(sh + 16));
    if (std::memcmp(sh, ".text", 6) == 0) r.code_lo = lo, r.code_hi = hi;
    if (std::memcmp(sh, ".data", 6) == 0) r.data_lo = lo, r.data_hi = hi;
  }
  REXLOG_INFO("native_map: code {:08X}-{:08X}, data {:08X}-{:08X}", r.code_lo, r.code_hi, r.data_lo, r.data_hi);
  return r;
}
const uint8_t* g_base = nullptr;  // set by NativeMap
bool InImage(uint32_t a) { const ImageRanges& r = Ranges(g_base); return a >= r.data_lo && a < r.data_hi; }
bool InHeap(uint32_t a) { return (a >= 0x40000000 && a < 0x80000000) || InImage(a); }
bool InCode(uint32_t a) { const ImageRanges& r = Ranges(g_base); return a >= r.code_lo && a < r.code_hi; }

// An object: its class's class is the class of classes, whose class is itself.
bool IsObject(const uint8_t* base, uint32_t a) {
  if (!InHeap(a) || (a & 3)) return false;
  const uint32_t cls = Load32(base, a + 0x30);
  if (!InHeap(cls) || (cls & 3)) return false;
  const uint32_t cc = Load32(base, cls + 0x30);
  return InHeap(cc) && !(cc & 3) && Load32(base, cc + 0x30) == cc;
}

void NativeMap(PPCContext& ctx, uint8_t* base, const std::vector<std::pair<uint32_t, std::string>>& seen) {
  g_base = base;
  auto path = [&](uint32_t o) { return tbc::prompts::ObjectPathName(ctx, base, o); };
  REXLOG_INFO("native_map: starting from {} script functions seen", seen.size());
  // Outer: from functions whose path has a class part.
  uint32_t outer_off = 0;
  for (const auto& [fn, name] : seen) {
    if (!IsObject(base, fn)) continue;
    for (uint32_t o = 0x20; o <= 0x48 && !outer_off; o += 4) {
      const uint32_t w = Load32(base, fn + o);
      if (w == fn || !IsObject(base, w)) continue;
      const std::string wp = path(w);
      if (!wp.empty() && name.size() > wp.size() + 1 && name.compare(0, wp.size(), wp) == 0 &&
          (name[wp.size()] == '.' || name[wp.size()] == ':')) {
        outer_off = o;
      }
    }
    if (outer_off) break;
  }
  if (!outer_off) {
    REXLOG_WARN("native_map: Outer offset not found ({} functions seen)", seen.size());
    return;
  }
  REXLOG_INFO("native_map: Outer at +{:X}", outer_off);
  // Classes: the outers of the functions seen.
  std::vector<uint32_t> classes;
  for (const auto& [fn, name] : seen) {
    if (!IsObject(base, fn)) continue;
    const uint32_t c = Load32(base, fn + outer_off);
    if (IsObject(base, c) && std::find(classes.begin(), classes.end(), c) == classes.end()) classes.push_back(c);
  }
  // Their superclasses too (SuperField: a word in the class pointing at another object of the class's own class),
  // so Actor, Pawn and Object are walked even when none of their own functions has been seen.
  uint32_t super_off = 0;
  for (size_t i = 0; i < classes.size() && classes.size() < 300; ++i) {
    const uint32_t c = classes[i];
    const uint32_t meta = Load32(base, c + 0x30);
    if (!super_off) {
      for (uint32_t o = 0x3C; o < 0x80; o += 4) {  // after ObjectArchetype (+38, a Default__ object)
        const uint32_t w = Load32(base, c + o);
        if (w != c && IsObject(base, w) && Load32(base, w + 0x30) == meta &&
            path(w).find("Default__") == std::string::npos) {
          super_off = o;
          REXLOG_INFO("native_map: SuperField at +{:X} ({} -> {})", o, path(c), path(w));
          break;
        }
      }
      if (!super_off) {
        static int dumps = 0;
        if (dumps++ < 1) REXLOG_INFO("native_map: no SuperField found in {}\n{}", path(c), Hex(base, c, 0x100));
        continue;
      }
    }
    const uint32_t sup = Load32(base, c + super_off);
    if (IsObject(base, sup) && Load32(base, sup + 0x30) == meta &&
        std::find(classes.begin(), classes.end(), sup) == classes.end()) {
      classes.push_back(sup);
    }
  }
  uint32_t children_off = 0, next_off = 0, func_off = 0;
  size_t logged = 0;
  for (const uint32_t cls : classes) {
    if (!children_off) {
      for (uint32_t o = 0x38; o < 0x100 && !children_off; o += 4) {
        const uint32_t w = Load32(base, cls + o);
        if (IsObject(base, w) && Load32(base, w + outer_off) == cls) children_off = o;
      }
      if (!children_off) continue;
      REXLOG_INFO("native_map: Children at +{:X} (from {})", children_off, path(cls));
    }
    const uint32_t first = Load32(base, cls + children_off);
    if (!IsObject(base, first) || Load32(base, first + outer_off) != cls) continue;
    if (!next_off) {
      for (uint32_t f = first; f && !next_off; f = 0) {
        for (uint32_t o = 0x34; o < 0x60; o += 4) {
          const uint32_t n = Load32(base, f + o);
          if (n != f && IsObject(base, n) && Load32(base, n + outer_off) == cls) {
            next_off = o;
            break;
          }
        }
      }
      if (!next_off) continue;
      REXLOG_INFO("native_map: Next at +{:X}", next_off);
    }
    std::vector<uint32_t> fields;
    for (uint32_t f = first; IsObject(base, f) && fields.size() < 4000; f = Load32(base, f + next_off)) {
      if (Load32(base, f + outer_off) != cls) break;
      fields.push_back(f);
    }
    // Functions: fields whose class is the class of the functions seen.
    const uint32_t function_class = Load32(base, seen.front().first + 0x30);
    std::vector<uint32_t> funcs;
    for (uint32_t f : fields) if (Load32(base, f + 0x30) == function_class) funcs.push_back(f);
    if (funcs.empty()) continue;
    if (!func_off) {
      // The offset where (nearly) every function holds a code address.
      size_t best = 0;
      uint32_t best_off = 0;
      for (uint32_t o = 0x40; o < 0x200; o += 4) {
        size_t n = 0;
        for (uint32_t f : funcs) n += InCode(Load32(base, f + o));
        if (n > best) { best = n; best_off = o; }
      }
      REXLOG_INFO("native_map: {} has {} functions; most code addresses at +{:X} ({} of them)", path(cls),
                  funcs.size(), best_off, best);
      // Only native functions fill it in (script ones leave it 0): the offset with the most code addresses.
      if (best >= 2) func_off = best_off;
      if (!func_off) {
        static int dumps = 0;
        if (dumps++ < 2) REXLOG_INFO("native_map: {}\n{}", path(funcs.front()), Hex(base, funcs.front(), 0x180));
        continue;
      }
      REXLOG_INFO("native_map: Func at +{:X}", func_off);
    }
    size_t natives = 0;
    for (uint32_t f : funcs) {
      const uint32_t func = Load32(base, f + func_off);
      if (!InCode(func)) continue;
      REXLOG_INFO("native_map: {} -> {:08X}", path(f), func);
      ++natives;
    }
    REXLOG_INFO("native_map: class {}: {} fields, {} functions, {} native", path(cls), fields.size(), funcs.size(),
                natives);
    logged += natives;
  }
  REXLOG_INFO("native_map: {} classes, {} native functions logged", classes.size(), logged);
}

// Every handler call, named: target and the Kismet action passed first (see --script_trace_kismet).
void Kismet(PPCContext& ctx, uint8_t* base, const std::string& name, uint32_t object, uint32_t function) {
  static std::chrono::steady_clock::time_point second{};
  static int lines = 0;
  const auto now = std::chrono::steady_clock::now();
  if (now - second > std::chrono::seconds(1)) {
    second = now;
    lines = 0;
  }
  auto heap = [](uint32_t a) { return a >= 0x40000000 && a < 0x80000000; };
  const std::string target = tbc::prompts::ObjectPathName(ctx, base, object);
  // Menus (Transient.*) aren't level scripting.
  if (target.starts_with("Transient.")) return;
  if (++lines > 200) return;
  std::string action;
  const uint32_t parms = ctx.r5.u32;
  const uint32_t size = uint32_t(base[function + 142]) << 8 | base[function + 143];
  if (parms && size >= 4) {
    // Only when it's an object whose class is one too (a Kismet action is): a first parameter
    // that's a number mustn't be named.
    const uint32_t first = Load32(base, parms);
    if (heap(first)) {
      const uint32_t cls = Load32(base, first + 0x30);
      if (heap(cls) && heap(Load32(base, cls + 0x30))) {
        action = tbc::prompts::ObjectPathName(ctx, base, first);
        // The level's name is already in the target's path: keep from the sequence on.
        if (const size_t at = action.find("Main_Sequence"); at != std::string::npos) action = action.substr(at);
      }
    }
  }
  const size_t short_at = name.find_last_of(":");
  REXLOG_INFO("kismet: {} on {}{}{}", short_at == std::string::npos ? name : name.substr(short_at + 1), target,
              action.empty() ? "" : " by ", action);
}

}  // namespace

namespace tbc::n1probe {
void OnProcessEvent(const PPCContext& ctx, uint8_t* base);  // n1_probe.cpp
}

extern "C" REX_FUNC(sub_828B8750) {
  const bool trace = REXCVAR_GET(script_trace);
  const std::string& filter_text = REXCVAR_GET(script_trace_filter);
  const uint32_t object = ctx.r3.u32;
  const uint32_t function = ctx.r4.u32;
  tbc::qte::OnProcessEvent(ctx, base, ctx.r4.u32);
  tbc::n1probe::OnProcessEvent(ctx, base);
  tbc::scripted::OnProcessEvent(ctx, base);
  tbc::input::OnProcessEvent(ctx, base);  // Auto input: the player's fights
  tbc::cheats::OnProcessEvent(ctx, base);  // the launcher's cheats (cheats.cpp)
  const std::string& dump_text = REXCVAR_GET(script_trace_dump);
  const bool kismet = REXCVAR_GET(script_trace_kismet);
  const std::string& skip_text = REXCVAR_GET(kismet_skip);
  const std::string& watch_text = REXCVAR_GET(kismet_watch);
  const std::string& delay_text = REXCVAR_GET(kismet_delay);
  if (!watch_text.empty()) WatchTick(base);
  if (!g_delayed.empty()) RunDelayed(ctx, base);
  if ((!trace && !kismet && filter_text.empty() && dump_text.empty() && skip_text.empty() && watch_text.empty() &&
       delay_text.empty() && !REXCVAR_GET(native_map)) ||
      !object || !function) {
    __imp__sub_828B8750(ctx, base);
    return;
  }
  Trace& t = T();
  std::string name;
  bool known = false;
  {
    std::lock_guard<std::mutex> lock(t.mutex);
    if (const auto it = t.names.find(function); it != t.names.end()) {
      name = it->second;
      known = true;
    }
    if (filter_text != t.filter_text) {
      t.filter_text = filter_text;
      t.filter = Split(filter_text);
    }
  }
  if (!known) {
    // GetPathName runs as a guest call on a copy of the registers (prompt_trace.cpp).
    name = tbc::prompts::ObjectPathName(ctx, base, function);
    const std::string on = tbc::prompts::ObjectPathName(ctx, base, object);
    std::lock_guard<std::mutex> lock(t.mutex);
    if (t.names.emplace(function, name).second && trace) {
      REXLOG_INFO("script_trace: new #{}: {} on {}", ++t.first_seen, name, on);
    }
  } else {
    std::lock_guard<std::mutex> lock(t.mutex);
    for (const std::string& part : t.filter) {
      if (name.find(part) == std::string::npos) continue;
      const auto now = std::chrono::steady_clock::now();
      if (now - t.second > std::chrono::seconds(1)) {
        t.second = now;
        t.lines_this_second = 0;
      }
      if (++t.lines_this_second <= 50) {
        REXLOG_INFO("script_trace: {} on {:08X}", name, object);
      }
      break;
    }
  }
  if (REXCVAR_GET(native_map)) {
    static bool mapped = false;
    std::vector<std::pair<uint32_t, std::string>> seen;
    if (!mapped) {
      std::lock_guard<std::mutex> lock(t.mutex);
      if (t.names.size() >= 20) {
        mapped = true;
        seen.assign(t.names.begin(), t.names.end());
      }
    }
    if (!seen.empty()) NativeMap(ctx, base, seen);
  }
  if (kismet && IsHandler(name)) Kismet(ctx, base, name, object, function);
  if ((!skip_text.empty() || !watch_text.empty() || !delay_text.empty()) && IsHandler(name) && !g_running_delayed) {
    const std::string action = ActionName(ctx, base, function);
    if (!action.empty() && !delay_text.empty()) {
      if (const double seconds = DelayFor(action, delay_text); seconds > 0) {
        Delayed d;
        d.object = object;
        d.function = function;
        d.object_class = Load32(base, object + 0x30);
        const uint32_t parms = ctx.r5.u32;
        const uint32_t size = std::min<uint32_t>(uint32_t(base[function + 142]) << 8 | base[function + 143], 0x400);
        if (parms && size) d.parms.assign(base + parms, base + parms + size);
        d.due = std::chrono::steady_clock::now() + std::chrono::milliseconds(int64_t(seconds * 1000));
        const size_t short_at = name.find_last_of(":");
        d.text = (short_at == std::string::npos ? name : name.substr(short_at + 1)) + " by " + action;
        REXLOG_INFO("kismet_delay: {} held back {:.1f} s", d.text, seconds);
        g_delayed.push_back(std::move(d));
        return;  // run later
      }
    }
    if (!action.empty() && !skip_text.empty() && ContainsAny(action, skip_text)) {
      const size_t short_at = name.find_last_of(":");
      REXLOG_INFO("kismet_skip: skipped {} on {} by {}", short_at == std::string::npos ? name : name.substr(short_at + 1),
                  tbc::prompts::ObjectPathName(ctx, base, object), action);
      return;  // not run
    }
    if (!action.empty() && !watch_text.empty() && action.find(watch_text) != std::string::npos &&
        name.find("OnPlayAnimation") != std::string::npos) {
      const uint32_t pawn = Load32(base, object + 0x1B0);  // Controller.Pawn (qte.cpp)
      if (pawn >= 0x40000000 && pawn < 0x80000000) {
        Watched& w = g_watched[pawn];
        if (!w.seen && w.label.empty()) {
          // Its class's performPhysics: virtual slot 128 (+200), which AActor::autonomousPhysics calls.
          const uint32_t vtable = Load32(base, pawn);
          REXLOG_INFO("kismet_watch: watching pawn {:08X} of {} (from {}); vtable {:08X}, performPhysics {:08X}", pawn,
                      tbc::prompts::ObjectPathName(ctx, base, object), action, vtable, Load32(base, vtable + 0x200));
        }
        const size_t at = action.find_last_of('.');
        w.label = at == std::string::npos ? action : action.substr(at + 1);
        w.object_class = Load32(base, pawn + 0x30);
        w.until = std::chrono::steady_clock::now() + std::chrono::seconds(60);
      }
    }
  }
  if (!dump_text.empty()) {
    for (const std::string& part : Split(dump_text)) {
      if (name.find(part) != std::string::npos) {
        Dump(ctx, base, name, object, function);
        break;
      }
    }
  }
  __imp__sub_828B8750(ctx, base);
}
