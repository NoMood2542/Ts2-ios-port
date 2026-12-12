#ifndef NAGORI_WASM_NATIVE_WINDOW_H
#define NAGORI_WASM_NATIVE_WINDOW_H
typedef struct ANativeWindow ANativeWindow;
static inline void ANativeWindow_release(ANativeWindow *window) { (void)window; }
static inline int ANativeWindow_getWidth(ANativeWindow *window) { (void)window; return 1024; }
static inline int ANativeWindow_getHeight(ANativeWindow *window) { (void)window; return 768; }
#endif
