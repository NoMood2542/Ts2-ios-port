#!/usr/bin/env python3
"""Compile-only Apple iOS SDK probes; does not compile the game engine."""
from pathlib import Path
import subprocess

def run(args):
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run(args, check=True)

sdk = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], text=True).strip()
clang = ["xcrun", "--sdk", "iphoneos", "clang", "-target", "arm64-apple-ios16.0",
         "-isysroot", sdk, "-ffixed-x18", "-Wall", "-Werror", "-fsyntax-only"]
clangxx = ["xcrun", "--sdk", "iphoneos", "clang++", "-target", "arm64-apple-ios16.0",
           "-isysroot", sdk, "-ffixed-x18", "-std=c++17", "-Wall", "-Werror",
           "-fsyntax-only", "-fobjc-arc"]
run(clang + ["ios/probes/darwin_memory_probe.c"])
run(clang + ["ios/probes/ios_vm_map_compat_probe.c"])
run(clangxx + ["ios/probes/ios_framework_probe.mm"])
print("PASS: iOS 16 arm64 SDK API compile probes. This is not an engine build.")
