#pragma once

#include <math.h>

/* Convert UIKit view points into the engine's logical game coordinates.
 * This is the same uniform-scale, centered-letterbox transform used by the
 * Android GameActivity.view_to_game() bridge. The returned coordinates are
 * clamped for safe edge continuation, while the return value reports whether
 * the original point was inside the rendered game viewport. */
static inline int s2_game_view_to_logical(
    float x, float y, float view_width, float view_height,
    int game_width, int game_height, float *game_x, float *game_y)
{
    if (game_x) *game_x = 0.0f;
    if (game_y) *game_y = 0.0f;
    if (!game_x || !game_y || !isfinite(x) || !isfinite(y) ||
        !isfinite(view_width) || !isfinite(view_height) ||
        view_width <= 0.0f || view_height <= 0.0f ||
        game_width <= 0 || game_height <= 0) return 0;

    float scale_x = view_width / (float)game_width;
    float scale_y = view_height / (float)game_height;
    float scale = fminf(scale_x, scale_y);
    if (!isfinite(scale) || scale <= 0.0f) return 0;

    float offset_x = (view_width - (float)game_width * scale) * 0.5f;
    float offset_y = (view_height - (float)game_height * scale) * 0.5f;
    float fx = (x - offset_x) / scale;
    float fy = (y - offset_y) / scale;
    int inside = fx >= 0.0f && fy >= 0.0f &&
        fx < (float)game_width && fy < (float)game_height;

    *game_x = fminf(fmaxf(fx, 0.0f), (float)(game_width - 1));
    *game_y = fminf(fmaxf(fy, 0.0f), (float)(game_height - 1));
    return inside;
}
