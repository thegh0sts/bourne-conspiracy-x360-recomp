// tbc - Auto input: keyboard and mouse and controllers at once, prompts and handling following the one used last.
//
// The launcher's Input device is Controller (--input_backend sdl, --mnk_mode=false), Keyboard and mouse
// (--input_backend none, --mnk_mode=true, and its own copy of the game's config: kbm_config.cpp) or Auto
// (--input_backend sdl, --mnk_mode=true, --input_auto=true, the game's own config). In Auto the SDK merges the
// keyboard driver's synthetic pad with the real ones (shared_controllers: all of them player one) and reports which
// kind gave input last (SDK patch 0027, rex::input::LastInputKind). KeyboardActive() is what the keyboard's parts ask:
// the prompts (keyboard_prompts.cpp, key_glyphs.cpp), the QTEs on W / A / S / D (qte.cpp), the move speed
// (kbm_move.cpp). Mouse look's movement and the scroll wheel aren't pad state, so they report themselves
// (UsedKeyboardMouse).
//
// Fight attacks. Keyboard and mouse alone attacks with the mouse buttons and not with the keys on X / Y (E / Q),
// from its own config (the attacks moved onto the triggers). In Auto the config is the controller's: with
// "Fight attacks on the triggers" ticked (--pad_trigger_attacks) that is the same edit, so nothing changes here; with
// it unticked the attacks are on X / Y, as on the Xbox 360. Then, while keyboard and mouse was used last and the
// player is in a fight, the mouse buttons (the triggers) are handed to the game as X (light) and Y (heavy), and X / Y
// themselves are dropped, so the keyboard plays as it does alone and a controller as the original (user, 19 Dec).
// Not during a QTE or takedown prompt (qte.cpp answers those with the face buttons).
//
// "In a fight" is the player controller's script state: BnPlayerController's PlayerFighting states (the fight input
// events run in them: BnPlayerController:PlayerFighting.MeleeAttackLight...). A state function's Outer is its UState,
// so the first such event names the state; the controller keeps the current state in its StateFrame, found once by
// looking through the controller's first words for a pointer to a block holding that UState ("input_mode: fight
// state ..." in the log). Read, never called, and checked each time (the controller's class, readable memory), so a
// controller gone with a checkpoint restart or a level change is just dropped. If the state can't be found, a fight
// lasts until 1 s after the last PlayerFighting event (logged).
//
//   --input_auto=true                 Auto (with --mnk_mode=true and --input_backend sdl)
//   --input_auto_log=true             log each change of the device in use and of fighting

#include "generated/default/tbc_pch.h"

#include "input_mode.h"

#include <atomic>
#include <chrono>
#include <cstdint>
#include <mutex>
#include <string>
#include <unordered_map>
#include <unordered_set>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#endif

#include <rex/cvar.h>
#include <rex/input/pad_style.h>
#include <rex/logging.h>

#include "prompts.h"
#include "qte.h"

REXCVAR_DEFINE_BOOL(input_auto, false, "Input",
                    "Keyboard and mouse and controllers together (with mnk_mode and input_backend sdl): prompts and "
                    "keyboard handling follow the device used last");
REXCVAR_DEFINE_BOOL(input_auto_log, false, "Debug",
                    "Log each change of the device in use and of the player fighting (Auto input)");

