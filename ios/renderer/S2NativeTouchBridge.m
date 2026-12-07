#include "S2NativeTouchBridge.h"

#ifdef S2_IOS_LAUNCHER_ONLY
/* Link-only adapter for the launcher smoke build. The real engine build does
 * not define this macro and compiles the native Android-engine bridge below. */
unsigned s2i_touch_context(void) { return 0; }
uint64_t s2i_touch_tool_token(void) { return 0; }
uint64_t s2i_touch_layout_epoch(void) { return 0; }
uint64_t s2i_touch_game_size(void) { return 0; }
int s2i_touch_world_targets(float x,float y,int r,float w,float h,S2ITouchWorldTarget *t,unsigned n)
{ (void)x;(void)y;(void)r;(void)w;(void)h;(void)t;(void)n;return 0; }
int s2i_touch_world_confirm(int x,int y,uint64_t k) { (void)x;(void)y;(void)k;return 0; }
int s2i_touch_hit_kind(float x,float y,float w,float h) { (void)x;(void)y;(void)w;(void)h;return 1; }
void s2i_touch_mouse_warp(float x,float y,float w,float h) { (void)x;(void)y;(void)w;(void)h; }
void s2i_touch_mouse_move(float x,float y,float w,float h) { (void)x;(void)y;(void)w;(void)h; }
void s2i_touch_mouse_button(int b,int d) { (void)b;(void)d; }
void s2i_touch_mouse_wheel(int d) { (void)d; }
int s2i_touch_camera(float x,float y,float r,float z,float p) { (void)x;(void)y;(void)r;(void)z;(void)p;return 0; }
void s2i_touch_camera_contact(int a) { (void)a; }
void s2i_touch_camera_pointer_intent(void) {}
int s2i_touch_pan(float a,float b,float c,float d) { (void)a;(void)b;(void)c;(void)d;return 0; }
int s2i_touch_scroll(float x,float y,float w,float h,int a,unsigned c,uint64_t s,unsigned e)
{ (void)x;(void)y;(void)w;(void)h;(void)a;(void)c;(void)s;(void)e;return 0; }
uint64_t s2i_touch_scroll_owner(void) { return 0; }
uint64_t s2i_touch_swipe_feedback(void) { return 0; }
void s2i_touch_stop_fling(void) {}
int s2i_touch_fling(float x,float y,float w,float h,int a,unsigned c,uint64_t s,unsigned e,uint64_t o)
{ (void)x;(void)y;(void)w;(void)h;(void)a;(void)c;(void)s;(void)e;(void)o;return 0; }
int s2i_touch_ui_pick(float x,float y,float d,float w,float h,int *k,float *px,float *py)
{ (void)x;(void)y;(void)d;(void)w;(void)h;(void)k;(void)px;(void)py;return 0; }
int s2i_touch_ui_pick_start(float x,float y,float d,float w,float h,uint32_t *serial,int *k,float *px,float *py)
{ (void)x;(void)y;(void)d;(void)w;(void)h;if(serial)*serial=0;if(k)*k=0;if(px)*px=0;if(py)*py=0;return -1; }
int s2i_touch_ui_pick_poll(uint32_t serial,float w,float h,int *k,float *px,float *py)
{ (void)serial;(void)w;(void)h;if(k)*k=0;if(px)*px=0;if(py)*py=0;return -1; }
void s2i_touch_ui_pick_cancel(uint32_t serial) { (void)serial; }
int s2i_touch_rewards(void) { return 0; }
int s2i_touch_photo(void) { return 0; }
int s2i_touch_floor_button_used(void) { return 0; }
int s2i_touch_ui_scale(void) { return 100; }
int s2i_touch_set_ui_scale(int p) { (void)p;return 0; }
int s2i_touch_pan_cas(float d) { (void)d;return 0; }
int s2i_touch_tool_menu(int a,unsigned c,uint64_t s,unsigned e) { (void)a;(void)c;(void)s;(void)e;return 0; }
int s2i_touch_text_read(float x,float y,float w,float h,uint8_t v[513],unsigned *n)
{ (void)x;(void)y;(void)w;(void)h;(void)v;if(n)*n=0;return 0; }
uint64_t s2i_touch_text_replace(const uint8_t *v,unsigned n) { (void)v;(void)n;return 0; }
uint64_t s2i_touch_text_status(unsigned s) { (void)s;return 0; }
void s2i_touch_text_cancel(void) {}
int s2i_touch_object_preview(uint64_t t) { (void)t;return 0; }
int s2i_touch_object_cost(void) { return -1; }
int s2i_touch_fill_kind(void) { return 0; }
uint64_t s2i_touch_cheats_request(const char *c) { (void)c;return 0; }
uint64_t s2i_touch_cheats_status(unsigned s) { (void)s;return 0; }
void s2i_touch_cheats_cancel(void) {}
int s2i_touch_testing_cheats(void) { return 0; }
int s2i_touch_cheats_rows(unsigned s,unsigned *n) { (void)s;if(n)*n=0;return 0; }
int s2i_touch_cheats_row(unsigned s,unsigned i,char *o,unsigned n)
{ (void)s;(void)i;(void)o;(void)n;return 0; }
void s2i_touch_key(unsigned k,int d) { (void)k;(void)d; }
int s2i_touch_neighborhood_input(const char *s) { (void)s; return 1; }
void s2i_touch_key_untracked(unsigned k,int d) { (void)k;(void)d; }
int s2i_touch_catalog_info(float x,float y,float w,float h,unsigned c,uint64_t s,unsigned e)
{ (void)x;(void)y;(void)w;(void)h;(void)c;(void)s;(void)e;return 0; }
int s2i_touch_clear_catalog(void) { return 0; }
int s2i_touch_object_height_capable(uint64_t t) { (void)t;return 0; }
uint64_t s2i_touch_rotate_object(float x,float y,float w,float h,uint64_t t,unsigned c,uint64_t s,unsigned e,int d)
{ (void)x;(void)y;(void)w;(void)h;(void)t;(void)c;(void)s;(void)e;(void)d;return 0; }
uint64_t s2i_touch_rotate_object_status(unsigned s) { (void)s;return 0; }
uint64_t s2i_touch_height_object(float x,float y,float w,float h,uint64_t t,unsigned c,uint64_t s,unsigned e,int d)
{ (void)x;(void)y;(void)w;(void)h;(void)t;(void)c;(void)s;(void)e;(void)d;return 0; }
uint64_t s2i_touch_fill_room(float x,float y,float w,float h,uint64_t t,unsigned c,uint64_t s,unsigned e)
{ (void)x;(void)y;(void)w;(void)h;(void)t;(void)c;(void)s;(void)e;return 0; }
uint64_t s2i_touch_fill_room_status(unsigned s) { (void)s;return 0; }
#else
#import <Foundation/Foundation.h>
extern int void_neighborhood_input(const char *source);
#include <math.h>
#include <stdlib.h>
#include <stdint.h>
#include "sims2_settings.h"
#include "sims2_cheats.h"
#include "input.h"
#include "game_coordinates.h"
#include <string.h>


