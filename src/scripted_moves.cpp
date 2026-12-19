// tbc - scripted moves at any frame rate (--scripted_move_steps, on); fights too (--fight_move_steps, off: parked).
//
// Kismet "Play Animation" actions (SeqAct_PlayAnimation; the controller's OnPlayAnimation event) move enemies
// through scripted moves: the boat fight's jumps from the support ship in mission 2 (Support_Ship_Wave_2). The game
// was made for 30 FPS (33 ms steps). At high frame rates (small steps) the run along the support deck that comes
// before the jump (SeqAct_PlayAnimation_12) bumps the deck's edge at about (75, -50) and the collision step throws
// the enemy about 200 units sideways and down into the gap between the ships in a single frame; it's put back on the
// deck a few seconds later, after its script has moved on, and stays there: the fight can't end (9 Dec 2026). At
// 30 FPS the same bump only nudges it.
//
// APawn::performPhysics (sub_82CBD298; r3 the pawn, f1 DeltaSeconds; called by AActor::autonomousPhysics,
// sub_82C74F38, through virtual slot 128) runs a pawn's movement for a frame. While a pawn is in a scripted move
// (from an OnPlayAnimation until kHoldSeconds after the last one), its physics runs in steps of at least 33 ms, as at
// the original 30 FPS: a shorter frame's time is saved up for that pawn (its physics not run) and spent in the next
// step that reaches 33 ms. Other pawns, and these after the move, are unchanged. As 007's traversal_fix.
//
// Fights (15 Dec 2026, player report at 180 FPS, seen by the user at 62: the player and the enemy jump a few metres
// apart when one of them attacks): the same 33 ms steps for both fighters while they fight. Off by default since
// 18 Dec: the steps stopped the jump, but Bourne still slid back from his opponent above 30 FPS (Russian build, at
// ~300 and at 60, also with the steps off; not seen in English at 60), so fights are parked; the launcher offers 30
// to 60 only. The fight system's own
// events mark them (names from a --script_trace run in the Castel fight and the embassy, 15 Dec):
//   BnPlayerFightingComponent / BnFightingComponent:AdvanceComboSequence   each attack of a combo (the component's
//                                                                           Outer is its pawn)
//   BnAiAnimController:OnFightStrafeAttachTree                             an enemy squares up to fight (Outer: pawn)
//   BnPlayerPawn:OnFightStrafeAttachTree                                    the player does (the pawn itself)
//   BnPlayerController:PlayerFighting.*, :Melee*, :StartBlock, :StopBlock   the player's fight input (Controller.Pawn)
//   BnFsmAiController:OnPlayFightTakedown                                   a scripted fight takedown (Controller.Pawn)
// The player's fight events mark the player for kFightHoldSeconds, and with them every enemy that squared up to
// fight in the last kSquareUpSeconds (it may not attack before it's hit); an enemy's own attacks mark it. Squaring up
// alone marks no one: enemies with guns do it too (first test, 15 Dec: gunfights went 30 FPS-choppy).
//
// Smoothing (--fight_move_smoothing, on): a pawn whose physics runs in 33 ms steps would move 30 times a second, and
// the camera with the player (first test: "everything looks juddery"). So between steps the pawn is shown part way
// from where the last step started to where it ended (Location and Rotation, one step behind), and put back exactly
// where the step ended before the next one runs. If something else moves it a little meanwhile (the boat it stands
// on, the fight system lining the player up), the move is carried over: the step's start and end shift with it, so
// the step's progress isn't lost. A bigger move (more than kCarryUnits: a teleport) is kept as it is and smoothing
// starts again from it; so is the controller turning the player. The moves go through the engine, so the mesh, the
// collision and attached actors (the weapon) follow: UWorld::FarMoveActor (sub_82DF75C8, on GWorld at 8365F5E0) as
// an attached move, and AActor::SetRotation (sub_82C908A8, as the script native Actor.SetRotation 829B1270 calls it).
// Not AActor::SetLocation (sub_82C7B680, Actor.SetLocation 829B11C8): it calls FarMoveActor as a plain move, which
// takes the pawn off its base (SetBase(None), virtual slot 116), so a pawn on a moving boat stayed behind every
// frame (Russian test at ~300 FPS, 15 Dec: the boat fight's first wave never came across; Bourne slid back in the
// embassy fight). FarMoveActor's "just teleported" flag (bit 0 of +120) is put back as it was. Writing Location
// alone (second test, 15 Dec) changed nothing on screen. Location is +0xD8 (FarMoveActor writes +216..224;
// performPhysics reads Location.Z at +224 and Velocity at +0xF0), Rotation +0xE4.

#include "generated/default/tbc_pch.h"

#include "scripted_moves.h"

#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <unordered_map>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#endif

#include <rex/cvar.h>
#include <rex/logging.h>

#include "prompts.h"

REXCVAR_DEFINE_BOOL(scripted_move_steps, true, "Game",
                    "Scripted moves (Kismet Play Animation: the boat fight's jumps in mission 2) run their physics in "
                    "33 ms steps as at the original 30 FPS (off: the frame's own steps, which can throw an enemy off "
                    "the support ship above 30 FPS)");
REXCVAR_DEFINE_BOOL(fight_move_smoothing, true, "Game",
                    "Pawns in 33 ms physics steps (scripted moves, and fights with fight_move_steps) are drawn moving "
                    "smoothly between steps (off: 30 moves a second)");
REXCVAR_DEFINE_INT32(fight_move_trace, 0, "Debug",
                     "Log this many lines of the stepped pawns' movement, a line per pawn per frame (0: none)");
REXCVAR_DEFINE_INT32(fight_lineup_rate, 0, "Game",
                     "How often a second the fight's line-up (keeps the fighters at their distance) may run for a "
                     "fighter (0, the default: every frame, as the game does; 30 tested 19 Dec: no change, Bourne "
                     "still slid at 144 FPS)");
