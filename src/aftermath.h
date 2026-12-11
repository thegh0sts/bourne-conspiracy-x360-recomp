// tbc - NVIDIA Nsight Aftermath GPU crash dumps (Windows, with Graphics crash checks on).
#pragma once

#include <cstdio>

namespace tbc::aftermath {

// With BOTS_GFX_CRASH_DIAG=1 and GFSDK_Aftermath_Lib.x64.dll beside tbc.exe: turns on NVIDIA's GPU crash dumps for
// Vulkan. Must run before the Vulkan device is created (OnPostInitLogging). Logs what it did; does nothing otherwise.
void Install();

// After a GPU reset: waits (up to the given milliseconds) for the driver to finish the dump, so the crash file can
// say what it found. Returns at once when Aftermath isn't on.
void WaitForDump(unsigned milliseconds);

// Writes the "What NVIDIA Aftermath found" section of the crash file (nothing when Aftermath isn't on).
void WriteReport(std::FILE* f);

}  // namespace tbc::aftermath
