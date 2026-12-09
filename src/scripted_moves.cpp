// tbc - scripted moves at any frame rate (--scripted_move_steps, on).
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

#include "generated/default/tbc_pch.h"

#include "scripted_moves.h"

#include <cstdint>
#include <string>
#include <unordered_map>

#include <rex/cvar.h>
#include <rex/logging.h>

#include "prompts.h"

REXCVAR_DEFINE_BOOL(scripted_move_steps, true, "Game",
                    "Scripted moves (Kismet Play Animation: the boat fight's jumps in mission 2) run their physics in "
                    "33 ms steps as at the original 30 FPS (off: the frame's own steps, which can throw an enemy off "
                    "the support ship above 30 FPS)");

REX_EXTERN(__imp__sub_82CBD298);  // APawn::performPhysics(DeltaSeconds)

namespace {

constexpr float kStepSeconds = 1.0f / 30.0f - 0.0005f;  // a 30 FPS frame passes straight through
constexpr float kHoldSeconds = 4.0f;                    // after the last OnPlayAnimation

uint32_t Load32(const uint8_t* base, uint32_t addr) {
  const uint8_t* p = base + addr;
  return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
}

bool InHeap(uint32_t a) { return a >= 0x40000000 && a < 0x80000000 && !(a & 3); }

struct Move {
  uint32_t object_class = 0;
  float left = 0;     // seconds of the move still to run
  float pending = 0;  // seconds saved up, not yet run
};

// Game thread only (ProcessEvent and the pawns' physics both run on it).
std::unordered_map<uint32_t, Move> g_moves;          // pawn ->
std::unordered_map<uint32_t, bool> g_play_animation;  // UFunction -> is OnPlayAnimation
int g_logged = 0;

}  // namespace

namespace tbc::scripted {

void OnProcessEvent(PPCContext& ctx, uint8_t* base) {
  if (!REXCVAR_GET(scripted_move_steps)) return;
  const uint32_t object = ctx.r3.u32, function = ctx.r4.u32;
  if (!InHeap(object) || !InHeap(function)) return;
  auto it = g_play_animation.find(function);
  if (it == g_play_animation.end()) {
    const std::string name = tbc::prompts::ObjectPathName(ctx, base, function);
    const size_t at = name.find_last_of(".:");
    it = g_play_animation.emplace(function, name.compare(at == std::string::npos ? 0 : at + 1, std::string::npos,
                                                         "OnPlayAnimation") == 0)
             .first;
  }
  if (!it->second) return;
  const uint32_t pawn = Load32(base, object + 0x1B0);  // Controller.Pawn
  if (!InHeap(pawn)) return;
  Move& m = g_moves[pawn];
  m.object_class = Load32(base, pawn + 0x30);
  m.left = kHoldSeconds;
  if (g_logged < 5) {
    ++g_logged;
    REXLOG_INFO("scripted_moves: pawn {:08X} in a scripted move: its physics in 33 ms steps for {:.0f} s", pawn,
                kHoldSeconds);
  }
}

}  // namespace tbc::scripted

extern "C" REX_FUNC(sub_82CBD298) {
  if (g_moves.empty() || !REXCVAR_GET(scripted_move_steps)) {
    __imp__sub_82CBD298(ctx, base);
    return;
  }
  const uint32_t pawn = ctx.r3.u32;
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
  const float dt = float(ctx.f1.f64);
  m.pending += dt;
  m.left -= dt;
  if (m.left <= 0) {  // the move is over: run what's saved up, then the frame's own steps again
    ctx.f1.f64 = m.pending;
    g_moves.erase(it);
    __imp__sub_82CBD298(ctx, base);
    return;
  }
  if (m.pending < kStepSeconds) return;  // saved up: this pawn doesn't move this frame
  ctx.f1.f64 = m.pending;
  m.pending = 0;
  __imp__sub_82CBD298(ctx, base);
}