REXCVAR_DEFINE_BOOL(fight_move_steps, false, "Game",
                    "Hand-to-hand fights run both fighters' physics in 33 ms steps as at the original 30 FPS (off, "
                    "the default: the frame's own steps, which can throw the fighters apart above 30 FPS; parked, "
                    "see scripted_moves.cpp)");

REX_EXTERN(__imp__sub_82CBD298);  // APawn::performPhysics(DeltaSeconds)
REX_EXTERN(__imp__sub_82DF75C8);   // UWorld::FarMoveActor(Actor, const FVector&, test, bNoCheck, bAttachedMove)
REX_EXTERN(__imp__sub_82DE9350);   // UWorld::MoveActor(Actor, const FVector& Delta, const FRotator&, flags, Hit)
REX_EXTERN(__imp__sub_82C903B0);   // AActor::Move(FVector Delta): MoveActor with the actor's own rotation
REX_EXTERN(__imp__sub_826A2128);   // the fight's line-up (see fight_lineup_rate at the end)
REX_EXTERN(sub_82C908A8);          // AActor::SetRotation(FRotator)

namespace {

constexpr float kStepSeconds = 1.0f / 30.0f;  // the physics step, as at 30 FPS
constexpr float kSlack = 0.0005f;              // a step runs this much early, so a 30 FPS frame passes straight through
constexpr float kHoldSeconds = 4.0f;                    // after the last OnPlayAnimation
constexpr float kFightHoldSeconds = 4.0f;               // after a fighter's last fight event
constexpr float kSquareUpSeconds = 15.0f;               // an enemy that squared up this long ago joins the fight
constexpr float kCarryUnits = 64.0f;  // a pawn moved less than this by something else between steps: carried over
constexpr uint32_t kGWorld = 0x8365F5E0;  // GWorld (UWorld*), as AActor::SetLocation loads it

// What an event means here, from its function's path name (cached per UFunction).
enum class Kind : uint8_t {
  kNone,
  kPlayAnimation,  // Kismet Play Animation: the controller's pawn
  kFightOuter,     // an attack, on a fighting component: its Outer (the pawn)
  kFightSquareUp,  // an enemy squares up (its anim controller's Outer): noted, not marked
  kPlayerSelf,     // the player squares up: the pawn itself
  kPlayerPawnOf,   // the player's fight input, on the player controller: its Pawn
  kFightPawnOf,    // a scripted fight takedown, on an AI controller: its Pawn
};

Kind Classify(const std::string& path) {
  const size_t at = path.find_last_of(".:");
  const std::string name = path.substr(at == std::string::npos ? 0 : at + 1);
  if (name == "OnPlayAnimation") return Kind::kPlayAnimation;
  auto has = [&](const char* s) { return path.find(s) != std::string::npos; };
  if (name == "AdvanceComboSequence" && has("FightingComponent:")) return Kind::kFightOuter;
  if (name == "OnFightStrafeAttachTree") {
    if (has("BnPlayerPawn:")) return Kind::kPlayerSelf;
    if (has("AnimController:")) return Kind::kFightSquareUp;
    return Kind::kNone;
  }
  if (has("BnPlayerController:")) {
    if (name.rfind("Melee", 0) == 0 || name == "StartBlock" || name == "StopBlock" ||
        (has(":PlayerFighting.") && name == "Takedown"))
      return Kind::kPlayerPawnOf;
    return Kind::kNone;
  }
  if (name == "OnPlayFightTakedown") return Kind::kFightPawnOf;
  return Kind::kNone;
}

uint32_t Load32(const uint8_t* base, uint32_t addr) {
  const uint8_t* p = base + addr;
  return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
}

bool InHeap(uint32_t a) { return a >= 0x40000000 && a < 0x80000000 && !(a & 3); }

struct Pose {
  uint32_t w[6] = {};  // Location (3 floats) and Rotation (3 ints), as stored (big-endian words)
  bool SameLocation(const Pose& o) const { return w[0] == o.w[0] && w[1] == o.w[1] && w[2] == o.w[2]; }
  bool SameRotation(const Pose& o) const { return w[3] == o.w[3] && w[4] == o.w[4] && w[5] == o.w[5]; }
};

struct Move {
  uint32_t object_class = 0;
  float left = 0;     // seconds of the move still to run
  float pending = 0;  // seconds saved up, not yet run
  bool smoothing = false;  // from, to, shown valid
  bool turning = false;    // the rotation smoothed too (off while something else turns the pawn: the player)
  Pose from, to, shown;    // the last step's start and end, and what was written since
  std::chrono::steady_clock::time_point seen{};  // its last physics call (or its marking): see kAlive
};

// Game thread only (ProcessEvent and the pawns' physics both run on it).
std::unordered_map<uint32_t, Move> g_moves;          // pawn ->
std::unordered_map<uint32_t, std::string> g_names;  // UFunction -> name, for fight_move_trace's event lines
std::unordered_map<uint32_t, Kind> g_kinds;  // UFunction ->
std::unordered_map<uint32_t, float> g_squared_up;  // enemy pawn -> seconds since it squared up
// Pawns in a hand-to-hand fight (with fight_move_steps off): -> seconds left. Kept out of the scripted-move steps
// while they fight (19 Dec 2026): the lone marine in the embassy arrives by a Play Animation, so he was still in 33 ms
// steps (and smoothed) when the fight started while Bourne moved every frame, and above 30 FPS that mismatch slid
// Bourne back (none with scripted_move_steps off, at 144 FPS; a little at 60, none at 30).
std::unordered_map<uint32_t, float> g_fighting;
int g_logged = 0;
int g_fight_logged = 0;
uint32_t g_smooth_moves = 0, g_smooth_refused = 0, g_smooth_carried = 0;  // since the last report
std::chrono::steady_clock::time_point g_report_at{};  // the last report
int32_t g_traced = 0;                                    // fight_move_trace lines written

// fight_move_trace's watch (18 Dec): the pawns the fight events name, with or without fight_move_steps, and what moves
// them. Per pawn: game time left, and since the last summary: physics movement, its biggest single call, and the
// movement by other callers (AActor::Move / UWorld::MoveActor / FarMoveActor outside its physics), by caller.
struct Watch {
  float left = 0, since = 0, phys = 0, phys_max = 0, ext = 0;
  uint32_t object_class = 0, frames = 0, phys_calls = 0;
  std::map<uint32_t, float> by_caller;  // the moving function's caller's caller (lr2) -> distance
  // Frame by frame for a while after a big move or the start of the watch: the pawn's Location and where its mesh
  // is (up to three float triples in its SkeletalMeshComponent near the Location, found once).
  float frames_left = 3.0f;
  bool mesh_looked = false;
  uint32_t mesh = 0;
  int triple_at[3] = {-1, -1, -1};
};
std::unordered_map<uint32_t, Watch> g_watch;
int g_in_phys = 0;     // inside a pawn's performPhysics (ours or the engine's)
bool g_in_move = false;  // inside AActor::Move (its MoveActor isn't counted twice)

// Restarting a checkpoint crashed 0.4.1 (19 Dec 2026, embassy at 60 FPS: a call to a garbage address 0.6 s into the
// load, gone with scripted_move_steps off). An entry here leaves only in its own pawn's physics, so a pawn killed or
// destroyed during its scripted move stays (and enemies that squared up stay in g_squared_up); a fight event during
// the restart (the player controller's StopBlock, say) then moved such a pawn through the engine (MovePawn in
// OnProcessEvent's mark), in freed memory. Two guards: a pawn is only moved from an event if its physics ran in the
// last kAlive (it's in play, not paused, dying or gone), and everything is forgotten when GWorld changes (a
// checkpoint restart or a new level).
constexpr auto kAlive = std::chrono::milliseconds(250);
uint32_t g_world = 0;  // GWorld when the entries were made
void CheckWorld(const uint8_t* base) {
  const uint32_t world = Load32(base, kGWorld);
  if (world == g_world) return;
  if (!g_moves.empty() || !g_fighting.empty() || !g_squared_up.empty() || !g_watch.empty()) {
    REXLOG_INFO("scripted_moves: new world {:08X} (was {:08X}): {} stepped, {} fighting, {} squared-up pawns forgotten",
                world, g_world, g_moves.size(), g_fighting.size(), g_squared_up.size());
  }
  g_world = world;
  g_moves.clear();
  g_fighting.clear();
  g_squared_up.clear();
  g_watch.clear();
}
constexpr uint32_t kImageLo = 0x8200u << 16, kImageHi = 0x8400u << 16;  // the game's image (vtables)

// Whether guest memory at a can be read: a field that only looks like a heap address can point at a page that isn't
// there, and reading it crashed the game (18 Dec). Asks Windows about the host page.
bool Readable(uint8_t* base, uint32_t a, uint32_t size) {
#ifdef _WIN32
  MEMORY_BASIC_INFORMATION info{};
  if (!VirtualQuery(base + a, &info, sizeof info)) return false;
  if (info.State != MEM_COMMIT || (info.Protect & (PAGE_NOACCESS | PAGE_GUARD))) return false;
  return reinterpret_cast<uint8_t*>(info.BaseAddress) + info.RegionSize >= base + a + size;
#else
  (void)base, (void)a, (void)size;
  return true;
#endif
}
constexpr float kWatchSeconds = 6.0f, kWatchReport = 0.5f, kBigMove = 25.0f, kFramesAfterBig = 0.6f;

float Float(uint32_t w) {
  float f;
  std::memcpy(&f, &w, 4);
  return f;
}

void Store32(uint8_t* base, uint32_t addr, uint32_t v) {
  uint8_t* p = base + addr;
  p[0] = uint8_t(v >> 24), p[1] = uint8_t(v >> 16), p[2] = uint8_t(v >> 8), p[3] = uint8_t(v);
}

constexpr uint32_t kLocation = 0xD8;  // AActor::Location (3 floats), then Rotation (3 ints) at +0xE4
constexpr uint32_t kFlags = 0x78;     // bit 0: set by FarMoveActor (just teleported)

Pose ReadPose(const uint8_t* base, uint32_t addr) {
  Pose p;
  for (int i = 0; i < 6; ++i) p.w[i] = Load32(base, addr + 4 * i);
  return p;
}

void WritePose(uint8_t* base, uint32_t addr, const Pose& p, bool rotation) {
  for (int i = 0; i < (rotation ? 6 : 3); ++i) Store32(base, addr + 4 * i, p.w[i]);
}

// Moves the pawn to p through the engine (its mesh, collision and attached actors follow), the rotation too when
// asked. Falls back to writing the fields when the engine refuses the move. Returns where the pawn now is.
Pose MovePawn(const PPCContext& ctx, uint8_t* base, uint32_t pawn, const Pose& p, bool rotation) {
  const uint32_t flags = Load32(base, pawn + kFlags);
  PPCContext tmp = ctx;
  tmp.r1.u32 = (ctx.r1.u32 - 0x800) & ~0xFu;  // below the caller's stack; FarMoveActor's frame goes below this
  const uint32_t dest = tmp.r1.u32 + 0x40;     // the FVector it reads, between the two
  for (int i = 0; i < 3; ++i) Store32(base, dest + 4 * i, p.w[i]);
  tmp.r3.u64 = Load32(base, kGWorld);
  tmp.r4.u64 = pawn;
  tmp.r5.u64 = dest;
  tmp.r6.u64 = 0;  // test
  tmp.r7.u64 = 0;  // bNoCheck: the collision checks as SetLocation's
  tmp.r8.u64 = 1;  // bAttachedMove: keeps the pawn on its base
  if (InHeap(uint32_t(tmp.r3.u64))) __imp__sub_82DF75C8(tmp, base);
  if (rotation) {
    tmp = ctx;
    tmp.r1.u32 = (ctx.r1.u32 - 0x800) & ~0xFu;
    tmp.r3.u64 = pawn;
    tmp.r4.u64 = uint64_t(p.w[3]) << 32 | p.w[4];
    tmp.r5.u64 = uint64_t(p.w[5]) << 32;
    sub_82C908A8(tmp, base);
  }
  Store32(base, pawn + kFlags, (Load32(base, pawn + kFlags) & ~1u) | (flags & 1u));
  Pose now = ReadPose(base, pawn + kLocation);
  ++g_smooth_moves;
  if (!now.SameLocation(p) || (rotation && !now.SameRotation(p))) {  // refused (blocked): set the fields
    ++g_smooth_refused;
    WritePose(base, pawn + kLocation, p, rotation);
    now = ReadPose(base, pawn + kLocation);
  }
  return now;
}

// From a to b by t (0-1): the floats straight, the rotation's ints the short way round (65536 a turn).
Pose Lerp(const Pose& a, const Pose& b, float t) {
  Pose p;
  for (int i = 0; i < 3; ++i) {
    float fa, fb;
    std::memcpy(&fa, &a.w[i], 4);
    std::memcpy(&fb, &b.w[i], 4);
    const float f = fa + (fb - fa) * t;
    std::memcpy(&p.w[i], &f, 4);
  }
  for (int i = 3; i < 6; ++i) {
    const int32_t d = int16_t(uint16_t(b.w[i] - a.w[i]));  // -32768..32767: the short way round
    p.w[i] = uint32_t(int32_t(a.w[i]) + int32_t(float(d) * t));
  }
  return p;
}

void Mark(uint8_t* base, uint32_t pawn, float seconds) {
  Move& m = g_moves[pawn];
  m.object_class = Load32(base, pawn + 0x30);
  m.seen = std::chrono::steady_clock::now();
  if (m.left < seconds) m.left = seconds;
}

}  // namespace

