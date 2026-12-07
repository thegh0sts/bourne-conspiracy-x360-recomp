// tbc - watchdog for scripted moments that stall.
//
// PARKED (user, 7 Dec): not built (not in CMakeLists.txt's TBC_SOURCES) and not called. To bring it back: add
// src/script_watchdog.cpp to TBC_SOURCES; in script_trace.cpp include "script_watchdog.h" and call
// tbc::watchdog::OnProcessEvent(ctx, base) after tbc::n1probe::OnProcessEvent in the ProcessEvent wrapper; in
// fps_unlock.cpp include it too and pass the limiter's rate through tbc::watchdog::Rate(TestRate(fps)). Untested:
// the forced-retry test (a rule whose expected step never comes) was next.
//
// A few of the levels' scripted moments can stall (README, Known issues), each one a step of a
// level's Kismet that runs but whose next step never comes. Seen most above 60 FPS, but at random
// (a player's report of the same spot didn't say the frame rate, user 7 Dec), so it watches at
// every frame rate:
//   * Solomon's warehouse intro: SeqAct_PlayFightTakedown_16107 fires, but the takedown never
//     starts (no ReenableDamage follows);
//   * the boat finale, Support_Ship_Wave_2: after PlayAnimation_4, SeqAct_Teleport_15892 (the
//     enemy onto the boat) never fires.
// The cause inside the game's script isn't known yet (docs/HANDOFF.md, High-fps stalls), so this
// watches for them and retries (user, 7 Dec):
//
//   1. A rule's start step runs (seen in UObject::ProcessEvent, as --script_trace_kismet names
//      it: the script function, and for a Kismet handler the Kismet action it was given). The
//      call's parameters are kept.
//   2. Its expected next step doesn't come within the rule's time: the frame limit drops to 60
//      when it's above 60 or unlimited (at 60 or below it stays), and half a second later the
//      start step is run again, once, with the same object, function and parameters (a rule
//      with !).
//   3. The next step comes: the limit goes back to the set rate 2 seconds later. It still
//      doesn't come 30 seconds after the retry: the limit goes back and the watchdog gives up
//      (logged: reload the checkpoint, or play that part at 60).
//
// Every step is logged ("script watchdog: ..."), so a report's game.log shows whether a stall
// was caught and whether the retry helped.
//
//   --script_watchdog=true     on (default), at every frame rate
//   --script_watchdog_rules=   the rules, separated by ';':  START => EXPECTED @ SECONDS [!]
//       START and EXPECTED: text the step's name contains, several joined by & (all must be
//       there). A step's name is its script function's path, and for a Kismet handler (a
//       function named On...) also " by " and the Kismet action's path, e.g. "...OnTeleport by
//       Main_Sequence.Support_Ship_Wave_2.SeqAct_Teleport_15892" (--script_trace_kismet=true
//       logs them). SECONDS: how long the next step may take. !: run the start step again.
//       Without !, the watchdog only holds 60 FPS until the next step comes.
//
// The default times are generous guesses (a takedown, an animation): a run that logs "went on
// after N s" for a normal pass tells how much room there is.

#include "generated/default/tbc_pch.h"

#include "script_watchdog.h"

#include <rex/cvar.h>
#include <rex/logging.h>

#include <algorithm>
#include <atomic>
#include <cctype>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

#include "prompts.h"

REXCVAR_DEFINE_BOOL(script_watchdog, true, "Game",
                    "Retry scripted moments that stall, once (at 60 FPS when the limit is above 60)");
REXCVAR_DEFINE_STRING(script_watchdog_rules,
                      "SeqAct_PlayFightTakedown_16107 => ReenableDamage @ 10 !;"
                      " Support_Ship_Wave_2 & PlayAnimation_4 => SeqAct_Teleport_15892 @ 15 !",
                      "Game",
                      "Scripted moments the watchdog retries: START => EXPECTED @ SECONDS [!], "
                      "separated by ;");

