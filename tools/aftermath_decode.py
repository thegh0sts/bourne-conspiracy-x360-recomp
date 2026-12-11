#!/usr/bin/env python3
"""Decode an NVIDIA Nsight Aftermath GPU crash dump (crash-<pid>.nv-gpudmp) to JSON, without Nsight Graphics.

  py -3 tools\\aftermath_decode.py DUMP [--dll GFSDK_Aftermath_Lib.x64.dll] [--spirv DIR] [--out FILE]

The game (src/aftermath.cpp) already writes the dump's headline findings into the crash file; this asks the same
NVIDIA library for everything the dump holds (GFSDK_Aftermath_GpuCrashDump_GenerateJSON, all info): the faulted warps,
the active warps and the instruction each was on, the page fault, and the shaders. With --spirv (a folder of the
renderer's SPIR-V, written with BOTS_DUMP_SPIRV=<folder>: <microcode hash>-<modification>.spv) the library can map
the faulting instruction offsets onto the SPIR-V of those shaders.

Windows only (the DLL). Needs the Aftermath SDK's GFSDK_Aftermath_Lib.x64.dll: the one beside tbc.exe will do. The
types and calls below follow the SDK 2026.3 headers (GFSDK_Aftermath_Version_API 0x21B), declared here because the
headers aren't redistributable.
"""
import argparse
import ctypes
import glob
import json
import os
import sys
from ctypes import POINTER, byref, c_char_p, c_uint32, c_uint64, c_void_p

VERSION_API = 0x21B
ALL_INFO = 0x3FFF          # GFSDK_Aftermath_GpuCrashDumpDecoderFlags_ALL_INFO
UTF8_OUTPUT = 0x2          # GFSDK_Aftermath_GpuCrashDumpFormatterFlags_UTF8_OUTPUT


def ok(result):
    return (result & 0xFFF00000) != 0xBAD00000


class ShaderBinaryHash(ctypes.Structure):
    _fields_ = [("hash", c_uint64)]


class SpirvCode(ctypes.Structure):
    _fields_ = [("pData", c_void_p), ("size", c_uint32)]