namespace tbc::scripted {

void OnProcessEvent(PPCContext& ctx, uint8_t* base) {
  const bool scripted = REXCVAR_GET(scripted_move_steps), fights = REXCVAR_GET(fight_move_steps);
  const bool watch = REXCVAR_GET(fight_move_trace) > g_traced;
  if (!scripted && !fights && !watch) return;
  CheckWorld(base);
  const uint32_t object = ctx.r3.u32, function = ctx.r4.u32;
  if (!InHeap(object) || !InHeap(function)) return;
  auto it = g_kinds.find(function);
  if (it == g_kinds.end()) {
    const std::string name = tbc::prompts::ObjectPathName(ctx, base, function);
    if (watch) g_names[function] = name;
    it = g_kinds.emplace(function, Classify(name)).first;
  }
  // fight_move_trace: the script events on a watched pawn, its controller (.Pawn +0x1B0) or its components (Outer)
  // while its frames are logged.
  if (watch && !g_watch.empty()) {
    const uint32_t outer = Readable(base, object + 0x28, 4) ? Load32(base, object + 0x28) : 0;
    const uint32_t owned = Readable(base, object + 0x1B0, 4) ? Load32(base, object + 0x1B0) : 0;
    for (const uint32_t p : {object, outer, owned}) {
      const auto w = g_watch.find(p);
      if (w == g_watch.end() || w->second.frames_left <= 0) continue;
      const auto n = g_names.find(function);
      ++g_traced;
      REXLOG_INFO("move_event: {:08X} {}{}", p, n == g_names.end() ? std::string("?") : n->second,
                  p == object ? "" : (p == outer ? " (component)" : " (controller)"));
      break;
    }
  }
  const Kind kind = it->second;
  if (kind == Kind::kNone) return;
  if (kind != Kind::kPlayAnimation) {
    if (!fights && !watch && !scripted) return;
    uint32_t pawn = object;
    if (kind == Kind::kFightOuter || kind == Kind::kFightSquareUp) pawn = Load32(base, object + 0x28);  // Outer
    if (kind == Kind::kPlayerPawnOf || kind == Kind::kFightPawnOf) pawn = Load32(base, object + 0x1B0);  // .Pawn
    if (!InHeap(pawn)) return;
    if (kind == Kind::kFightSquareUp) {
      g_squared_up[pawn] = 0;
      return;
    }
    auto mark = [&](uint32_t p) {
      if (watch) {
        Watch& w = g_watch[p];
        if (w.object_class == 0) REXLOG_INFO("move_watch: watching pawn {:08X}", p);
        w.object_class = Load32(base, p + 0x30);
        w.left = kWatchSeconds;
      }
      if (!fights) {
        // Out of the scripted-move steps for the fight: back where its last step ended, then normal physics.
        g_fighting[p] = kFightHoldSeconds;
        const auto m = g_moves.find(p);
        if (m != g_moves.end()) {
          const bool alive = std::chrono::steady_clock::now() - m->second.seen < kAlive;
          if (alive && m->second.smoothing && ReadPose(base, p + kLocation).SameLocation(m->second.shown)) {
            MovePawn(ctx, base, p, m->second.to, m->second.turning);
          }
          g_moves.erase(m);
          if (g_fight_logged < 20) {
            ++g_fight_logged;
            REXLOG_INFO("scripted_moves: pawn {:08X} in a fight: out of the scripted-move steps", p);
          }
        }
        return;
      }
      const bool fresh = g_moves.find(p) == g_moves.end();
      Mark(base, p, kFightHoldSeconds);
      if (fresh && g_fight_logged < 20) {
        ++g_fight_logged;
        REXLOG_INFO("scripted_moves: pawn {:08X} in a fight: its physics in 33 ms steps", p);
      }
    };
    mark(pawn);
    if (kind == Kind::kPlayerPawnOf || kind == Kind::kPlayerSelf) {
      for (const auto& [enemy, since] : g_squared_up) mark(enemy);  // the enemies squared up to fight
    }
    return;
  }
  if (!scripted) return;
  const uint32_t pawn = Load32(base, object + 0x1B0);  // Controller.Pawn
  if (watch && InHeap(pawn)) {
    Watch& w = g_watch[pawn];
    if (w.object_class == 0) REXLOG_INFO("move_watch: watching pawn {:08X} (scripted move)", pawn);
    w.object_class = Load32(base, pawn + 0x30);
    w.left = kWatchSeconds;
  }
  if (!InHeap(pawn)) return;
  if (!fights && g_fighting.find(pawn) != g_fighting.end()) return;  // fighting: not in the steps (see g_fighting)
  Mark(base, pawn, kHoldSeconds);
  if (g_logged < 5) {
    ++g_logged;
    REXLOG_INFO("scripted_moves: pawn {:08X} in a scripted move: its physics in 33 ms steps for {:.0f} s", pawn,
                kHoldSeconds);
  }
}

}  // namespace tbc::scripted