REXCVAR_DECLARE(int32_t, frame_rate);  // fps_unlock.cpp
// UObject::ProcessEvent: script_trace.cpp's wrapper (a hooked function: the generated code declares only
// its __imp__ original). The edition build maps the address like every other one.
REX_EXTERN(sub_828B8750);

namespace {

using Clock = std::chrono::steady_clock;

int64_t NowNs() {
  return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now().time_since_epoch()).count();
}

constexpr int64_t kSecond = 1'000'000'000;
constexpr int64_t kRefireDelay = kSecond / 2;   // at 60 FPS before the step runs again
constexpr int64_t kReleaseDelay = 2 * kSecond;  // at 60 FPS after the scene went on
constexpr int64_t kGiveUp = 30 * kSecond;       // after the retry
constexpr uint32_t kMaxParms = 0x400;

struct Rule {
  std::string text;
  std::vector<std::string> start, expect;
  int64_t timeout = 0;
  bool refire = false;
};

// A start step seen, waiting for its next step.
struct Armed {
  size_t rule = 0;
  int64_t started = 0, capped = 0, refired = 0;
  int stage = 0;  // 0 waiting, 1 at 60 FPS before the retry, 2 retried
  uint32_t object = 0, function = 0, object_class = 0;
  std::vector<uint8_t> parms;
  std::string label;  // the rule's start, for the log
};

struct Name {
  std::string text;
  bool handler = false;   // a Kismet handler (On...): its action is named too
  bool relevant = false;  // can match a rule at all
};

struct State {
  std::mutex mutex;
  std::string rules_text;
  std::vector<Rule> rules;
  std::unordered_map<uint32_t, Name> functions;
  std::unordered_map<uint32_t, std::string> actions;
  std::vector<Armed> armed;
};

State& S() {
  static State s;
  return s;
}

// While a retry runs: the frame limit is 60 until this time (ns on Clock).
std::atomic<int64_t> g_cap_until{0};
thread_local bool t_refiring = false;

uint32_t Load32(const uint8_t* base, uint32_t addr) {
  return uint32_t(base[addr]) << 24 | uint32_t(base[addr + 1]) << 16 | uint32_t(base[addr + 2]) << 8 |
         base[addr + 3];
}

bool Heap(uint32_t a) { return a >= 0x40000000 && a < 0x80000000; }

std::string Trim(const std::string& s) {
  const size_t a = s.find_first_not_of(" \t");
  if (a == std::string::npos) return {};
  return s.substr(a, s.find_last_not_of(" \t") - a + 1);
}

std::vector<std::string> Split(const std::string& text, char sep) {
  std::vector<std::string> out;
  size_t start = 0;
  while (start <= text.size()) {
    const size_t end = std::min(text.find(sep, start), text.size());
    if (const std::string part = Trim(text.substr(start, end - start)); !part.empty()) out.push_back(part);
    start = end + 1;
  }
  return out;
}

std::vector<Rule> Parse(const std::string& text) {
  std::vector<Rule> rules;
  for (const std::string& item : Split(text, ';')) {
    const size_t arrow = item.find("=>"), at = item.find('@', arrow == std::string::npos ? 0 : arrow);
    if (arrow == std::string::npos || at == std::string::npos) {
      REXLOG_WARN("script watchdog: rule \"{}\" not understood (START => EXPECTED @ SECONDS [!])", item);
      continue;
    }
    Rule r;
    r.text = item;
    r.start = Split(item.substr(0, arrow), '&');
    r.expect = Split(item.substr(arrow + 2, at - arrow - 2), '&');
    std::string tail = Trim(item.substr(at + 1));
    if (!tail.empty() && tail.back() == '!') {
      r.refire = true;
      tail.pop_back();
    }
    const double seconds = std::atof(tail.c_str());
    r.timeout = int64_t(std::max(1.0, seconds) * kSecond);
    if (r.start.empty() || r.expect.empty()) continue;
    rules.push_back(std::move(r));
  }
  return rules;
}

bool Matches(const std::string& text, const std::vector<std::string>& parts) {
  for (const std::string& p : parts) {
    if (text.find(p) == std::string::npos) return false;
  }
  return !parts.empty();
}

