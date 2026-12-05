#!/usr/bin/env python3
"""Fail-closed audit that the iOS source uses static ARM64 code, not JIT."""
from pathlib import Path

root = Path("upstream")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit("FAIL: " + message)


memory = (root / "android/host/memory.c").read_text(encoding="utf-8")
start = memory.index("static int host_prot(uint32_t protect)")
end = memory.index("static int valid_protect", start)
host_prot = memory[start:end]
require("case PAGE_EXECUTE_: case PAGE_EXECUTE_READ_: return PROT_READ;" in host_prot,
        "guest executable protection must remain read-only on the host")
require("PROT_EXEC" not in memory and "MAP_JIT" not in memory,
        "guest memory path contains executable/JIT mapping flags")

for relative in (
    "android/host/guest_jmp.c",
    "android/host/sims2_fast.c",
    "android/host/core.c",
    "android/host/main.c",
    "android/host/system.c",
):
    source = (root / relative).read_text(encoding="utf-8")
    require("PROT_EXEC" not in source and "MAP_JIT" not in source,
            relative + " contains executable/JIT memory flags")

vk = (root / "android/render/s2r_vkdriver.c").read_text(encoding="utf-8")
vk_start = vk.index("PFN_vkGetInstanceProcAddr s2r_vk_open")
vk_end = vk.index("/* PanVK:", vk_start)
vk_open = vk[vk_start:vk_end]
require("#if defined(VOID_IOS_APP)" in vk_open and "#else" in vk_open,
        "iOS Vulkan loader must have a distinct static MoltenVK branch")
vk_ios = vk_open.split("#if defined(VOID_IOS_APP)", 1)[1].split("#else", 1)[0]
require("return vkGetInstanceProcAddr;" in vk_ios,
        "iOS Vulkan loader does not bind the statically linked MoltenVK entry point")
require("dlopen(" not in vk_ios and "dlsym(" not in vk_ios,
        "iOS Vulkan loader still attempts Android dynamic-library loading")

tex = (root / "android/host/d3d9_texcache.c").read_text(encoding="utf-8")
tex_start = tex.index("static int load_codec(void)")
tex_end = tex.index("const uint8_t *d3d_texcache_encode", tex_start)
load_codec = tex[tex_start:tex_end]
require("#if defined(__APPLE__)" in load_codec and "#else" in load_codec,
        "iOS texture codec must use a static-link branch")
apple_codec = load_codec.split("#if defined(__APPLE__)", 1)[1].split("#else", 1)[0]
require("encoder = s2texconv_encode_rgba;" in apple_codec and
        "decoder = s2texconv_decode_dxt;" in apple_codec,
        "iOS texture cache does not bind the statically linked codec")
require("dlopen(" not in apple_codec and "dlsym(" not in apple_codec,
        "iOS texture cache still attempts to load an Android .so")

print("PASS: guest executable pages are never mapped PROT_EXEC; no MAP_JIT path exists")
print("PASS: generated ARM64 code is static; iOS Vulkan and texture codecs use linked symbols, not Android dlopen")
