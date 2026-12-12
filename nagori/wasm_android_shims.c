/* Browser replacements for Android Activity callbacks.
 * Input event forwarding is added by the Nagori JS bridge.
 */
#include "host.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static void screen_size(int *w,int *h) {
    int width=1024,height=768;
    const char *value=getenv("S2_SCREEN");
    if(value) {
        int x=0,y=0;
        if(sscanf(value,"%dx%d",&x,&y)==2 && x>0 && y>0) {
            width=x; height=y;
        }
    }
    if(w) *w=width;
    if(h) *h=height;
}

void void_android_gpu_strings(const char *renderer,const char *version) {
    (void)renderer; (void)version;
}
void void_android_screen_size(int *w,int *h) { screen_size(w,h); }
int void_android_display_size(int *w,int *h) {
    screen_size(w,h);
    return w && h && *w>0 && *h>0;
}
void *void_android_window_current(uint32_t *serial,int wait) {
    (void)wait;
    if(serial) *serial=1;
    return NULL;
}
void *void_android_window_acquire(uint32_t *serial) {
    if(serial) *serial=1;
    return NULL;
}
void void_android_window_ack(uint32_t serial) { (void)serial; }
void void_android_renderer_failed(const char *reason,int device_lost,int recorded) {
    void_log("[wasm] renderer failed: %s (device_lost=%d recorded=%d)",
             reason?reason:"unknown",device_lost,recorded);
}
void void_android_game_exited(int code) {
    void_log("[wasm] game exited with %d",code);
}
int void_android_game_started(void) { return 1; }

#ifdef __EMSCRIPTEN__
#include <emscripten.h>
#include <sys/random.h>
#include <sys/types.h>
#include <errno.h>

EM_JS(int, nagori_crypto_random, (void *buffer, size_t length), {
    try {
        if (!globalThis.crypto || typeof crypto.getRandomValues !== 'function') return -1;
        var start = buffer >>> 0;
        for (var offset = 0; offset < length; offset += 65536) {
            var end = Math.min(length, offset + 65536);
            crypto.getRandomValues(HEAPU8.subarray(start + offset, start + end));
        }
        return 0;
    } catch (error) {
        return -1;
    }
});

ssize_t getrandom(void *buffer, size_t length, unsigned int flags)
{
    if (flags) { errno = EINVAL; return -1; }
    if (length && nagori_crypto_random(buffer, length) != 0) { errno = EIO; return -1; }
    return (ssize_t)length;
}
#endif