// A Kismet handler: the function's own name (after the class or state) starts with "On".
bool IsHandler(const std::string& name) {
  const size_t cut = name.find_last_of(":.");
  const size_t at = cut == std::string::npos ? 0 : cut + 1;
  return name.size() > at + 2 && name[at] == 'O' && name[at + 1] == 'n' && std::isupper(uint8_t(name[at + 2]));
}

// Whether a function can match a rule: a handler (its action decides), or its own name holds a
// whole pattern's first part.
bool Relevant(const Name& n, const std::vector<Rule>& rules) {
  if (n.handler) return true;
  for (const Rule& r : rules) {
    if (Matches(n.text, r.start) || Matches(n.text, r.expect)) return true;
  }
  return false;
}

bool LimitAbove60() {
  const int32_t fps = REXCVAR_GET(frame_rate);
  return fps == 0 || fps > 60;
}

double Seconds(int64_t ns) { return double(ns) / kSecond; }

// Run a kept step again: UObject::ProcessEvent(object, function, parms) as a guest call on a copy
// of the registers, with the parameters copied below the current guest stack.
// Not when the object is gone (a checkpoint reloaded, the level changed): its class must be the same.
void Refire(const PPCContext& ctx, uint8_t* base, const Armed& a) {
  if (!Heap(a.object) || Load32(base, a.object + 0x30) != a.object_class) {
    REXLOG_WARN("script watchdog: {} can't run again: its object is gone", a.label);
    return;
  }
  PPCContext tmp = ctx;
  const uint32_t size = uint32_t(a.parms.size());
  const uint32_t parms = (ctx.r1.u32 - 0x400 - size) & ~0xFu;
  if (size) std::memcpy(base + parms, a.parms.data(), size);
  tmp.r1.u32 = parms - 0x200;
  tmp.r3.u64 = a.object;
  tmp.r4.u64 = a.function;
  tmp.r5.u64 = size ? parms : 0;
  tmp.r6.u64 = 0;
  t_refiring = true;
  sub_828B8750(tmp, base);  // through script_trace.cpp's wrapper, so the QTE code sees it too
  t_refiring = false;
}

}  // namespace

