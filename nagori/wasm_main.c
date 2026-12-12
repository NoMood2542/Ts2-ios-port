#define _GNU_SOURCE
#include <sys/stat.h>
#include <stdlib.h>
#include <stdio.h>
#include <errno.h>

int void_game_main(const char *game, const char *data, const char *images, int selftest);

static const char *env_or(const char *key, const char *fallback) {
    const char *value = getenv(key);
    return value && value[0] ? value : fallback;
}

int main(void) {
    const char *game = env_or("S2_GAME_ROOT", "/Sims2");
    const char *data = env_or("S2_DATA_ROOT", "/home/userdata");
    const char *images = env_or("S2_IMAGES_ROOT", "/images");
    if (mkdir("/home", 0775) && errno != EEXIST) return 70;
    if (mkdir(data, 0775) && errno != EEXIST) return 71;
    if (mkdir(images, 0775) && errno != EEXIST) return 72;
    fprintf(stderr, "[nagori] launching Sims 2: game=%s data=%s images=%s\n", game, data, images);
    return void_game_main(game, data, images, 0);
}
