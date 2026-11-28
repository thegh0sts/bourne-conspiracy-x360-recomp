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

#include "gpu_lost.h"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <deque>
#include <filesystem>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>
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

constexpr char kTitle[] = "The Bourne Conspiracy";
constexpr char kMessage[] =
    "The graphics driver stopped responding and Windows reset it, so the game can't show any more frames. "
    "It will close now.\n\n"
    "This usually comes from a tool hooked into the game's graphics (OBS game capture, recording or performance "
    "overlays) or from a renderer problem at one particular scene.\n\n"
    "Things to try:\n"
    "  - Launcher, Graphics tab: turn off Second render thread.\n"
    "  - Close OBS (or turn off its game capture) and other overlays.\n"
    "  - Update your graphics driver.\n\n"
    "To report it: launcher, Game files tab, Save crash report.";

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

void WriteReport(size_t failures) {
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
  std::fclose(f);
}

void Close(size_t failures) {
  REXLOG_CRITICAL(
      "GPU stopped responding: the graphics driver was reset (TDR) and the presenter failed {} times in 3 s. The "
      "game can't draw any more and closes now (logs\\crash-<pid>.txt written).",
      failures);
  spdlog::apply_all([](const std::shared_ptr<spdlog::logger>& l) { l->flush(); });
  WriteReport(failures);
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
    if (msg.level < spdlog::level::err || g_triggered.load(std::memory_order_relaxed)) return;
    const std::string_view text(msg.payload.data(), msg.payload.size());
    if (text.find(kSubmitFailed) == std::string_view::npos) return;
    const auto now = std::chrono::steady_clock::now();
    failures_.push_back(now);
    while (!failures_.empty() && now - failures_.front() > kWindow) failures_.pop_front();
    if (failures_.size() < kFailures || g_triggered.exchange(true)) return;
    // Not from here: this runs inside the logger (its lock held), and the message box waits for the player.
    std::thread(Close, failures_.size()).detach();
  }
  void flush_() override {}

 private:
  std::deque<std::chrono::steady_clock::time_point> failures_;
};

}  // namespace

void Install() { rex::AddSink(std::make_shared<Watcher>()); }

}  // namespace tbc::gpu_lost