namespace {
void Physics(PPCContext& ctx, uint8_t* base) {
  const uint32_t pawn = ctx.r3.u32;
  const float dt = float(ctx.f1.f64);
  CheckWorld(base);
  // Enemies squared up to fight: forgotten after kSquareUpSeconds (time counted on their own physics calls).
  if (!g_squared_up.empty()) {
    auto s = g_squared_up.find(pawn);
    if (s != g_squared_up.end() && (s->second += dt) > kSquareUpSeconds) g_squared_up.erase(s);
  }
  if (!g_fighting.empty()) {
    auto f = g_fighting.find(pawn);
    if (f != g_fighting.end() && (f->second -= dt) <= 0) g_fighting.erase(f);
  }
  if (g_moves.empty()) {
    __imp__sub_82CBD298(ctx, base);
    return;
  }
  const auto it = g_moves.find(pawn);
  if (it == g_moves.end()) {
    __imp__sub_82CBD298(ctx, base);
    return;
  }
  Move& m = it->second;
  if (Load32(base, pawn + 0x30) != m.object_class) {  // another object at that address now
    g_moves.erase(it);
    __imp__sub_82CBD298(ctx, base);
    return;
  }
  m.seen = std::chrono::steady_clock::now();
  const bool smooth = REXCVAR_GET(fight_move_smoothing);
  const uint32_t pose_at = pawn + kLocation;
  // The engine calls below can run script events (touches), which can add pawns to g_moves: copy what's needed and
  // look the pawn up again by address afterwards (references into the map stay valid; iterators may not).
  char what = '-';    // for the trace: '-' nothing else moved it, 'c' carried over, 'd' smoothing dropped (far)
  float moved = 0;    // how far something else moved it since it was shown
  if (m.smoothing && smooth && !ReadPose(base, pose_at).SameLocation(m.shown)) {
    // Moved by something else since it was shown: a little (its base, the fight lining it up) is carried over onto
    // the step's start and end; a teleport is kept as it is.
    const Pose now = ReadPose(base, pose_at);
    float d[3], dd = 0;
    for (int i = 0; i < 3; ++i) {
      float a, b;
      std::memcpy(&a, &now.w[i], 4);
      std::memcpy(&b, &m.shown.w[i], 4);
      d[i] = a - b;
      dd += d[i] * d[i];
    }
    moved = std::sqrt(dd);
    what = 'd';
    if (dd == dd && dd < kCarryUnits * kCarryUnits) {
      what = 'c';
      for (Pose* q : {&m.from, &m.to, &m.shown}) {
        for (int i = 0; i < 3; ++i) {
          float f;
          std::memcpy(&f, &q->w[i], 4);
          f += d[i];
          std::memcpy(&q->w[i], &f, 4);
        }
      }
      std::memcpy(&m.shown.w[0], &now.w[0], 12);  // exactly where it is, so the check below passes
      ++g_smooth_carried;
    }
  }
  if (m.smoothing) {
    const Pose now = ReadPose(base, pose_at);
    if (!smooth || !now.SameLocation(m.shown)) {
      m.smoothing = false;  // moved far by something else since (a teleport): keep that
    } else {
      if (m.turning && !now.SameRotation(m.shown)) m.turning = false;  // turned by something else: keep it
      Pose to = m.to;
      if (!m.turning) std::memcpy(&to.w[3], &now.w[3], 12);
      MovePawn(ctx, base, pawn, to, m.turning);  // back where the last step really ended
    }
  }
  m.pending += dt;
  m.left -= dt;
  if (m.left <= 0) {  // the move is over: run what's saved up, then the frame's own steps again
    if (m.pending > 0) {
      ctx.f1.f64 = m.pending;
      g_moves.erase(pawn);
      __imp__sub_82CBD298(ctx, base);
    } else {
      g_moves.erase(pawn);
    }
    return;
  }
  // Steps of exactly 1/30 s (a frame of 62 FPS runs none, the next one, ...), up to 3 a frame after a long one.
  const PPCContext entry = ctx;
  int steps = 0;
  Pose before{};
  while (m.pending >= kStepSeconds - kSlack && steps < 3) {
    before = ReadPose(base, pose_at);
    ctx = entry;
    ctx.f1.f64 = kStepSeconds;
    __imp__sub_82CBD298(ctx, base);  // script events in it can add to g_moves: m (a reference) stays valid
    m.pending -= kStepSeconds;
    ++steps;
  }
  if (m.pending > kStepSeconds) m.pending = 0;  // far behind (a hitch): don't catch up
  auto trace = [&](float t) {
    const int32_t budget = REXCVAR_GET(fight_move_trace);
    if (g_traced >= budget) return;
    ++g_traced;
    const Pose now = ReadPose(base, pose_at);
    REXLOG_INFO("move_trace: {:08X} phys {} dt {:.2f} steps {} pending {:.1f} t {:.2f} loc {:.1f} {:.1f} {:.1f} "
                "vel {:.0f} {:.0f} {:.0f} rot {} moved {:.1f} {}{}",
                pawn, int(base[pawn + 0x5C]), dt * 1000.0f, steps, m.pending * 1000.0f, t, Float(now.w[0]),
                Float(now.w[1]), Float(now.w[2]), Float(Load32(base, pawn + 0xF0)), Float(Load32(base, pawn + 0xF4)),
                Float(Load32(base, pawn + 0xF8)), int32_t(now.w[4]) & 0xFFFF, moved, what,
                m.smoothing ? (m.turning ? " smooth+turn" : " smooth") : "");
  };
  if (!smooth) {
    trace(-1);
    return;
  }
  if (steps) {
    m.from = before;
    m.to = ReadPose(base, pose_at);
    m.turning = !m.smoothing || m.turning;  // a fresh start tries the rotation again
    m.smoothing = true;
  }
  if (!m.smoothing) {
    trace(-1);
    return;
  }
  // Shown one step behind: the last step's start, on to its end as the next step's time comes.
  const float t = m.pending <= 0 ? 0.0f : (m.pending >= kStepSeconds ? 1.0f : m.pending / kStepSeconds);
  Pose shown = Lerp(m.from, m.to, t);
  const Pose now = ReadPose(base, pose_at);
  if (!m.turning) std::memcpy(&shown.w[3], &now.w[3], 12);  // the rotation as it is
  m.shown = MovePawn(ctx, base, pawn, shown, m.turning);
  trace(t);
  // Now and then: how often the engine moved them, for the log.
  {
    const auto clock = std::chrono::steady_clock::now();
    if (g_report_at.time_since_epoch().count() == 0) g_report_at = clock;
    const float seconds = std::chrono::duration<float>(clock - g_report_at).count();
    if (seconds >= 10.0f) {
      REXLOG_INFO("scripted_moves: smoothing: {} moves in the last {:.0f} s, {} refused by the engine (set directly), "
                  "{} carried over (moved a little by something else)",
                  g_smooth_moves, seconds, g_smooth_refused, g_smooth_carried);
      g_smooth_moves = g_smooth_refused = g_smooth_carried = 0;
      g_report_at = clock;
    }
  }
}
}  // namespace