namespace {
using Clock = std::chrono::steady_clock;

constexpr uint16_t kX = 0x4000, kY = 0x8000;
constexpr uint8_t kTriggerOn = 30;              // XINPUT_GAMEPAD_TRIGGER_THRESHOLD
constexpr uint32_t kGWorld = 0x8365F5E0;         // GWorld (UWorld*)
constexpr auto kEventFight = std::chrono::seconds(1);  // the fallback: a fight lasts this long after its last event

uint32_t Load32(const uint8_t* base, uint32_t addr) {
  const uint8_t* p = base + addr;
  return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
}

bool InHeap(uint32_t a) { return a >= 0x40000000 && a < 0x80000000 && !(a & 3); }

// Whether guest memory at a can be read (a pointer kept from an earlier level may point at a page that's gone).
bool Readable(const uint8_t* base, uint32_t a, uint32_t size) {
#ifdef _WIN32
  MEMORY_BASIC_INFORMATION info{};
  if (!VirtualQuery(base + a, &info, sizeof info)) return false;
  if (info.State != MEM_COMMIT || (info.Protect & (PAGE_NOACCESS | PAGE_GUARD))) return false;
  return reinterpret_cast<const uint8_t*>(info.BaseAddress) + info.RegionSize >= base + a + size;
#else
  (void)base, (void)a, (void)size;
  return true;
#endif
}

// The cvars, read again every half second (the runtime's settings overlay can change them while the game runs).
struct Settings {
  std::atomic<bool> mnk{false}, autom{false}, triggers{false}, log{false};
  std::atomic<int64_t> next{0};
};
Settings& S() {
  static Settings s;
  return s;
}
void Refresh() {
  Settings& s = S();
  const int64_t now = Clock::now().time_since_epoch().count();
  if (now < s.next.load(std::memory_order_relaxed)) return;
  s.next.store(now + std::chrono::duration_cast<Clock::duration>(std::chrono::milliseconds(500)).count(),
               std::memory_order_relaxed);
  s.mnk.store(rex::cvar::Query<bool>("mnk_mode"), std::memory_order_relaxed);
  s.autom.store(REXCVAR_GET(input_auto), std::memory_order_relaxed);
  s.triggers.store(rex::cvar::Query<bool>("pad_trigger_attacks"), std::memory_order_relaxed);
  s.log.store(REXCVAR_GET(input_auto_log), std::memory_order_relaxed);
}

// The player's fights (game thread: ProcessEvent and XInputGetState both run on it; the mutex for safety).
struct Fight {
  std::mutex mutex;
  std::unordered_map<uint32_t, bool> functions;  // UFunction -> a BnPlayerController PlayerFighting function
  std::unordered_set<uint32_t> states;           // the PlayerFighting UStates seen
  uint32_t controller = 0, controller_class = 0, world = 0;
  int field = -1, sub = -1;  // the current state: [controller + field] + sub
  int looks = 0;             // tries at finding it
  Clock::time_point last_event{};
  bool fighting = false;     // as last reported (log)
};
Fight& F() {
  static Fight f;
  return f;
}

// Looks through the controller's first words for a pointer to a block that holds the state (its StateFrame).
void FindStateField(const uint8_t* base, Fight& f, uint32_t state) {
  if (f.field >= 0 || f.looks >= 4) return;
  ++f.looks;
  for (int field = 0; field < 0x40; field += 4) {
    if (field == 0x28 || field == 0x30) continue;  // Outer, Class
    const uint32_t p = Load32(base, f.controller + field);
    if (!InHeap(p) || !Readable(base, p, 0x40)) continue;
    for (int sub = 0; sub < 0x40; sub += 4) {
      if (Load32(base, p + sub) == state) {
        f.field = field;
        f.sub = sub;
        REXLOG_INFO("input_mode: fight state {:08X} found in the player controller's +{:X} -> +{:X}", state, field,
                    sub);
        return;
      }
    }
  }
  if (f.looks == 4) {
    REXLOG_WARN("input_mode: the player controller's state wasn't found; a fight lasts until 1 s after its last "
                "fight event");
  }
}

bool Fighting(const uint8_t* base) {
  Fight& f = F();
  std::lock_guard<std::mutex> lock(f.mutex);
  if (!f.controller) return false;
  if (Load32(base, kGWorld) != f.world || !Readable(base, f.controller, 0x40) ||
      Load32(base, f.controller + 0x30) != f.controller_class) {
    f.controller = 0;  // a checkpoint restart or a new level: found again at its first fight event
    return false;
  }
  if (f.field >= 0) {
    const uint32_t p = Load32(base, f.controller + f.field);
    if (InHeap(p) && Readable(base, p + f.sub, 4)) return f.states.count(Load32(base, p + f.sub)) != 0;
  }
  return Clock::now() - f.last_event < kEventFight;
}
}  // namespace