SetData = ctypes.CFUNCTYPE(None, c_void_p, c_uint32)
ShaderLookupCb = ctypes.CFUNCTYPE(None, POINTER(ShaderBinaryHash), SetData, c_void_p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dump", help="crash-<pid>.nv-gpudmp")
    ap.add_argument("--dll", help="GFSDK_Aftermath_Lib.x64.dll (default: beside the dump's tbc.exe, then this folder)")
    ap.add_argument("--spirv", help="folder of the renderer's .spv files (BOTS_DUMP_SPIRV)")
    ap.add_argument("--out", help="output JSON (default: the dump's name with .json)")
    args = ap.parse_args()

    if sys.platform != "win32":
        sys.exit("Windows only: the Aftermath library is a Windows DLL.")
    dll_path = args.dll
    if not dll_path:
        here = os.path.dirname(os.path.abspath(args.dump))
        for candidate in (os.path.join(here, "..", "GFSDK_Aftermath_Lib.x64.dll"),
                          os.path.join(here, "GFSDK_Aftermath_Lib.x64.dll"),
                          os.path.join(os.getcwd(), "GFSDK_Aftermath_Lib.x64.dll")):
            if os.path.isfile(candidate):
                dll_path = candidate
                break
    if not dll_path or not os.path.isfile(dll_path):
        sys.exit("GFSDK_Aftermath_Lib.x64.dll not found: pass --dll")
    lib = ctypes.CDLL(os.path.abspath(dll_path))

    lib.GFSDK_Aftermath_GpuCrashDump_CreateDecoder.argtypes = [c_uint32, c_void_p, c_uint32, POINTER(c_void_p)]
    lib.GFSDK_Aftermath_GpuCrashDump_CreateDecoder.restype = c_uint32
    lib.GFSDK_Aftermath_GpuCrashDump_DestroyDecoder.argtypes = [c_void_p]
    lib.GFSDK_Aftermath_GpuCrashDump_DestroyDecoder.restype = c_uint32
    lib.GFSDK_Aftermath_GpuCrashDump_GenerateJSON.argtypes = [c_void_p, c_uint32, c_uint32, c_void_p, ShaderLookupCb,
                                                              c_void_p, c_void_p, POINTER(c_uint32)]
    lib.GFSDK_Aftermath_GpuCrashDump_GenerateJSON.restype = c_uint32
    lib.GFSDK_Aftermath_GpuCrashDump_GetJSON.argtypes = [c_void_p, c_uint32, c_char_p]
    lib.GFSDK_Aftermath_GpuCrashDump_GetJSON.restype = c_uint32
    lib.GFSDK_Aftermath_GetShaderHashSpirv.argtypes = [c_uint32, POINTER(SpirvCode), POINTER(ShaderBinaryHash)]
    lib.GFSDK_Aftermath_GetShaderHashSpirv.restype = c_uint32

    # The renderer's SPIR-V, by Aftermath's hash, for mapping instruction offsets onto it.
    spirv = {}  # hash -> (bytes, file name)
    if args.spirv:
        files = glob.glob(os.path.join(args.spirv, "*.spv"))
        for path in files:
            data = open(path, "rb").read()
            buf = ctypes.create_string_buffer(data, len(data))
            code = SpirvCode(ctypes.cast(buf, c_void_p), len(data))
            h = ShaderBinaryHash()
            if ok(lib.GFSDK_Aftermath_GetShaderHashSpirv(VERSION_API, byref(code), byref(h))):
                spirv[h.hash] = (data, os.path.basename(path))
        print(f"{len(spirv)} of {len(files)} SPIR-V files hashed from {args.spirv}")

    looked_up = []
    keep = []  # buffers handed to the library must stay alive

    @ShaderLookupCb
    def shader_lookup(p_hash, set_data, _user):
        h = p_hash.contents.hash
        found = spirv.get(h)
        looked_up.append((h, found[1] if found else None))
        if found:
            buf = ctypes.create_string_buffer(found[0], len(found[0]))
            keep.append(buf)
            set_data(ctypes.cast(buf, c_void_p), len(found[0]))

    dump = open(args.dump, "rb").read()
    dump_buf = ctypes.create_string_buffer(dump, len(dump))
    decoder = c_void_p()
    r = lib.GFSDK_Aftermath_GpuCrashDump_CreateDecoder(VERSION_API, ctypes.cast(dump_buf, c_void_p), len(dump),
                                                       byref(decoder))
    if not ok(r):
        sys.exit(f"CreateDecoder failed: 0x{r:X}")
    size = c_uint32()
    r = lib.GFSDK_Aftermath_GpuCrashDump_GenerateJSON(decoder, ALL_INFO, UTF8_OUTPUT, None, shader_lookup, None, None,
                                                      byref(size))
    if not ok(r):
        sys.exit(f"GenerateJSON failed: 0x{r:X}")
    out = ctypes.create_string_buffer(size.value)
    r = lib.GFSDK_Aftermath_GpuCrashDump_GetJSON(decoder, size.value, out)
    lib.GFSDK_Aftermath_GpuCrashDump_DestroyDecoder(decoder)
    if not ok(r):
        sys.exit(f"GetJSON failed: 0x{r:X}")
    text = out.value.decode("utf-8", "replace")
    out_path = args.out or os.path.splitext(args.dump)[0] + ".json"
    try:
        text = json.dumps(json.loads(text), indent=2)
    except ValueError:
        pass
    open(out_path, "w", encoding="utf-8").write(text)
    print(f"wrote {out_path} ({len(text) // 1024} KB)")
    for h, name in looked_up:
        print(f"  shader {h:016X}: {name or 'no SPIR-V given'}")


if __name__ == "__main__":
    main()
