// tbc - NVIDIA Nsight Aftermath GPU crash dumps (Windows, with Graphics crash checks on).
//
// Why (12 Dec 2026): RTX 50-series players get a GPU reset at fixed spots (the Paris car chase, the yacht's submarine
// button), on three cards and every setting. The driver's own report (VK_EXT_device_fault, renderer patch 0039) says
// a shader read address 0, and our draw markers (patch 0040) narrow it to ~24 draws in flight, but not which shader or
// what that address should have been. RTX 40 cards don't crash, and Vulkan's validation layer finds nothing.
// Aftermath is NVIDIA's own crash dump: the driver snapshots the GPU when it faults and hands it to us.
//
// What this does, only with BOTS_GFX_CRASH_DIAG=1 (the launcher's Graphics crash checks) and only when
// GFSDK_Aftermath_Lib.x64.dll is beside tbc.exe:
//   - before the Vulkan device exists, GFSDK_Aftermath_EnableGpuCrashDumps for Vulkan (the device also needs
//     VK_NV_device_diagnostics_config, which SDK patch 0022 enables with the same switch);
//   - the renderer hands us each shader's SPIR-V as it makes it (tbc_aftermath_shader, exported from tbc.exe;
//     renderer patch 0041), and we keep Aftermath's hash of it with the renderer's name (vs/ps microcode hash, or
//     one of its own shaders);
//   - on a GPU crash the driver calls OnDump: the dump goes to logs\crash-<pid>.nv-gpudmp (the launcher's Save crash
//     report takes every crash-<pid>.* file; Nsight Graphics opens it), and we decode the page fault (the address,
//     the resource it belongs to, or none) and the shaders that were running, by name;
//   - gpu_lost waits for that (WaitForDump) and puts it in the crash file (WriteReport).
//
// NVIDIA's SDK licence lets us ship the DLL with the game but not its headers, and this repository is public: so
// the few types and functions used here are declared below with the same layout as the SDK's 2026.3 headers
// (GFSDK_Aftermath_Version_API 0x21B), and the DLL is loaded at run time. Without the DLL, or with the checks off,
// nothing here runs.

#include "aftermath.h"

#include <atomic>
#include <chrono>
#include <cinttypes>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

#include <rex/logging.h>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