namespace tbc::input {

bool AutoMode() {
  Refresh();
  return S().mnk.load(std::memory_order_relaxed) && S().autom.load(std::memory_order_relaxed);
}

bool KeyboardActive() {
  Refresh();
  const Settings& s = S();
  if (!s.mnk.load(std::memory_order_relaxed)) return false;
  if (!s.autom.load(std::memory_order_relaxed)) return true;
  bool keyboard;
  switch (rex::input::LastInputKind()) {
    case rex::input::InputKind::kKeyboardMouse: keyboard = true; break;
    case rex::input::InputKind::kController: keyboard = false; break;
    default: keyboard = rex::input::ConnectedPadStyle() == rex::input::PadStyle::kNone; break;  // nothing used yet
  }
  static std::atomic<int> last{-1};
  if (last.exchange(keyboard ? 1 : 0) != (keyboard ? 1 : 0) && s.log.load(std::memory_order_relaxed)) {
    REXLOG_INFO("input_mode: {} in use", keyboard ? "keyboard and mouse" : "controller");
  }
  return keyboard;
}

void UsedKeyboardMouse() {
  if (AutoMode()) rex::input::SetLastInputKind(rex::input::InputKind::kKeyboardMouse);
}

void OnProcessEvent(const PPCContext& ctx, uint8_t* base) {
  Refresh();
  const Settings& s = S();
  if (!s.mnk.load(std::memory_order_relaxed) || !s.autom.load(std::memory_order_relaxed) ||
      s.triggers.load(std::memory_order_relaxed)) {
    return;
  }
  const uint32_t object = ctx.r3.u32, function = ctx.r4.u32;
  if (!InHeap(object) || !InHeap(function)) return;
  Fight& f = F();
  int known = -1;  // -1 not named yet, 0 another function, 1 a PlayerFighting one
  {
    std::lock_guard<std::mutex> lock(f.mutex);
    const auto it = f.functions.find(function);
    if (it != f.functions.end()) known = it->second ? 1 : 0;
  }
  if (known == 0) return;
  if (known < 0) {
    // Named once per UFunction (a guest call, outside the lock).
    const std::string name = tbc::prompts::ObjectPathName(ctx, base, function);
    const bool fight = name.find("BnPlayerController:PlayerFighting") != std::string::npos;
    std::lock_guard<std::mutex> lock(f.mutex);
    f.functions.emplace(function, fight);
    if (!fight) return;
  }
  std::lock_guard<std::mutex> lock(f.mutex);
  const uint32_t state = Load32(base, function + 0x28);  // a state function's Outer: its UState
  if (InHeap(state) && f.states.insert(state).second) {
    REXLOG_INFO("input_mode: player fight state {:08X} ({} known)", state, f.states.size());
  }
  if (object != f.controller) {
    f.controller = object;
    f.controller_class = Load32(base, object + 0x30);
    f.world = Load32(base, kGWorld);
    f.field = f.sub = -1;
    f.looks = 0;
  }
  f.last_event = Clock::now();
  if (InHeap(state)) FindStateField(base, f, state);
}

void OnControllerState(uint8_t* base, uint32_t state) {
  Refresh();
  const Settings& s = S();
  if (!s.mnk.load(std::memory_order_relaxed) || !s.autom.load(std::memory_order_relaxed) ||
      s.triggers.load(std::memory_order_relaxed)) {
    return;
  }
  const bool fighting = Fighting(base);
  {
    Fight& f = F();
    std::lock_guard<std::mutex> lock(f.mutex);
    if (fighting != f.fighting && s.log.load(std::memory_order_relaxed)) {
      REXLOG_INFO("input_mode: {}", fighting ? "fight started" : "fight over");
    }
    f.fighting = fighting;
  }
  if (!fighting || !KeyboardActive() || tbc::qte::PromptUp() || tbc::prompts::MenuUp()) return;
  uint16_t buttons = uint16_t(base[state + 4] << 8 | base[state + 5]);
  const uint8_t lt = base[state + 6], rt = base[state + 7];
  buttons &= uint16_t(~(kX | kY));  // E / Q don't attack in fights, as with keyboard and mouse alone
  if (rt >= kTriggerOn) buttons |= kX;  // left mouse button: light attack
  if (lt >= kTriggerOn) buttons |= kY;  // right mouse button: heavy attack
  base[state + 4] = uint8_t(buttons >> 8);
  base[state + 5] = uint8_t(buttons);
  base[state + 6] = 0;
  base[state + 7] = 0;
}

}  // namespace tbc::input
