// tbc - Discord Rich Presence (0.4.0; from the 007 port's of 13 Dec): --discord_presence (on),
// --discord_app_id.
//
// While Discord runs on the PC, the player's profile shows the mission and the difficulty, in the game's own words:
// the game tells Xbox LIVE its rich presence with XUserSetContext (presence mode in X_CONTEXT_PRESENCE 0x8001: 0 idle,
// 1 single player "{c1} {c0}"; the difficulty in context 0, the level in context 1), which the SDK keeps (SDK patch
// 0026, presence::Contexts); the texts are the title's own presence strings in the game's language
// (src/discord_strings.h, made from the XLAST and string tables by tools/make_discord_strings.py; Russian from the
// Russian disc's). Discord shows the mission on the first line and the difficulty under it.
//
// Discord's local RPC: a named pipe \\.\pipe\discord-ipc-N on Windows, a Unix socket discord-ipc-N under
// $XDG_RUNTIME_DIR (or TMPDIR, /tmp) elsewhere. Frames are an opcode and a length (little-endian 32-bit each) and
// JSON: a handshake {"v":1,"client_id":...}, then SET_ACTIVITY commands. Without Discord, or with it closed later,
// the thread just tries again every 15 s; nothing else changes. Closing the game closes the pipe, and Discord clears
// the activity.

#include "discord_presence.h"
#include "discord_strings.h"

#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <ctime>
#include <map>
#include <string>
#include <thread>

#include <rex/cvar.h>
#include <rex/kernel/xam/apps/xgi_app.h>
#include <rex/logging.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#else
#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <cstdlib>
#endif

REXCVAR_DEFINE_BOOL(discord_presence, true, "Discord",
                    "Show the mission you're playing on your Discord profile while Discord is running");
// The Discord application "The Bourne Conspiracy" (made 14 Dec; Rich Presence art asset "logo").
REXCVAR_DEFINE_STRING(discord_app_id, "1581925370423156748", "Discord",
                      "The Discord application the activity is shown as (its Application ID)");

namespace tbc::discord {

namespace {

std::atomic<bool> g_started{false};

// English, German, French, Spanish, Italian, Russian: the columns of discord_strings.h.
int Language() {
  switch (rex::cvar::Query<uint32_t>("user_language")) {  // XLanguage
    case 3: return 1;   // German
    case 4: return 2;   // French
    case 5: return 3;   // Spanish
    case 6: return 4;   // Italian
    case 12: return 5;  // Russian
    default: return 0;
  }
}

template <size_t N>
const char* Lookup(const Text (&table)[N], const std::map<uint32_t, uint32_t>& ctx, uint32_t id, int lang) {
  auto it = ctx.find(id);
  if (it == ctx.end() || it->second >= N) return nullptr;
  const char* text = table[it->second][lang];
  return text && *text ? text : nullptr;
}

// The game's title in its language (the box's: the XLAST's title string).
constexpr const char* kTitle[6] = {"The Bourne Conspiracy", "Das Bourne Komplott", "Mémoire dans la Peau",
                                   "La Conspiración Bourne", "The Bourne Conspiracy", "Конспирация Борна"};

struct Activity {
  std::string details, state;
  bool operator==(const Activity&) const = default;
};

std::string Trim(std::string s) {
  const size_t a = s.find_first_not_of(' ');
  const size_t b = s.find_last_not_of(' ');
  return a == std::string::npos ? std::string() : s.substr(a, b - a + 1);
}

Activity Current() {
  const int lang = Language();
  const auto ctx = rex::kernel::xam::apps::presence::Contexts();
  Activity a;
  auto mode = ctx.find(0x00008001);  // X_CONTEXT_PRESENCE
  auto level = ctx.find(1);
  // Single player (mode 1) in a mission: the mission, and the difficulty under it ("on Agent"). Otherwise (no
  // presence yet, idle, the front end): the menus.
  if (mode != ctx.end() && mode->second == 1 && level != ctx.end() && level->second != 0) {
    const char* mission = Lookup(kLevels, ctx, 1, lang);
    const char* difficulty = Lookup(kDifficulties, ctx, 0, lang);
    a.details = mission ? mission : kLevels[0][lang];
    a.state = difficulty ? Trim(difficulty) : std::string();
    return a;
  }
  a.details = kLevels[0][lang];  // "Menus"
  return a;
}

std::string Json(const std::string& s) {
  std::string out = "\"";
  for (unsigned char c : s) {
    if (c == '"' || c == '\\') out += '\\', out += char(c);
    else if (c < 0x20) out += ' ';
    else out += char(c);
  }
  return out + "\"";
}

// One connection to Discord's IPC.
class Pipe {
 public:
  ~Pipe() { Close(); }

