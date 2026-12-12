#!/usr/bin/env python3
"""Patch Emscripten's pthread worker dispatch to install the Nagori WasmFS backend before game threads run."""
from pathlib import Path
import subprocess
import sys

def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return text.replace(old, new, 1)

def main() -> None:
    emscripten_root = Path(subprocess.check_output(
        ["em-config", "EMSCRIPTEN_ROOT"], text=True
    ).strip()).resolve()
    target = emscripten_root / "src/runtime_pthread.js"
    if not target.is_file():
        raise SystemExit(f"Emscripten pthread runtime not found: {target}")
    source = target.read_text()

    if "handleNagoriMessage" in source:
        print("PATCH_ALREADY_PRESENT")
        return

    handler = r"""
  function handleNagoriMessage(e) {
    var boot = e && e.data;
    if (boot && boot.ufrontChannel === 'nagori') {
      try {
        if (!self.ufrontGlue && !self.shrek2Glue) importScripts('shrek2-glue.js');
        var glue = self.ufrontGlue || self.shrek2Glue;
        if (!glue) throw new Error('Nagori filesystem glue is missing');
        Module.UE = Module.UE || { abiVersion: 2, fs: {} };
        Module.UE.abiVersion = Module.UE.abiVersion || 2;
        Module.UE.fs = Module.UE.fs || {};
        var table = glue.createWorkerFs({ Module: Module, boot: boot });
        Module.UE.fs.backend = table;
        Module._ufront_wasmfs_register(boot.backend);
        self.postMessage({ ufrontChannel: 'up', files: boot.bind ? boot.bind.length : 0 });
      } catch (error) {
        self.postMessage({ ufrontChannel: 'error', message: String(error && error.stack || error) });
      }
      return;
    }
    return handleMessage(e);
  }

"""
    source = replace_once(
        source,
        "  {{{ asyncIf(ASYNCIFY == 2) }}} function handleMessage(e) {",
        handler + "  {{{ asyncIf(ASYNCIFY == 2) }}} function handleMessage(e) {",
        "insert Nagori worker dispatcher"
    )
    source = replace_once(
        source,
        "          for (let msg of messageQueue) {\n            handleMessage(msg);\n          }\n          // Restore the real message handler.\n          self.onmessage = handleMessage;",
        "          for (let msg of messageQueue) {\n            handleNagoriMessage(msg);\n          }\n          // Restore the real message handler, with Nagori boot-message support.\n          self.onmessage = handleNagoriMessage;",
        "install handler after pthread module load"
    )
    source = replace_once(
        source,
        "  self.onmessage = handleMessage;",
        "  self.onmessage = handleNagoriMessage;",
        "install initial pthread message handler"
    )
    target.write_text(source)
    print("PATCHED_EMSCRIPTEN_PTHREAD_RUNTIME")
    print("TARGET: src/runtime_pthread.js")
    print("NAGORI_BOOT: handled before pthread run messages")

if __name__ == "__main__":
    main()