namespace tbc::aftermath {
namespace {

#ifdef _WIN32

// --- The SDK's types, same layout (GFSDK_Aftermath_Defines.h / _GpuCrashDump.h / _GpuCrashDumpDecoding.h). ---
using Result = uint32_t;
constexpr uint32_t kVersionApi = 0x21B;  // GFSDK_Aftermath_Version_API, SDK 2026.3 (2.27)
constexpr uint32_t kWatchVulkan = 0x2;   // GFSDK_Aftermath_GpuCrashDumpWatchedApiFlags_Vulkan
constexpr uint32_t kAppName = 0x1, kAppVersion = 0x2;  // GFSDK_Aftermath_GpuCrashDumpDescriptionKey_*
inline bool Succeeded(Result r) { return (r & 0xFFF00000u) != 0xBAD00000u; }

enum Status : uint32_t { kNotStarted, kCollecting, kCollectingFailed, kInvokingCallback, kFinished, kUnknown };

struct DecoderT;
using Decoder = DecoderT*;

union Bool32 {
  bool value;
  uint32_t align;
};

struct PageFaultInfo {
  uint64_t faultingGpuVA;
  uint32_t faultType, accessType, engine, client;
  uint32_t resourceInfoCount;
};

struct ResourceInfo {
  uint64_t gpuVa;
  uint64_t size;
  uint32_t width, height, depth, mipLevels;
  uint32_t format;  // VkFormat
  uint64_t apiResource;  // VkImage or VkBuffer (stale if destroyed)
  char debugName[128];
  Bool32 bIsBufferHeap, bIsStaticTextureHeap, bIsRenderTargetOrDepthStencilViewHeap, bPlacedResource;
  Bool32 bWasDestroyed;
  uint32_t residency;
  uint32_t createDestroyTickCount;
  uint64_t createTick, destroyTick, lastMakeResidentTick, lastEvictTick;
};

struct ShaderInfo {
  uint64_t shaderHash;
  uint64_t shaderDebugInfoUid;
  Bool32 isInternal;
  uint32_t shaderType;
};

struct ShaderBinaryHash {
  uint64_t hash;
};

struct SpirvCode {
  union {
    const void* pData;
    uint64_t align;
  };
  uint32_t size;
};

static_assert(sizeof(PageFaultInfo) == 32);
static_assert(sizeof(ShaderInfo) == 24);
static_assert(sizeof(SpirvCode) == 16);

using AddDescription = void(__cdecl*)(uint32_t key, const char* value);
using DumpCb = void(__cdecl*)(const void* dump, uint32_t size, void* user);
using DebugInfoCb = void(__cdecl*)(const void* info, uint32_t size, void* user);
using DescriptionCb = void(__cdecl*)(AddDescription add, void* user);
using ResolveMarkerCb = void*;  // unused (null)

struct Api {
  Result(__cdecl* EnableGpuCrashDumps)(uint32_t, uint32_t, uint32_t, DumpCb, DebugInfoCb, DescriptionCb,
                                       ResolveMarkerCb, void*) = nullptr;
  Result(__cdecl* GetCrashDumpStatus)(Status*) = nullptr;
  Result(__cdecl* CreateDecoder)(uint32_t, const void*, uint32_t, Decoder*) = nullptr;
  Result(__cdecl* DestroyDecoder)(Decoder) = nullptr;
  Result(__cdecl* GetPageFaultInfo)(Decoder, PageFaultInfo*) = nullptr;
  Result(__cdecl* GetPageFaultResourceInfo)(Decoder, uint32_t, ResourceInfo*) = nullptr;
  Result(__cdecl* GetActiveShadersInfoCount)(Decoder, uint32_t*) = nullptr;
  Result(__cdecl* GetActiveShadersInfo)(Decoder, uint32_t, ShaderInfo*) = nullptr;
  Result(__cdecl* GetShaderHashForShaderInfo)(Decoder, const ShaderInfo*, ShaderBinaryHash*) = nullptr;
  Result(__cdecl* GetShaderHashSpirv)(uint32_t, const SpirvCode*, ShaderBinaryHash*) = nullptr;
};

Api g_api;
std::atomic<bool> g_on{false};
std::atomic<bool> g_dumped{false};  // OnDump has finished (report filled in)

std::mutex g_mutex;  // the shader names and the report
std::unordered_map<uint64_t, std::string> g_shaders;  // Aftermath binary hash -> the renderer's name
std::vector<std::string> g_report;

std::filesystem::path ExeFolder() {
  wchar_t exe[MAX_PATH];
  const DWORD n = GetModuleFileNameW(nullptr, exe, MAX_PATH);
  if (n == 0 || n == MAX_PATH) return {};
  return std::filesystem::path(exe).parent_path();
}

const char* FaultTypeName(uint32_t v) {
  switch (v) {
    case 1: return "address translation error (no memory mapped there)";
    case 2: return "illegal access";
    default: return "unknown fault type";
  }
}
const char* AccessName(uint32_t v) {
  switch (v) {
    case 1: return "read";
    case 2: return "write";
    case 3: return "atomic";
    default: return "unknown access";
  }
}
const char* EngineName(uint32_t v) {
  static const char* const names[] = {"unknown", "graphics", "graphics/compute", "display", "copy engine",
                                      "video decoder", "video encoder", "other"};
  return v < std::size(names) ? names[v] : "?";
}
const char* ClientName(uint32_t v) {
  static const char* const names[] = {"unknown",          "host interface",        "front end",
                                      "primitive distributor", "graphics processing cluster (shaders)",
                                      "polymorph engine", "raster engine",         "2D rasterizer",
                                      "render output unit (ROP)", "texture processing cluster (texture/memory reads)",
                                      "copy engine",      "video decoder",         "video encoder",
                                      "other"};
  return v < std::size(names) ? names[v] : "?";
}
const char* ResidencyName(uint32_t v) {
  switch (v) {
    case 1: return "fully resident";
    case 2: return "evicted";
    case 3: return "memory freed";
    case 4: return "memory unbound";
    default: return "residency unknown";
  }
}
const char* ShaderTypeName(uint32_t v) {
  switch (v) {
    case 1: return "vertex";
    case 4: return "geometry";
    case 5: return "fragment";
    case 6: return "compute";
    default: return "other";
  }
}

void Decode(const void* dump, uint32_t size, std::vector<std::string>& out) {
  Decoder decoder = nullptr;
  if (const Result r = g_api.CreateDecoder(kVersionApi, dump, size, &decoder); !Succeeded(r) || !decoder) {
    out.push_back(fmt::format("couldn't decode the dump (0x{:X}); open it in Nsight Graphics", r));
    return;
  }
  // The page fault: where, what kind, and what (if anything) lives at that address.
  PageFaultInfo fault{};
  if (Succeeded(g_api.GetPageFaultInfo(decoder, &fault))) {
    out.push_back(fmt::format("page fault: {} at GPU address 0x{:016X}: {}; engine {}, unit {}",
                              AccessName(fault.accessType), fault.faultingGpuVA, FaultTypeName(fault.faultType),
                              EngineName(fault.engine), ClientName(fault.client)));
    if (fault.resourceInfoCount) {
      std::vector<ResourceInfo> resources(fault.resourceInfoCount);
      if (Succeeded(g_api.GetPageFaultResourceInfo(decoder, fault.resourceInfoCount, resources.data()))) {
        for (const ResourceInfo& r : resources) {
          out.push_back(fmt::format(
              "  resource there: handle 0x{:X} (VkImage or VkBuffer) at 0x{:016X}, {} bytes, {}x{}x{}, {} mips, "
              "VkFormat {}, {}{}{}",
              r.apiResource, r.gpuVa, r.size, r.width, r.height,
              r.depth, r.mipLevels, r.format, ResidencyName(r.residency),
              r.bWasDestroyed.value ? ", ALREADY DESTROYED" : "",
              r.debugName[0] ? fmt::format(", name \"{}\"", r.debugName) : std::string()));
        }
      }
    } else {
      out.push_back("  no resource at that address (nothing was ever there: a null or never-bound address)");
    }
  } else {
    out.push_back("no page fault in the dump (a hang or another kind of error)");
  }
  // The shaders that were running, named where the renderer told us about them.
  uint32_t count = 0;
  if (Succeeded(g_api.GetActiveShadersInfoCount(decoder, &count)) && count) {
    std::vector<ShaderInfo> shaders(count);
    if (Succeeded(g_api.GetActiveShadersInfo(decoder, count, shaders.data()))) {
      out.push_back(fmt::format("shaders running at the fault: {}", count));
      std::lock_guard lock(g_mutex);
      for (const ShaderInfo& s : shaders) {
        ShaderBinaryHash binary{};
        std::string name = "not one the renderer named";
        if (Succeeded(g_api.GetShaderHashForShaderInfo(decoder, &s, &binary))) {
          if (auto it = g_shaders.find(binary.hash); it != g_shaders.end()) name = it->second;
        }
        out.push_back(fmt::format("  {} shader {:016X}{}: {}", ShaderTypeName(s.shaderType), binary.hash,
                                  s.isInternal.value ? " (driver-internal)" : "", name));
      }
    }
  } else {
    out.push_back("no shaders were running at the fault");
  }
  g_api.DestroyDecoder(decoder);
}

void __cdecl OnDump(const void* dump, uint32_t size, void*) {
  std::vector<std::string> report;
  // The raw dump, for Nsight Graphics.
  const auto folder = ExeFolder() / "logs";
  std::error_code ec;
  std::filesystem::create_directories(folder, ec);
  const auto path = folder / ("crash-" + std::to_string(GetCurrentProcessId()) + ".nv-gpudmp");
  if (FILE* f = _wfopen(path.c_str(), L"wb")) {
    std::fwrite(dump, 1, size, f);
    std::fclose(f);
    report.push_back(fmt::format("dump saved: logs\\{} ({} KB)", path.filename().string(), size / 1024));
  }
  Decode(dump, size, report);
  for (const std::string& line : report) REXLOG_ERROR("Nsight Aftermath: {}", line);
  {
    std::lock_guard lock(g_mutex);
    g_report = std::move(report);
  }
  g_dumped.store(true, std::memory_order_release);
}

void __cdecl OnDescription(AddDescription add, void*) {
  add(kAppName, "The Bourne Conspiracy PC");
#ifdef TBC_VERSION
  add(kAppVersion, TBC_VERSION);
#endif
}

template <typename F>
bool Load(HMODULE dll, F& fn, const char* name) {
  fn = reinterpret_cast<F>(reinterpret_cast<void*>(GetProcAddress(dll, name)));
  return fn != nullptr;
}

#endif  // _WIN32

}  // namespace

void Install() {
#ifdef _WIN32
  const char* diag = std::getenv("BOTS_GFX_CRASH_DIAG");
  if (!diag || *diag != '1') return;
  const auto path = ExeFolder() / "GFSDK_Aftermath_Lib.x64.dll";
  HMODULE dll = LoadLibraryW(path.c_str());
  if (!dll) {
    REXLOG_INFO("Nsight Aftermath: GFSDK_Aftermath_Lib.x64.dll isn't beside tbc.exe; GPU crash dumps off");
    return;
  }
  bool ok = Load(dll, g_api.EnableGpuCrashDumps, "GFSDK_Aftermath_EnableGpuCrashDumps") &&
            Load(dll, g_api.GetCrashDumpStatus, "GFSDK_Aftermath_GetCrashDumpStatus") &&
            Load(dll, g_api.CreateDecoder, "GFSDK_Aftermath_GpuCrashDump_CreateDecoder") &&
            Load(dll, g_api.DestroyDecoder, "GFSDK_Aftermath_GpuCrashDump_DestroyDecoder") &&
            Load(dll, g_api.GetPageFaultInfo, "GFSDK_Aftermath_GpuCrashDump_GetPageFaultInfo") &&
            Load(dll, g_api.GetPageFaultResourceInfo, "GFSDK_Aftermath_GpuCrashDump_GetPageFaultResourceInfo") &&
            Load(dll, g_api.GetActiveShadersInfoCount, "GFSDK_Aftermath_GpuCrashDump_GetActiveShadersInfoCount") &&
            Load(dll, g_api.GetActiveShadersInfo, "GFSDK_Aftermath_GpuCrashDump_GetActiveShadersInfo") &&
            Load(dll, g_api.GetShaderHashForShaderInfo, "GFSDK_Aftermath_GetShaderHashForShaderInfo") &&
            Load(dll, g_api.GetShaderHashSpirv, "GFSDK_Aftermath_GetShaderHashSpirv");
  if (!ok) {
    REXLOG_WARN("Nsight Aftermath: GFSDK_Aftermath_Lib.x64.dll is missing functions (an older or newer SDK?); "
                "GPU crash dumps off");
    return;
  }
  const Result r = g_api.EnableGpuCrashDumps(kVersionApi, kWatchVulkan, 0, OnDump, nullptr, OnDescription, nullptr,
                                             nullptr);
  if (!Succeeded(r)) {
    // 0xBAD00001: the DLL is from another SDK version; 0xBAD00016 (or similar): turned off in the registry
    // (HKCU\Software\NVIDIA Corporation\Nsight Aftermath); an AMD/Intel GPU or an old driver also fails here.
    REXLOG_WARN("Nsight Aftermath: GFSDK_Aftermath_EnableGpuCrashDumps failed (0x{:X}); GPU crash dumps off", r);
    return;
  }
  g_on.store(true, std::memory_order_release);
  REXLOG_INFO("Nsight Aftermath: GPU crash dumps on (Graphics crash checks); a GPU crash writes "
              "logs\\crash-<pid>.nv-gpudmp and its findings go in the crash file");
#endif
}

void WaitForDump(unsigned milliseconds) {
#ifdef _WIN32
  if (!g_on.load(std::memory_order_acquire)) return;
  const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(milliseconds);
  Status status = kNotStarted;
  while (std::chrono::steady_clock::now() < until) {
    if (g_dumped.load(std::memory_order_acquire)) return;
    if (!Succeeded(g_api.GetCrashDumpStatus(&status))) return;
    if (status == kCollectingFailed || status == kUnknown) return;
    if (status == kFinished) return;
    // kNotStarted too: the driver may not have noticed yet when the presenter gives up first.
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
  }
  REXLOG_WARN("Nsight Aftermath: no dump after {} ms (status {})", milliseconds, uint32_t(status));
#else
  (void)milliseconds;
#endif
}

void WriteReport(std::FILE* f) {
#ifdef _WIN32
  if (!g_on.load(std::memory_order_acquire)) return;
  std::fprintf(f, "\nWhat NVIDIA Aftermath found (Graphics crash checks):\n");
  std::lock_guard lock(g_mutex);
  if (g_report.empty()) {
    Status status = kUnknown;
    g_api.GetCrashDumpStatus(&status);
    std::fprintf(f, "  no dump from the driver (status %u)\n", uint32_t(status));
    return;
  }
  for (const std::string& line : g_report) std::fprintf(f, "  %s\n", line.c_str());
  std::fprintf(f, "  (%zu shaders named by the renderer)\n", g_shaders.size());
#else
  (void)f;
#endif
}

}  // namespace tbc::aftermath

