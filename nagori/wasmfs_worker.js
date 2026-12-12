/* Runs in each Emscripten pthread worker after its Wasm module is loaded. */
(function () {
  if (typeof ENVIRONMENT_IS_PTHREAD === "undefined") return;
  if (!ENVIRONMENT_IS_PTHREAD) {
    if (typeof PThread !== "undefined") Module.PThread = PThread;
    return;
  }

  function installNagoriHandler() {
    const previous = self.onmessage;
    self.onmessage = function (event) {
      const boot = event && event.data;
      if (boot && boot.ufrontChannel === "nagori") {
        try {
          importScripts("shrek2-glue.js");
          const glue = self.ufrontGlue || self.shrek2Glue;
          if (!glue) throw new Error("Nagori filesystem glue is missing");
          const table = glue.createWorkerFs({ Module: Module, boot: boot });
          Module.UE = Module.UE || {};
          Module.UE.fs = Module.UE.fs || {};
          Module.UE.fs.backend = table;
          Module._ufront_wasmfs_register(boot.backend);
          self.postMessage({ ufrontChannel: "up", files: boot.bind ? boot.bind.length : 0 });
        } catch (error) {
          self.postMessage({ ufrontChannel: "error", message: String(error && error.stack || error) });
        }
        return;
      }
      if (previous) return previous.call(this, event);
    };
  }

  // runtime_pthread.js resets self.onmessage to handleMessage inside startWorker().
  // Wrap that hook so the Nagori handler is installed after the reset, not before it.
  if (typeof self.startWorker === "function") {
    const startWorker = self.startWorker;
    self.startWorker = function (instance) {
      startWorker.call(this, instance);
      installNagoriHandler();
    };
  } else {
    installNagoriHandler();
  }
})();
