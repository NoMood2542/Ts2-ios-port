#define _GNU_SOURCE
#include <emscripten.h>
#include <sys/stat.h>
#include <stdlib.h>
#include <stdio.h>
#include <errno.h>
#include <stdint.h>
#include "input.h"

int void_game_main(const char *game, const char *data, const char *images, int selftest);

EMSCRIPTEN_KEEPALIVE void nagori_input_key(uint32_t vk, int down) {
    void_input_key(vk, down);
}
static int pointer_x, pointer_y, pointer_ready;
EMSCRIPTEN_KEEPALIVE void nagori_input_pointer(int x, int y) {
    if (!pointer_ready) {
        void_input_mouse_warp(x, y);
        pointer_ready = 1;
    } else {
        void_input_mouse_move(x - pointer_x, y - pointer_y);
    }
    pointer_x = x;
    pointer_y = y;
}
EMSCRIPTEN_KEEPALIVE void nagori_input_button(int button, int down) {
    void_input_mouse_button(button, down);
}
EMSCRIPTEN_KEEPALIVE void nagori_input_wheel(int delta) {
    void_input_mouse_wheel(delta);
}

static const char *env_or(const char *key, const char *fallback) {
    const char *value = getenv(key);
    return value && value[0] ? value : fallback;
}

int main(void) {
    const char *game = env_or("S2_GAME_ROOT", "/Sims2");
    const char *data = env_or("S2_DATA_ROOT", "/home");
    const char *images = env_or("S2_IMAGES_ROOT", "/images");
    if (!getenv("S2_SCREEN")) setenv("S2_SCREEN", "1024x768", 0);
    if (mkdir("/home", 0775) && errno != EEXIST) return 70;
    if (mkdir(data, 0775) && errno != EEXIST) return 71;
    if (mkdir(images, 0775) && errno != EEXIST) return 72;
    void_input_set_screen_size(1024, 768);
    fprintf(stderr, "[nagori] launching Sims 2: game=%s data=%s images=%s\n", game, data, images);
    return void_game_main(game, data, images, 0);
}