static int s2i_point(float x, float y, float vw, float vh, int *gx, int *gy)
{
    int w = 0, h = 0;
    float fx = 0.0f, fy = 0.0f;
    *gx = *gy = -1;
    if (!isfinite(x) || !isfinite(y) || !isfinite(vw) || !isfinite(vh) ||
        vw <= 0 || vh <= 0) return 0;
    void_input_screen_size(&w, &h);
    if (w <= 0 || h <= 0) return 0;
    int inside = s2_game_view_to_logical(x * vw, y * vh, vw, vh, w, h, &fx, &fy);
    *gx = (int)lroundf(fx);
    *gy = (int)lroundf(fy);
    return inside;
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
    if (down) (void)void_neighborhood_input("mouse button");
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
uint64_t s2i_touch_swipe_feedback(void) { return s2_touch_swipe_feedback(); }
void s2i_touch_stop_fling(void) { s2_touch_cancel_fling(); }
int s2i_touch_fling(float x, float y, float vw, float vh, int amount,
                    unsigned context, uint64_t size, unsigned epoch, uint64_t owner)
{
    int gx, gy;
    if (!s2i_point(x, y, vw, vh, &gx, &gy) || epoch != s2_touch_layout_epoch()) return 0;
    return s2_touch_fling(gx, gy, amount, context, size, epoch, owner);
}

int s2i_touch_world_targets(float x, float y, int radius, float vw, float vh,
                            S2ITouchWorldTarget *out, unsigned capacity)
{
    int gx, gy;
    if (!out || capacity == 0 || capacity > S2I_WORLD_TARGET_LIMIT ||
        radius < 0 || radius > S2_WORLD_PICK_RADIUS ||
        !s2i_point(x, y, vw, vh, &gx, &gy)) return -1;
    s2_world_targets *native = calloc(1, sizeof(*native));
    if (!native) return -1;
    unsigned epoch = s2_touch_layout_epoch();
    int ok = s2_touch_world_targets(gx, gy, radius, native);
    if (!ok || epoch != s2_touch_layout_epoch()) {
        free(native);
        return -1;
    }
    if (native->count > capacity || native->count > S2I_WORLD_TARGET_LIMIT) {
        free(native);
        return -1;
    }
    for (unsigned i = 0; i < native->count; ++i) {
        const s2_world_target *src = &native->items[i];
        out[i].x = src->x;
        out[i].y = src->y;
        out[i].anchor_x = src->anchor_x;
        out[i].anchor_y = src->anchor_y;
        out[i].key = src->key;
        memcpy(out[i].name, src->name, sizeof(out[i].name));
        out[i].name[sizeof(out[i].name) - 1] = '\0';
    }
    int count = (int)native->count;
    free(native);
    return count;
}

int s2i_touch_world_confirm(int x, int y, uint64_t key)
{
    int w = 0, h = 0;
    void_input_screen_size(&w, &h);
    if (w <= 0 || h <= 0 || x < 0 || x >= w || y < 0 || y >= h) return 0;
    return s2_touch_world_confirm(x, y, key);
}

int s2i_touch_rewards(void) { return s2_touch_rewards(); }
int s2i_touch_photo(void) { return s2_touch_photo(); }
int s2i_touch_floor_button_used(void) { return s2_touch_floor_button_used(); }
int s2i_touch_ui_scale(void) { return s2_ui_scale(); }
int s2i_touch_set_ui_scale(int percent)
{
    if (percent < 100 || percent > 300) return 0;
    return s2_touch_ui_command(S2_UI_SCALE, (uint32_t)percent);
}
int s2i_touch_pan_cas(float normalized_dy)
{
    uint32_t value;
    if (!isfinite(normalized_dy) || normalized_dy < -1.0f || normalized_dy > 1.0f) return 0;
    memcpy(&value, &normalized_dy, sizeof(value));
    return s2_touch_ui_command(S2_UI_CAS_PAN, value);
}
int s2i_touch_tool_menu(int action, unsigned context, uint64_t game_size, unsigned epoch)
{
    if (action < 0 || action >= 9 ||
        context != s2_touch_context() || game_size != s2i_touch_game_size() ||
        epoch != s2_touch_layout_epoch()) return 0;
    return s2_touch_tool_menu(action, context, game_size, epoch);
}
int s2i_touch_text_read(float x, float y, float vw, float vh, uint8_t value[513], unsigned *length)
{
    int gx, gy;
    if (!value || !length || !s2i_point(x, y, vw, vh, &gx, &gy)) return 0;
    *length = 0;
    return s2_touch_text_read(gx, gy, value, length);
}
uint64_t s2i_touch_text_replace(const uint8_t *value, unsigned length)
{
    if ((!value && length) || length > 512) return (uint64_t)S2_SLIDER_REJECTED;
    return s2_touch_text_replace(value, length);
}
uint64_t s2i_touch_text_status(unsigned serial) { return s2_touch_text_status(serial); }
void s2i_touch_text_cancel(void) { s2_touch_cancel_text(); }

int s2i_touch_object_preview(uint64_t tool)
{
    return tool != 0 && s2_touch_object_preview(tool);
}
int s2i_touch_object_cost(void) { return s2_touch_object_cost(); }
int s2i_touch_fill_kind(void) { return s2_touch_fill_kind(); }
void s2i_touch_key(unsigned key, int down)
{
    if (down) (void)void_neighborhood_input("key");
    void_input_key(key, down != 0);
}
int s2i_touch_neighborhood_input(const char *source)
{
    return void_neighborhood_input(source);
}
void s2i_touch_key_untracked(unsigned key, int down)
{
    void_input_key(key, down != 0);
}
int s2i_touch_catalog_info(float x, float y, float vw, float vh,
                           unsigned context, uint64_t size, unsigned epoch)
{
    int gx, gy;
    if (!s2i_point(x, y, vw, vh, &gx, &gy) ||
        epoch != s2_touch_layout_epoch() || size != s2i_touch_game_size() ||
        context != s2_touch_context()) return 0;
    return s2_touch_catalog_info(gx, gy, context, size, epoch);
}
uint64_t s2i_touch_cheats_request(const char *command)
{
    return s2_cheats_request_utf8(command);
}
uint64_t s2i_touch_cheats_status(unsigned serial)
{
    return s2_cheats_status_native(serial);
}
void s2i_touch_cheats_cancel(void) { s2_cheats_cancel_native(); }
int s2i_touch_testing_cheats(void) { return s2_cheats_testing_enabled_native(); }
int s2i_touch_cheats_rows(unsigned serial, unsigned *count)
{
    return s2_cheats_rows_native(serial, count);
}
int s2i_touch_cheats_row(unsigned serial, unsigned index, char *out, unsigned capacity)
{
    return s2_cheats_row_native(serial, index, out, capacity);
}

int s2i_touch_clear_catalog(void)
{
    return s2_touch_ui_command(S2_UI_CLEAR_CATALOG, 0);
}
int s2i_touch_object_height_capable(uint64_t tool)
{
    return tool != 0 && s2_touch_object_height_capable(tool);
}
uint64_t s2i_touch_rotate_object(float x, float y, float vw, float vh, uint64_t tool, unsigned context,
                                uint64_t size, unsigned epoch, int direction)
{
    int gx, gy;
    if (!s2i_point(x, y, vw, vh, &gx, &gy) ||
        epoch != s2_touch_layout_epoch() || size != s2i_touch_game_size() ||
        context != s2_touch_context()) return 0;
    return s2_touch_rotate_object(gx, gy, tool, context, size, epoch, direction);
}
uint64_t s2i_touch_rotate_object_status(unsigned serial)
{
    uint64_t result = s2_touch_slider_status(serial);
    return result ? result : ((uint64_t)serial << 32);
}
uint64_t s2i_touch_height_object(float x, float y, float vw, float vh, uint64_t tool, unsigned context,
                                 uint64_t size, unsigned epoch, int direction)
{
    int gx, gy;
    if (!s2i_point(x, y, vw, vh, &gx, &gy) ||
        epoch != s2_touch_layout_epoch() || size != s2i_touch_game_size() ||
        context != s2_touch_context()) return 0;
    return s2_touch_height_object(gx, gy, tool, context, size, epoch, direction);
}
uint64_t s2i_touch_fill_room(float x, float y, float vw, float vh, uint64_t tool, unsigned context,
                             uint64_t size, unsigned epoch)
{
    int gx, gy;
    if (!s2i_point(x, y, vw, vh, &gx, &gy) ||
        epoch != s2_touch_layout_epoch() || size != s2i_touch_game_size() ||
        context != s2_touch_context()) return 0;
    return s2_touch_fill_room(gx, gy, tool, context, size, epoch);
}
uint64_t s2i_touch_fill_room_status(unsigned serial)
{
    uint64_t result = s2_touch_slider_status(serial);
    return result ? result : ((uint64_t)serial << 32);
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
    (void)ey;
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

int s2i_touch_ui_pick_start(float x, float y, float diameter, float vw, float vh,
                            uint32_t *serial, int *kind, float *picked_x, float *picked_y)
{
    int gx, gy, ex, ey;
    if (!serial || !kind || !picked_x || !picked_y) return -1;
    *serial = 0; *kind = 0; *picked_x = x; *picked_y = y;
    if (s2_touch_context() & S2_TOUCH_LOADING) { *kind = 1; return 1; }
    if (!isfinite(diameter) || diameter <= 0 || diameter > .25f ||
        !s2i_point(x, y, vw, vh, &gx, &gy)) return -1;
    float edge_x = x < .5f ? x + diameter : x - diameter;
    if (!s2i_point(edge_x, y, vw, vh, &ex, &ey)) return -1;
    (void)ey;
    uint32_t request = s2_touch_ui_pick_begin(gx, gy, abs(ex - gx));
    if (!request) return -1;
    *serial = request;
    return 0;
}

int s2i_touch_ui_pick_poll(uint32_t serial, float vw, float vh, int *kind, float *picked_x, float *picked_y)
{
    int result = 0, w = 0, h = 0;
    uint64_t point = 0;
    if (!kind || !picked_x || !picked_y) return -1;
    int status = s2_touch_ui_pick_poll(serial, &result, &point);
    if (status <= 0) return status;
    void_input_screen_size(&w, &h);
    if (w <= 0 || h <= 0) return -1;
    *kind = result;
    /* Match the original synchronous adapter's aspect-fit/letterbox transform. */
    if (!isfinite(vw) || !isfinite(vh) || vw <= 0 || vh <= 0) return -1;
    float scale = fminf(vw / (float)w, vh / (float)h);
    *picked_x = (((uint32_t)point * scale) + (vw - w * scale) * .5f) / vw;
    *picked_y = (((uint32_t)(point >> 32) * scale) + (vh - h * scale) * .5f) / vh;
    return 1;
}

void s2i_touch_ui_pick_cancel(uint32_t serial)
{
    s2_touch_ui_pick_cancel(serial);
}
#endif /* S2_IOS_LAUNCHER_ONLY */