// The renderer (renderer patch 0041) finds this in tbc.exe and calls it for each shader module it makes, with its
// SPIR-V and its name ("vs 6CFA37A69BF83933", "own fragment shader: transfer SRC 0 DST 0", ...). With Aftermath on
// we keep Aftermath's hash of it, so the crash file can name the shaders that were running. Thread-safe; cheap
// (returns at once) when Aftermath is off.
extern "C"
#ifdef _WIN32
    __declspec(dllexport)
#endif
    void tbc_aftermath_shader(const void* spirv, uint32_t bytes, const char* name) {
#ifdef _WIN32
  using namespace tbc::aftermath;
  if (!g_on.load(std::memory_order_acquire) || !spirv || !bytes || !name) return;
  SpirvCode code{};
  code.pData = spirv;
  code.size = bytes;
  ShaderBinaryHash hash{};
  if (!Succeeded(g_api.GetShaderHashSpirv(kVersionApi, &code, &hash))) return;
  size_t named = 0;
  {
    std::lock_guard lock(g_mutex);
    g_shaders.try_emplace(hash.hash, name);
    named = g_shaders.size();
  }
  // Once, so a log shows the renderer's names arrive (renderer patch 0041): the crash file needs them.
  if (named == 1) REXLOG_INFO("Nsight Aftermath: the renderer names its shaders (first: {})", name);
#else
  (void)spirv, (void)bytes, (void)name;
#endif
}
