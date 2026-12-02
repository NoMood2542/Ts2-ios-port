#import <Foundation/Foundation.h>
#include <math.h>
#include <stdlib.h>
#include <stdint.h>
#include "S2NativeTouchBridge.h"
#include "sims2_settings.h"
#include "game_coordinates.h"

extern void void_input_screen_size(int *w, int *h);
extern void void_input_mouse_move(int dx, int dy);
extern void void_input_mouse_warp(int x, int y);
extern void void_input_mouse_button(int button, int down);
extern void void_input_mouse_wheel(int delta);

static int s2i_point(float x, float y, float vw, float vh, int *gx, int *gy)
{
    int w = 0, h = 0;
    *gx = *gy = -1;
    if (!isfinite(x) || !isfinite(y) || !isfinite(vw) || !isfinite(vh) ||
        vw <= 0 || vh <= 0) return 0;
    void_input_screen_size(&w, &h);
    if (w <= 0 || h <= 0) return 0;
    return s2_game_view_to_logical(x * vw, y * vh, vw, vh, w, h, gx, gy);
}

unsigned s2i_touch_context(void) { return s2_touch_context(); }
uint64_t s2i_touch_tool_token(void) { return s2_touch_tool_token(); }
uint64_t s2i_touch_layout_epoch(void) { return s2_touch_layout_epoch(); }

uint64_t s2i_touch_game_size(void)
{
    int w = 0, h = 0;
    void_input_screen_size(&w, &h);
    return w > 0 && h > 0 ? ((uint64_t)(uint32_t)h << 32) | (uint32_t)w : 0;
}

int s2i_touch_hit_kind(float x, float y, float vw, float vh)
{
    int gx, gy;
    if (!s2i_point(x, y, vw, vh, &gx, &gy)) return 1;
    unsigned before = s2_touch_layout_epoch();
    int kind = (s2_touch_context() & S2_TOUCH_LOADING) ? 1 : s2_touch_pick(gx, gy);
    return before == s2_touch_layout_epoch() ? kind : 0;
}

void s2i_touch_mouse_warp(float x, float y, float vw, float vh)
{
    int gx, gy;
    if (!s2i_point(x, y, vw, vh, &gx, &gy)) return;
    s2_touch_camera_pointer_intent();
    void_input_mouse_warp(gx, gy);
}

void s2i_touch_mouse_move(float x, float y, float vw, float vh)
{
    int gx, gy;
    uint32_t cx = 0, cy = 0;
    if (!s2i_point(x, y, vw, vh, &gx, &gy)) return;
    s2_touch_camera_pointer_intent();
    void_input_cursor(&cx, &cy);
    void_input_mouse_move(gx - (int)cx, gy - (int)cy);
}

void s2i_touch_mouse_button(int button, int down)
{
    if (button >= 0 && button <= 7) {
        if (down) s2_touch_camera_pointer_intent();
        void_input_mouse_button(button, down != 0);
    }
}
void s2i_touch_mouse_wheel(int delta)
{
    if (delta) s2_touch_camera_pointer_intent();
    void_input_mouse_wheel(delta);
}
int s2i_touch_camera(float dx, float dy, float radians, float zoom, float pitch)
{
    if (!isfinite(dx) || !isfinite(dy) || !isfinite(radians) ||
        !isfinite(zoom) || !isfinite(pitch)) return 0;
    return s2_touch_camera(dx, dy, radians, zoom, pitch);
}
void s2i_touch_camera_contact(int active) { s2_touch_camera_contact(active != 0); }
void s2i_touch_camera_pointer_intent(void) { s2_touch_camera_pointer_intent(); }
int s2i_touch_pan(float fx, float fy, float tx, float ty)
{
    if (!isfinite(fx) || !isfinite(fy) || !isfinite(tx) || !isfinite(ty)) return 0;
    return s2_touch_pan(fx, fy, tx, ty);
}

int s2i_touch_scroll(float x, float y, float vw, float vh, int amount,
                     unsigned context, uint64_t size, unsigned epoch)
{
    int gx, gy;
    if (!s2i_point(x, y, vw, vh, &gx, &gy) || epoch != s2_touch_layout_epoch()) return 0;
    return s2_touch_scroll(gx, gy, amount, context, size, epoch);
}
uint64_t s2i_touch_scroll_owner(void) { return s2_touch_scroll_owner(); }
void s2i_touch_stop_fling(void) { s2_touch_cancel_fling(); }
int s2i_touch_fling(float x, float y, float vw, float vh, int amount,
                    unsigned context, uint64_t size, unsigned epoch, uint64_t owner)
{
    int gx, gy;
    if (!s2i_point(x, y, vw, vh, &gx, &gy) || epoch != s2_touch_layout_epoch()) return 0;
    return s2_touch_fling(gx, gy, amount, context, size, epoch, owner);
}
int s2i_touch_ui_pick(float x, float y, float diameter, float vw, float vh,
                      int *kind, float *picked_x, float *picked_y)
{
    int gx, gy, ex, ey;
    if (!kind || !picked_x || !picked_y) return 0;
    *kind = 0; *picked_x = x; *picked_y = y;
    if (s2_touch_context() & S2_TOUCH_LOADING) { *kind = 1; return 1; }
    if (!isfinite(diameter) || diameter <= 0 || diameter > .25f ||
        !s2i_point(x, y, vw, vh, &gx, &gy)) return 0;
    float edge_x = x < .5f ? x + diameter : x - diameter;
    if (!s2i_point(edge_x, y, vw, vh, &ex, &ey)) return 0;
    uint64_t point = ((uint64_t)(uint32_t)gy << 32) | (uint32_t)gx;
    unsigned epoch = s2_touch_layout_epoch();
    *kind = s2_touch_ui_pick(gx, gy, abs(ex - gx), &point);
    if (epoch != s2_touch_layout_epoch()) { *kind = 0; return 0; }
    int w = 0, h = 0;
    void_input_screen_size(&w, &h);
    if (w <= 0 || h <= 0) return 0;
    float scale = fminf(vw / (float)w, vh / (float)h);
    *picked_x = (((uint32_t)point * scale) + (vw - w * scale) * .5f) / vw;
    *picked_y = (((uint32_t)(point >> 32) * scale) + (vh - h * scale) * .5f) / vh;
    return 1;
}
