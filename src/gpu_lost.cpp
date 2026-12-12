// tbc - when the graphics driver resets, say so and close.
//
// A GPU hang (a command the GPU can't finish, a fault in a shader or a capture hook) makes Windows reset the driver
// (TDR: the screen goes black for a second or two). The game's connection to the GPU is gone after that: the
// presenter's vkQueueSubmit fails, it recreates the swap chain and fails again, hundreds of times a second
// ("VulkanPresenter: Failed to submit command buffers"), while the game keeps running behind a frozen or black
// window. Players took it for a crash or a hang (a report of 27 Nov: 17,887 of those lines over three runs, each at
// the same scene; the swap chain re-creation took 1.9-2.7 s, the driver reset).
//
// This watches the log for those failures. 30 within 3 seconds means the device is gone: it logs that, writes
// logs\crash-<pid>.txt beside tbc.exe (the launcher's Save crash report takes the newest crash file), shows a
// message saying what happened and what to try, and ends the process (shutting down normally can hang on a lost
// device). The message and the file are in English, like the logs.
//
// The crash file also lists what the renderer logged just before: the last pipelines it built during play
// ("gfx native: pipeline built during play ...", with how long before the reset) and its last running totals
// ("gfx native: frame N: ... built during play ..."), since a pipeline built shortly before the reset was there in
// every report so far (9 Dec 2026). The renderer logs only its first 100 such pipelines by name; after that the
// totals still show how many were built near the end.
//
// And what the driver said (10 Dec): when the renderer sees the device lost it asks the driver for its fault report
// (VK_EXT_device_fault) and, with BOTS_GFX_CRASH_DIAG=1, which draw the GPU last started and finished (NVIDIA
// checkpoints), and logs it as "gfx native: GPU fault: ..." (native-plugin patch 0039, SDK patch 0022).
//
// And NVIDIA Aftermath's dump (12 Dec, with the checks on and its DLL beside tbc.exe; aftermath.cpp): before writing
// the crash file this waits (up to 8 s) for the driver to finish it, and the file gets what it found.

#include "gpu_lost.h"

#include "aftermath.h"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <deque>
#include <filesystem>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>
#include <vector>
#include <thread>

#include <rex/logging.h>
#include <spdlog/sinks/base_sink.h>
#include <spdlog/spdlog.h>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <unistd.h>
#endif