// fight_move_trace's watch: performPhysics with the watched pawns' movement measured around it.
extern "C" REX_FUNC(sub_82CBD298) {
  const uint32_t pawn = ctx.r3.u32;
  Watch* w = nullptr;
  if (!g_watch.empty()) {
    const auto it = g_watch.find(pawn);
    if (it != g_watch.end()) {
      if (Load32(base, pawn + 0x30) != it->second.object_class || it->second.left <= 0) {
        g_watch.erase(it);
      } else {
        w = &it->second;
      }
    }
  }
  if (!w) {
    ++g_in_phys;
    Physics(ctx, base);
    --g_in_phys;
    return;
  }
  const float dt = float(ctx.f1.f64);
  const Pose before = ReadPose(base, pawn + kLocation);
  const float vx = Float(Load32(base, pawn + 0xF0)), vy = Float(Load32(base, pawn + 0xF4));
  const int phys = base[pawn + 0x5C];
  ++g_in_phys;
  Physics(ctx, base);
  --g_in_phys;
  // g_watch may have grown in it (script events): look the pawn up again.
  const auto it = g_watch.find(pawn);
  if (it == g_watch.end()) return;
  Watch& v = it->second;
  const Pose after = ReadPose(base, pawn + kLocation);
  const float dx = Float(after.w[0]) - Float(before.w[0]), dy = Float(after.w[1]) - Float(before.w[1]),
              dz = Float(after.w[2]) - Float(before.w[2]);
  const float d = std::sqrt(dx * dx + dy * dy + dz * dz);
  v.left -= dt;
  v.since += dt;
  ++v.frames;
  v.phys += d;
  if (d > v.phys_max) v.phys_max = d;
  if (d > 0) ++v.phys_calls;
  if (d > kBigMove) v.frames_left = kFramesAfterBig;
  if (d > kBigMove && g_traced < REXCVAR_GET(fight_move_trace)) {
    ++g_traced;
    REXLOG_INFO("move_watch: {:08X} BIG physics move {:.1f} ({:.1f} {:.1f} {:.1f}) in dt {:.2f} ms, phys {} -> {}, "
                "vel {:.0f} {:.0f} -> {:.0f} {:.0f}",
                pawn, d, dx, dy, dz, dt * 1000.0f, phys, int(base[pawn + 0x5C]), vx, vy,
                Float(Load32(base, pawn + 0xF0)), Float(Load32(base, pawn + 0xF4)));
  }
  if (v.frames_left > 0 && g_traced < REXCVAR_GET(fight_move_trace)) {
    v.frames_left -= dt;
    if (!v.mesh_looked) {  // the pawn's SkeletalMeshComponent (by its class's name), and triples near the Location
      v.mesh_looked = true;
      for (uint32_t off = 0x100; off < 0x800 && !v.mesh; off += 4) {
        // Only real UObjects get their class's name asked (asking the game for a non-object's name crashed it,
        // 18 Dec): a vtable in the image, a class whose class's class is itself (UClass's class is UClass).
        const uint32_t c = Load32(base, pawn + off);
        if (!InHeap(c) || !Readable(base, c, 0x620)) continue;
        const uint32_t vt = Load32(base, c), cls_obj = Load32(base, c + 0x30);
        if (vt < kImageLo || vt >= kImageHi || !InHeap(cls_obj) || !Readable(base, cls_obj, 0x40)) continue;
        const uint32_t meta = Load32(base, cls_obj + 0x30);
        if (!InHeap(meta) || !Readable(base, meta, 0x40) || Load32(base, meta + 0x30) != meta) continue;
        const uint32_t cvt = Load32(base, cls_obj);
        if (cvt < kImageLo || cvt >= kImageHi) continue;
        // On a copy of the context, below the caller's stack: asking runs game code, and performPhysics' caller
        // carries on with ctx after this returns (with ctx itself, it crashed in the frame after, 18 Dec).
        PPCContext tmp = ctx;
        tmp.r1.u32 = (ctx.r1.u32 - 0x800) & ~0xFu;
        const std::string cls = tbc::prompts::ObjectPathName(tmp, base, cls_obj);
        if (cls.find("SkeletalMeshComponent") != std::string::npos) {
          v.mesh = c;
          REXLOG_INFO("move_watch: {:08X} mesh {:08X} at +{:X} ({})", pawn, c, off, cls);
        }
      }
      if (v.mesh) {
        std::string found;
        int n = 0;
        for (uint32_t off = 0x40; off < 0x600 && n < 3; off += 4) {
          bool close = true, zero = true;
          for (int i = 0; i < 3; ++i) {
            const float f = Float(Load32(base, v.mesh + off + 4 * i)), l = Float(after.w[i]);
            if (!(std::fabs(f - l) < 300.0f)) close = false;
            if (f != 0) zero = false;
          }
          if (close && !zero) {
            v.triple_at[n++] = int(off);
            found += " +" + std::to_string(off);
            off += 8;
          }
        }
        REXLOG_INFO("move_watch: {:08X} mesh triples near the Location at{}", pawn, found);
      }
    }
    ++g_traced;
    std::string mesh;
    for (int k = 0; k < 3 && v.mesh; ++k) {
      if (v.triple_at[k] < 0) continue;
      char part[64];
      const uint32_t a = v.mesh + uint32_t(v.triple_at[k]);
      std::snprintf(part, sizeof part, " | m%d %.1f %.1f %.1f", k, Float(Load32(base, a)), Float(Load32(base, a + 4)),
                    Float(Load32(base, a + 8)));
      mesh += part;
    }
    REXLOG_INFO("move_frame: {:08X} dt {:.2f} phys {:.1f} loc {:.1f} {:.1f} {:.1f} vel {:.0f} {:.0f} acc {:.0f} {:.0f}{}",
                pawn, dt * 1000.0f, d, Float(after.w[0]), Float(after.w[1]), Float(after.w[2]),
                Float(Load32(base, pawn + 0xF0)), Float(Load32(base, pawn + 0xF4)), Float(Load32(base, pawn + 0xFC)),
                Float(Load32(base, pawn + 0x100)), mesh);
  }
  if (v.since >= kWatchReport && g_traced < REXCVAR_GET(fight_move_trace)) {
    ++g_traced;
    std::string callers;
    for (const auto& [lr, dist] : v.by_caller) {
      char part[32];
      std::snprintf(part, sizeof part, " %08X:%.1f", lr, dist);
      callers += part;
    }
    REXLOG_INFO("move_watch: {:08X} {:.2f} s, {} frames: physics {:.1f} in {} calls (max {:.1f}), others {:.1f}{} "
                "| loc {:.0f} {:.0f} vel {:.0f} {:.0f} phys {}",
                pawn, v.since, v.frames, v.phys, v.phys_calls, v.phys_max, v.ext, callers, Float(after.w[0]),
                Float(after.w[1]), Float(Load32(base, pawn + 0xF0)), Float(Load32(base, pawn + 0xF4)),
                int(base[pawn + 0x5C]));
    v.since = v.phys = v.phys_max = v.ext = 0;
    v.frames = v.phys_calls = 0;
    v.by_caller.clear();
  }
}

