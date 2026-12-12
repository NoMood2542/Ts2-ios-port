/* Expose the main-thread pthread pool to the Nagori page loader. */
if (typeof ENVIRONMENT_IS_PTHREAD !== "undefined" && !ENVIRONMENT_IS_PTHREAD &&
    typeof PThread !== "undefined") {
  Module.PThread = PThread;
}