  bool Open() {
#ifdef _WIN32
    for (int n = 0; n < 10; ++n) {
      const std::wstring name = L"\\\\.\\pipe\\discord-ipc-" + std::to_wstring(n);
      h_ = CreateFileW(name.c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, 0, nullptr);
      if (h_ != INVALID_HANDLE_VALUE) return true;
    }
    h_ = INVALID_HANDLE_VALUE;
    return false;
#else
    const char* dirs[] = {std::getenv("XDG_RUNTIME_DIR"), std::getenv("TMPDIR"), std::getenv("TMP"),
                          std::getenv("TEMP"), "/tmp"};
    const char* subdirs[] = {"", "/app/com.discordapp.Discord", "/snap.discord"};
    for (const char* dir : dirs) {
      if (!dir) continue;
      for (const char* sub : subdirs) {
        for (int n = 0; n < 10; ++n) {
          const std::string path = std::string(dir) + sub + "/discord-ipc-" + std::to_string(n);
          sockaddr_un addr{};
          addr.sun_family = AF_UNIX;
          if (path.size() >= sizeof(addr.sun_path)) continue;
          std::memcpy(addr.sun_path, path.c_str(), path.size() + 1);
          fd_ = socket(AF_UNIX, SOCK_STREAM, 0);
          if (fd_ < 0) return false;
          if (connect(fd_, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) == 0) return true;
          close(fd_);
          fd_ = -1;
        }
      }
    }
    return false;
#endif
  }

  void Close() {
#ifdef _WIN32
    if (h_ != INVALID_HANDLE_VALUE) CloseHandle(h_);
    h_ = INVALID_HANDLE_VALUE;
#else
    if (fd_ >= 0) close(fd_);
    fd_ = -1;
#endif
  }

  bool Send(uint32_t op, const std::string& json) {
    std::string frame(8, '\0');
    const uint32_t len = uint32_t(json.size());
    for (int i = 0; i < 4; ++i) frame[i] = char(op >> (8 * i)), frame[4 + i] = char(len >> (8 * i));
    frame += json;
    return Write(frame.data(), frame.size());
  }

  // Reads one reply frame (Discord answers every command), up to 3 s; its JSON in out.
  bool Receive(std::string* out) {
    uint8_t header[8];
    if (!Read(header, 8)) return false;
    const uint32_t len = header[4] | header[5] << 8 | header[6] << 16 | uint32_t(header[7]) << 24;
    if (len > (1u << 20)) return false;
    out->assign(len, '\0');
    return len == 0 || Read(out->data(), len);
  }

 private:
  bool Write(const char* p, size_t n) {
#ifdef _WIN32
    DWORD done = 0;
    return WriteFile(h_, p, DWORD(n), &done, nullptr) && done == n;
#else
    while (n) {
      const ssize_t w = send(fd_, p, n, MSG_NOSIGNAL);
      if (w <= 0) return false;
      p += w, n -= size_t(w);
    }
    return true;
#endif
  }