// fight_move_trace's watch: the other movers. A watched pawn moved by AActor::Move (sub_82C903B0), UWorld::MoveActor
// (sub_82DE9350) or UWorld::FarMoveActor (sub_82DF75C8) outside its physics: the distance, added up per caller (the
// moving function's caller's caller, the saved LR up the guest stack's back chain); a big one logged at once.
namespace {
void WatchMover(PPCContext& ctx, uint8_t* base, uint32_t actor, const char* how,
                void (*call)(PPCContext&, uint8_t*)) {
  Watch* w = nullptr;
  if (!g_watch.empty() && !g_in_phys && InHeap(actor)) {
    const auto it = g_watch.find(actor);
    if (it != g_watch.end()) w = &it->second;
  }
  if (!w) {
    call(ctx, base);
    return;
  }
  const uint32_t lr1 = uint32_t(ctx.lr), sp = ctx.r1.u32;
  const uint32_t sp2 = InHeap(sp) ? Load32(base, sp) : 0;
  const uint32_t lr2 = InHeap(sp2) ? Load32(base, sp2 - 8) : 0;
  const Pose before = ReadPose(base, actor + kLocation);
  call(ctx, base);
  const auto it = g_watch.find(actor);
  if (it == g_watch.end()) return;
  const Pose after = ReadPose(base, actor + kLocation);
  const float dx = Float(after.w[0]) - Float(before.w[0]), dy = Float(after.w[1]) - Float(before.w[1]),
              dz = Float(after.w[2]) - Float(before.w[2]);
  const float d = std::sqrt(dx * dx + dy * dy + dz * dz);
  if (d <= 0) return;
  it->second.ext += d;
  it->second.by_caller[lr1] += d;
  if (d > kBigMove) it->second.frames_left = kFramesAfterBig;
  if (d > kBigMove && g_traced < REXCVAR_GET(fight_move_trace)) {
    ++g_traced;
    REXLOG_INFO("move_watch: {:08X} BIG move {:.1f} ({:.1f} {:.1f} {:.1f}) by {} from {:08X} < {:08X}", actor, d, dx,
                dy, dz, how, lr1, lr2);
  }
}
}  // namespace

