// Audio options (user, 7 Dec: from the 007 port's src/audio_options.cpp, unchanged but for the namespace): all in the
// SDK's output stage, after the game's own mix, so nothing here depends on the disc or the edition.
//
// The 360 mixes in 5.1 (fl fr fc lf bl br). The SDK plays that as it is on a device with more than two channels and
// folds it to stereo otherwise (rex/audio/downmix.h: StereoFold for the fold, SurroundMix for 5.1, one output gain).
//
// --speakers: auto (as the SDK decides from Windows' speaker setup), stereo (the standard fold, even on a surround
//   device with the 007 port's SDK patch 0038, audio_stereo_output, which Bourne's SDK doesn't have yet: a
//   surround device then stays 5.1, and the log says so), headphones (the same, with the rear channels quieter and
//   the centre a little louder, as sound that came from behind is the most tiring on headphones).
// --dialogue_boost: the centre channel, where the game puts most speech, stays as loud and the rest goes quieter.
// --background_mute: silent while the window doesn't have the focus (alt-tab), back when it does. The game keeps
//   running and its sound keeps playing underneath, so nothing is out of step when it comes back.

#include <string>

#include <rex/audio/downmix.h>
#include <rex/cvar.h>
#include <rex/logging.h>

#include "audio_options.h"

REXCVAR_DEFINE_STRING(speakers, "auto", "Audio", "Speaker setup: auto, stereo or headphones")
    .allowed({"auto", "stereo", "headphones"});
REXCVAR_DEFINE_BOOL(dialogue_boost, false, "Audio", "Speech clearer: the centre channel kept, the rest quieter");
REXCVAR_DEFINE_BOOL(background_mute, true, "Audio", "Mute while the game window doesn't have the focus");

REXCVAR_DECLARE(bool, audio_mute);  // the SDK's (src/audio/sdl/sdl_audio_driver.cpp)

namespace tbc::audio {
namespace {
bool g_user_mute = false;  // --audio_mute as started: background_mute never unmutes that
}

void Setup() {
  g_user_mute = REXCVAR_GET(audio_mute);
  const std::string speakers = REXCVAR_GET(speakers);
  const bool fold = speakers == "stereo" || speakers == "headphones";
  const bool boost = REXCVAR_GET(dialogue_boost);

  // Before the runtime opens the sound device (OnPreSetup), as the driver chooses fold or 5.1 there. By name: an SDK
  // without patch 0038 doesn't have it, and then a surround device keeps 5.1.
  if (fold && !rex::cvar::SetFlagByName("audio_stereo_output", "true")) {
    REXLOG_WARN("audio: speakers={} but this SDK has no audio_stereo_output; a surround device stays 5.1", speakers);
  }

  // The stereo fold. Fronts are 1.0 by definition; scale = 1/(1 + centre) as the SDK's default, so a mono centre
  // can't clip. Defaults (ITU-R BS.775): centre and rears -3 dB, LFE left out.
  rex::audio::StereoFold f;
  if (speakers == "headphones") {
    f.center = 0.85f;    // -1.4 dB
    f.surround = 0.5f;   // -6 dB
  }
  if (boost) {
    f.center = 1.41f;    // +3 dB: 6 dB over the fronts compared with the default
    f.surround = 0.5f;
  }
  f.scale = 1.0f / (1.0f + f.center);
  rex::audio::SetStereoFold(f);

  // 5.1 as it is, unless dialogue boost: the centre stays where it was and the rest 3 dB quieter (rears and LFE 6 dB),
  // through the output gain, as the fronts can't be weighted on their own.
  if (boost) {
    rex::audio::SurroundMix m;
    m.center = 1.41f;
    m.surround = 0.71f;
    m.lfe = 0.71f;
    rex::audio::SetSurroundMix(m);
    rex::audio::SetOutputGain(0.71f);
  }
  REXLOG_INFO("audio: speakers={} dialogue_boost={} background_mute={}", speakers, boost,
              REXCVAR_GET(background_mute));
}

void FocusChanged(bool focused) {
  if (!REXCVAR_GET(background_mute)) return;
  // Read by the sound thread at each block (5.3 ms); a bool, so a plain write is enough.
  REXCVAR_SET(audio_mute, g_user_mute || !focused);
}

}  // namespace tbc::audio
