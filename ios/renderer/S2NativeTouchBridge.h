#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* UIKit-facing adapter. Coordinates are normalized to the complete Metal view. */
unsigned s2i_touch_context(void);
uint64_t s2i_touch_tool_token(void);
uint64_t s2i_touch_layout_epoch(void);
uint64_t s2i_touch_game_size(void);
int s2i_touch_hit_kind(float x, float y, float view_width, float view_height);
void s2i_touch_mouse_warp(float x, float y, float view_width, float view_height);
void s2i_touch_mouse_move(float x, float y, float view_width, float view_height);
void s2i_touch_mouse_button(int button, int down);
void s2i_touch_mouse_wheel(int delta);
int s2i_touch_camera(float dx, float dy, float radians, float zoom, float pitch);
void s2i_touch_camera_contact(int active);
void s2i_touch_camera_pointer_intent(void);
int s2i_touch_pan(float from_x, float from_y, float to_x, float to_y);
int s2i_touch_scroll(float x, float y, float view_width, float view_height,
                     int amount, unsigned context, uint64_t game_size, unsigned epoch);
uint64_t s2i_touch_scroll_owner(void);
void s2i_touch_stop_fling(void);
int s2i_touch_fling(float x, float y, float view_width, float view_height,
                    int amount, unsigned context, uint64_t game_size,
                    unsigned epoch, uint64_t owner);
int s2i_touch_ui_pick(float x, float y, float diameter,
                      float view_width, float view_height,
                      int *kind, float *picked_x, float *picked_y);
#ifdef __cplusplus
}
#endif