extern "C" REX_FUNC(sub_82C903B0) {
  const bool was = g_in_move;
  g_in_move = true;
  WatchMover(ctx, base, ctx.r3.u32, "Move", __imp__sub_82C903B0);
  g_in_move = was;
}
extern "C" REX_FUNC(sub_82DE9350) {
  if (g_in_move) {
    __imp__sub_82DE9350(ctx, base);
    return;
  }
  WatchMover(ctx, base, ctx.r4.u32, "MoveActor", __imp__sub_82DE9350);
}
extern "C" REX_FUNC(sub_82DF75C8) {
  if (g_in_move) {
    __imp__sub_82DF75C8(ctx, base);
    return;
  }
  WatchMover(ctx, base, ctx.r4.u32, "FarMoveActor", __imp__sub_82DF75C8);
}

// fight_lineup_rate (19 Dec 2026): the fight's line-up, sub_826A2128 (this = a fighter's fight component, its Owner
// at +0x38 the fighter): from the distance between two anchors (+168 in this component and the opponent's), it moves
// the fighter (AActor::Move) to that distance from the opponent along the line between them. Its caller (sub_826B0408)
// runs it every frame, and above 30 FPS it pushed Bourne harder the higher the frame rate (traced 18 Dec, early in the
// lone-marine fight, per half second: up to 67 units at 30 FPS, 73 at 60, 166 at 144): the slide back at the start of
// a fight. It places the fighter (it doesn't add a step), so a call left out loses nothing: the next one places him.
// Here it can run at most fight_lineup_rate times a second per fighter. Tested at 30 (19 Dec, 144 FPS): no change, the
// line-up still moved Bourne as far (172 units in half a second): the gap it closes grows with time, not with its
// calls. So the default is 0 (every frame). With fight_move_trace, each call on a watched fighter is logged: the
// distance it aims for (between the anchors), the actual distance before and after, and the anchors.
namespace {
std::unordered_map<uint32_t, std::chrono::steady_clock::time_point> g_lineup_last;
uint32_t g_lineup_runs = 0, g_lineup_skipped = 0;
std::chrono::steady_clock::time_point g_lineup_report{};
}  // namespace