namespace tbc::watchdog {

int32_t Rate(int32_t fps) {
  if (!(fps == 0 || fps > 60)) return fps;
  return NowNs() < g_cap_until.load(std::memory_order_relaxed) ? 60 : fps;
}

void OnProcessEvent(const PPCContext& ctx, uint8_t* base) {
  if (t_refiring || !REXCVAR_GET(script_watchdog)) return;
  State& s = S();
  const uint32_t object = ctx.r3.u32, function = ctx.r4.u32;
  if (!object || !function) return;

  // The function's name, once per function (a guest call), and whether it can matter.
  Name name;
  bool known = false;
  {
    std::lock_guard<std::mutex> lock(s.mutex);
    const std::string& rules_text = REXCVAR_GET(script_watchdog_rules);
    if (rules_text != s.rules_text) {
      s.rules_text = rules_text;
      s.rules = Parse(rules_text);
      s.functions.clear();
      s.armed.clear();
      REXLOG_INFO("script watchdog: {} rule(s)", s.rules.size());
    }
    if (const auto it = s.functions.find(function); it != s.functions.end()) {
      name = it->second;
      known = true;
    }
  }
  if (!known) {
    name.text = tbc::prompts::ObjectPathName(ctx, base, function);
    name.handler = IsHandler(name.text);
    std::lock_guard<std::mutex> lock(s.mutex);
    name.relevant = Relevant(name, s.rules);
    s.functions.emplace(function, name);
  }

  const int64_t now = NowNs();
  std::vector<Armed> refire;
  {
    std::lock_guard<std::mutex> lock(s.mutex);
    if (s.rules.empty()) return;

    // Timeouts first: they don't wait for a matching step.
    for (auto it = s.armed.begin(); it != s.armed.end();) {
      const Rule& r = s.rules[it->rule];
      if (it->stage == 0 && now - it->started > r.timeout) {
        const int32_t fps = REXCVAR_GET(frame_rate);
        REXLOG_WARN("script watchdog: stalled: no \"{}\" {:.1f} s after the start ({}, frame limit {}); {}{}",
                    r.expect.front(), Seconds(now - it->started), r.start.front(), fps,
                    r.refire ? "retrying" : "holding", LimitAbove60() ? " at 60 FPS" : "");
        g_cap_until.store(std::numeric_limits<int64_t>::max(), std::memory_order_relaxed);
        it->stage = 1;
        it->capped = now;
      } else if (it->stage == 1 && r.refire && now - it->capped > kRefireDelay) {
        it->stage = 2;
        it->refired = now;
        refire.push_back(*it);
      } else if (it->stage >= 1 && now - (it->refired ? it->refired : it->capped) > kGiveUp) {
        REXLOG_WARN("script watchdog: still stalled {:.0f} s after the {} ({}); giving up: reload the checkpoint",
                    Seconds(kGiveUp), it->refired ? "retry" : "cap", r.start.front());
        g_cap_until.store(now, std::memory_order_relaxed);
        it = s.armed.erase(it);
        continue;
      }
      ++it;
    }

    if (name.relevant) {
      // The step's full name: a handler's Kismet action too (an object whose class is an object).
      std::string text = name.text;
      uint32_t parms = ctx.r5.u32;
      const uint32_t size = std::min<uint32_t>(uint32_t(base[function + 142]) << 8 | base[function + 143], kMaxParms);
      if (name.handler && parms && size >= 4) {
        const uint32_t first = Load32(base, parms);
        if (Heap(first)) {
          const uint32_t cls = Load32(base, first + 0x30);
          if (Heap(cls) && Heap(Load32(base, cls + 0x30))) {
            auto at = s.actions.find(first);
            if (at == s.actions.end()) {
              if (s.actions.size() > 4096) s.actions.clear();  // objects are reused after a level change
              at = s.actions.emplace(first, tbc::prompts::ObjectPathName(ctx, base, first)).first;
            }
            text += " by " + at->second;
          }
        }
      }

      // The next step of a waiting rule: the scene went on.
      for (auto it = s.armed.begin(); it != s.armed.end();) {
        const Rule& r = s.rules[it->rule];
        if (!Matches(text, r.expect)) {
          ++it;
          continue;
        }
        if (it->stage == 0) {
          REXLOG_INFO("script watchdog: went on after {:.1f} s ({} -> {})", Seconds(now - it->started),
                      r.start.front(), r.expect.front());
        } else {
          REXLOG_INFO("script watchdog: went on {:.1f} s after the {} ({}); the set frame rate again in 2 s",
                      Seconds(now - (it->refired ? it->refired : it->capped)), it->refired ? "retry" : "cap",
                      r.expect.front());
          g_cap_until.store(now + kReleaseDelay, std::memory_order_relaxed);
        }
        it = s.armed.erase(it);
      }

      // A start step: wait for its next one (one at a time per rule).
      for (size_t i = 0; i < s.rules.size(); ++i) {
        if (!Matches(text, s.rules[i].start)) continue;
        if (std::any_of(s.armed.begin(), s.armed.end(), [i](const Armed& a) { return a.rule == i; })) continue;
        Armed a;
        a.rule = i;
        a.started = now;
        a.object = object;
        a.function = function;
        a.object_class = Load32(base, object + 0x30);
        a.label = s.rules[i].start.front();
        if (parms && size) a.parms.assign(base + parms, base + parms + size);
        s.armed.push_back(std::move(a));
        REXLOG_INFO("script watchdog: watching {} (expects {} within {:.0f} s)", s.rules[i].start.front(),
                    s.rules[i].expect.front(), Seconds(s.rules[i].timeout));
      }
    }
  }

  for (const Armed& a : refire) {
    REXLOG_INFO("script watchdog: running {} again", a.label);
    Refire(ctx, base, a);
  }
}

}  // namespace tbc::watchdog