  bool Read(void* dst, size_t n) {
    auto* p = static_cast<char*>(dst);
#ifdef _WIN32
    const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(3);
#endif
    while (n) {
#ifdef _WIN32
      DWORD avail = 0;
      if (!PeekNamedPipe(h_, nullptr, 0, nullptr, &avail, nullptr)) return false;
      if (!avail) {
        if (std::chrono::steady_clock::now() > until) return false;
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
        continue;
      }
      DWORD got = 0;
      if (!ReadFile(h_, p, DWORD(n < avail ? n : avail), &got, nullptr) || !got) return false;
#else
      pollfd pfd{fd_, POLLIN, 0};
      if (poll(&pfd, 1, 3000) <= 0) return false;
      const ssize_t got = recv(fd_, p, n, 0);
      if (got <= 0) return false;
#endif
      p += got, n -= size_t(got);
    }
    return true;
  }

#ifdef _WIN32
  HANDLE h_ = INVALID_HANDLE_VALUE;
#else
  int fd_ = -1;
#endif
};

uint32_t ProcessId() {
#ifdef _WIN32
  return GetCurrentProcessId();
#else
  return uint32_t(getpid());
#endif
}

void Run(std::string app_id) {
  const int64_t start = int64_t(std::time(nullptr));
  Pipe pipe;
  bool connected = false;
  Activity sent;
  auto last_send = std::chrono::steady_clock::time_point{};
  int nonce = 0;
  for (;;) {
    if (!connected) {
      if (pipe.Open()) {
        std::string reply;
        if (pipe.Send(0, "{\"v\":1,\"client_id\":" + Json(app_id) + "}") && pipe.Receive(&reply) &&
            reply.find("READY") != std::string::npos) {
          connected = true;
          sent = {};
          REXLOG_INFO("discord: connected");
        } else {
          REXLOG_WARN("discord: Discord didn't accept the connection: {}", reply.substr(0, 200));
          pipe.Close();
        }
      }
      if (!connected) {
        std::this_thread::sleep_for(std::chrono::seconds(15));
        continue;
      }
    }
    const Activity now = Current();
    const auto t = std::chrono::steady_clock::now();
    if (!(now == sent) || t - last_send > std::chrono::seconds(60)) {
      std::string activity = "{\"details\":" + Json(now.details);
      if (!now.state.empty()) activity += ",\"state\":" + Json(now.state);
      activity += ",\"timestamps\":{\"start\":" + std::to_string(start) +
                  "},\"assets\":{\"large_image\":\"logo\",\"large_text\":" + Json(kTitle[Language()]) + "}}";
      std::string json = "{\"cmd\":\"SET_ACTIVITY\",\"args\":{\"pid\":" + std::to_string(ProcessId()) +
                         ",\"activity\":" + activity + "},\"nonce\":\"" + std::to_string(++nonce) + "\"}";
      std::string reply;
      if (!pipe.Send(1, json) || !pipe.Receive(&reply)) {
        REXLOG_INFO("discord: disconnected");
        pipe.Close();
        connected = false;
        continue;
      }
      if (reply.find("\"evt\":\"ERROR\"") != std::string::npos) {
        REXLOG_WARN("discord: activity refused: {}", reply.substr(0, 200));
      } else if (!(now == sent)) {
        REXLOG_INFO("discord: {} / {}", now.details, now.state);
      }
      sent = now;
      last_send = t;
    }
    std::this_thread::sleep_for(std::chrono::seconds(2));
  }
}

}  // namespace

void Start() {
  if (g_started.exchange(true)) return;
  if (!REXCVAR_GET(discord_presence)) {
    REXLOG_INFO("discord: off (--discord_presence)");
    return;
  }
  std::string app_id = REXCVAR_GET(discord_app_id);
  if (app_id.empty()) {
    REXLOG_INFO("discord: no application ID (--discord_app_id), so no activity");
    return;
  }
  std::thread(Run, std::move(app_id)).detach();
}

}  // namespace tbc::discord