// The line-up with fight_move_trace's log line around it: r3 = this fighter's component (anchor at +168, Owner at
// +0x38: Location at Owner +216), r4 = the opponent seen from its +16 part (its Location at r4 +200), r5 = the
// opponent's component (anchor at +168).
namespace {
float Dist(const float* a, const float* b) {
  return std::sqrt((a[0] - b[0]) * (a[0] - b[0]) + (a[1] - b[1]) * (a[1] - b[1]) + (a[2] - b[2]) * (a[2] - b[2]));
}
float Dist2(const float* a, const float* b) {  // on the ground (x, y)
  return std::sqrt((a[0] - b[0]) * (a[0] - b[0]) + (a[1] - b[1]) * (a[1] - b[1]));
}
void LineUp(PPCContext& ctx, uint8_t* base, uint32_t owner) {
  const auto w = g_watch.find(owner);
  const uint32_t self = ctx.r3.u32, opp = ctx.r4.u32, other = ctx.r5.u32;
  if (w == g_watch.end() || g_traced >= REXCVAR_GET(fight_move_trace) || !Readable(base, self + 168, 12) ||
      !Readable(base, other + 168, 12) || !Readable(base, opp + 200, 12)) {
    __imp__sub_826A2128(ctx, base);
    return;
  }
  float a[3], b[3], o[3], before[3], after[3];
  for (int i = 0; i < 3; ++i) {
    a[i] = Float(Load32(base, self + 168 + 4 * i));
    b[i] = Float(Load32(base, other + 168 + 4 * i));
    o[i] = Float(Load32(base, opp + 200 + 4 * i));
    before[i] = Float(Load32(base, owner + kLocation + 4 * i));
  }
  __imp__sub_826A2128(ctx, base);
  for (int i = 0; i < 3; ++i) after[i] = Float(Load32(base, owner + kLocation + 4 * i));
  ++g_traced;
  REXLOG_INFO("move_lineup: {:08X} target {:.1f} (ground {:.1f}), was {:.1f}, now {:.1f}, moved {:.1f} | anchors "
              "{:.1f} {:.1f} {:.1f} / {:.1f} {:.1f} {:.1f} | opponent {:.1f} {:.1f}",
              owner, Dist(a, b), Dist2(a, b), Dist(before, o), Dist(after, o), Dist(before, after), a[0], a[1], a[2],
              b[0], b[1], b[2], o[0], o[1]);
}
}  // namespace

extern "C" REX_FUNC(sub_826A2128) {
  const int32_t rate = REXCVAR_GET(fight_lineup_rate);
  const uint32_t owner = Readable(base, ctx.r3.u32 + 0x38, 4) ? Load32(base, ctx.r3.u32 + 0x38) : 0;
  if (rate <= 0 || !owner) {
    if (owner) {
      LineUp(ctx, base, owner);
    } else {
      __imp__sub_826A2128(ctx, base);
    }
    return;
  }
  const auto now = std::chrono::steady_clock::now();
  auto& last = g_lineup_last[owner];
  const float since = std::chrono::duration<float>(now - last).count();
  if (last.time_since_epoch().count() != 0 && since < 1.0f / float(rate) - kSlack) {
    ++g_lineup_skipped;
    ctx.r3.u64 = 1;  // as AActor::Move's result (its caller doesn't look)
  } else {
    last = now;
    ++g_lineup_runs;
    LineUp(ctx, base, owner);
  }
  if (g_lineup_report.time_since_epoch().count() == 0) g_lineup_report = now;
  if (std::chrono::duration<float>(now - g_lineup_report).count() >= 10.0f) {
    REXLOG_INFO("scripted_moves: fight line-up: {} runs, {} left out in the last 10 s (at most {} a second)",
                g_lineup_runs, g_lineup_skipped, rate);
    g_lineup_runs = g_lineup_skipped = 0;
    g_lineup_report = now;
    if (g_lineup_last.size() > 64) g_lineup_last.clear();
  }
}
