/* Runs in each Emscripten pthread worker after runtime_pthread.js installs its handler. */
(function () {
  if (typeof ENVIRONMENT_IS_PTHREAD === "undefined" || !ENVIRONMENT_IS_PTHREAD) return;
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
})();