namespace tbc::gpu_lost {
namespace {

constexpr std::string_view kSubmitFailed = "Failed to submit command buffers";  // VulkanPresenter
constexpr size_t kFailures = 30;
constexpr auto kWindow = std::chrono::seconds(3);
constexpr std::string_view kPipelineBuilt = "pipeline built during play";  // gfx native, each (first 100)
constexpr std::string_view kTotals = "gfx native: frame ";                // gfx native, every 10 s
constexpr std::string_view kFault = "gfx native: GPU fault: ";            // gfx native, after the device is lost
constexpr size_t kFaultLinesKept = 40;
constexpr size_t kPipelinesKept = 20;
constexpr size_t kTotalsKept = 3;

struct Line {
  std::chrono::steady_clock::time_point when;
  std::string text;
};
// What the renderer logged last, as the crash file lists it (newest last).
struct Recent {
  std::deque<Line> pipelines, totals, fault;
};

constexpr char kTitle[] = "The Bourne Conspiracy";
constexpr char kMessage[] =
    "The graphics driver stopped responding and Windows reset it, so the game can't show any more frames. "
    "It will close now.\n\n"
    "This usually comes from a tool hooked into the game's graphics (OBS game capture, recording or performance "
    "overlays) or from a renderer problem at one particular scene.\n\n"
    "Things to try:\n"
    "  - Launcher, Graphics tab: set Render threads to 1.\n"
    "  - Close OBS (or turn off its game capture) and other overlays.\n"
    "  - Update your graphics driver.\n\n"
    "To report it: launcher, Game setup tab, Save crash report.";

std::atomic<bool> g_triggered{false};

std::filesystem::path LogsFolder() {
#ifdef _WIN32
  wchar_t exe[MAX_PATH];
  const DWORD n = GetModuleFileNameW(nullptr, exe, MAX_PATH);
  if (n == 0 || n == MAX_PATH) return {};
  return std::filesystem::path(exe).parent_path() / "logs";
#else
  std::error_code ec;
  const auto exe = std::filesystem::read_symlink("/proc/self/exe", ec);
  return ec ? std::filesystem::path() : exe.parent_path() / "logs";
#endif
}

void WriteRecent(FILE* f, const Recent& recent, std::chrono::steady_clock::time_point reset) {
  auto ago = [&](const Line& l) { return std::chrono::duration<double>(reset - l.when).count(); };
  std::fprintf(f, "\nLast pipelines built during play before the reset (newest first; the renderer names only its "
                  "first 100):\n");
  if (recent.pipelines.empty()) std::fprintf(f, "  (none logged)\n");
  for (auto it = recent.pipelines.rbegin(); it != recent.pipelines.rend(); ++it) {
    std::fprintf(f, "  %6.1f s before: %s\n", ago(*it), it->text.c_str());
  }
  std::fprintf(f, "\nWhat the graphics driver reported:\n");
  if (recent.fault.empty()) std::fprintf(f, "  (nothing yet; see game.log for \"GPU fault\")\n");
  for (const Line& l : recent.fault) {
    const size_t at = l.text.find(kFault);
    std::fprintf(f, "  %s\n", at == std::string::npos ? l.text.c_str() : l.text.c_str() + at + kFault.size());
  }
  std::fprintf(f, "\nThe renderer's last totals (every 10 s; compare \"built during play\"):\n");
  if (recent.totals.empty()) std::fprintf(f, "  (none logged)\n");
  for (auto it = recent.totals.rbegin(); it != recent.totals.rend(); ++it) {
    std::fprintf(f, "  %6.1f s before: %s\n", ago(*it), it->text.c_str());
  }
}

void WriteReport(size_t failures, const Recent& recent, std::chrono::steady_clock::time_point reset) {
  const auto folder = LogsFolder();
  if (folder.empty()) return;
  std::error_code ec;
  std::filesystem::create_directories(folder, ec);
#ifdef _WIN32
  const unsigned long pid = GetCurrentProcessId();
#else
  const unsigned long pid = static_cast<unsigned long>(getpid());
#endif
  const auto path = folder / ("crash-" + std::to_string(pid) + ".txt");
#ifdef _WIN32
  FILE* f = _wfopen(path.c_str(), L"w");
#else
  FILE* f = std::fopen(path.c_str(), "w");
#endif
  if (!f) return;
  std::fprintf(f,
               "GPU device lost: the graphics driver stopped responding and was reset (TDR).\n"
               "The presenter failed to submit %zu frames within 3 seconds; the game closed itself.\n"
               "See game.log around the first \"VulkanPresenter: Failed to submit command buffers\".\n\n%s\n",
               failures, kMessage);
  WriteRecent(f, recent, reset);
  tbc::aftermath::WriteReport(f);
  std::fclose(f);
}

void Close(size_t failures, Recent recent, std::chrono::steady_clock::time_point reset) {
  REXLOG_CRITICAL(
      "GPU stopped responding: the graphics driver was reset (TDR) and the presenter failed {} times in 3 s. The "
      "game can't draw any more and closes now (logs\\crash-<pid>.txt written).",
      failures);
  tbc::aftermath::WaitForDump(8000);  // NVIDIA's crash dump, when on: its findings go in the file
  spdlog::apply_all([](const std::shared_ptr<spdlog::logger>& l) { l->flush(); });
  WriteReport(failures, recent, reset);
#ifdef _WIN32
  MessageBoxA(nullptr, kMessage, kTitle, MB_OK | MB_ICONERROR | MB_TOPMOST | MB_SETFOREGROUND | MB_SYSTEMMODAL);
  TerminateProcess(GetCurrentProcess(), 3);
#else
  std::fprintf(stderr, "%s\n\n%s\n", kTitle, kMessage);
  std::_Exit(3);
#endif
}

class Watcher final : public spdlog::sinks::base_sink<std::mutex> {
 protected:
  void sink_it_(const spdlog::details::log_msg& msg) override {
    if (g_triggered.load(std::memory_order_relaxed)) return;
    const std::string_view text(msg.payload.data(), msg.payload.size());
    if (text.find(kFault) != std::string_view::npos) {  // the renderer's device-lost report (error level)
      if (recent_.fault.size() < kFaultLinesKept) recent_.fault.push_back({std::chrono::steady_clock::now(), std::string(text)});
      return;
    }
    if (msg.level < spdlog::level::err) {
      Keep(text);
      return;
    }
    if (text.find(kSubmitFailed) == std::string_view::npos) return;
    const auto now = std::chrono::steady_clock::now();
    failures_.push_back(now);
    while (!failures_.empty() && now - failures_.front() > kWindow) failures_.pop_front();
    if (failures_.size() < kFailures || g_triggered.exchange(true)) return;
    // Not from here: this runs inside the logger (its lock held), and the message box waits for the player.
    std::thread(Close, failures_.size(), recent_, failures_.front()).detach();
  }
  void flush_() override {}

 private:
  // The renderer's lines the crash file lists (info level, so seen here before the failures).
  void Keep(std::string_view text) {
    std::deque<Line>* into = nullptr;
    size_t keep = 0;
    if (text.find(kPipelineBuilt) != std::string_view::npos && text.find(kTotals) == std::string_view::npos) {
      into = &recent_.pipelines, keep = kPipelinesKept;
    } else if (text.find(kTotals) != std::string_view::npos && text.find("built during play") != std::string_view::npos) {
      into = &recent_.totals, keep = kTotalsKept;
    }
    if (!into) return;
    into->push_back({std::chrono::steady_clock::now(), std::string(text)});
    if (into->size() > keep) into->pop_front();
  }

  std::deque<std::chrono::steady_clock::time_point> failures_;
  Recent recent_;
};

}  // namespace

void Install() { rex::AddSink(std::make_shared<Watcher>()); }

}  // namespace tbc::gpu_lost
