#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* UIKit-facing adapter. Coordinates are normalized to the complete Metal view. */
enum { S2I_WORLD_TARGET_LIMIT = 1089, S2I_WORLD_PICK_RADIUS = 48, S2I_WORLD_TARGET_DEFAULT_RADIUS = 16 };
typedef struct {
    int x, y, anchor_x, anchor_y;
    uint64_t key;
    char name[256];
} S2ITouchWorldTarget;
unsigned s2i_touch_context(void);
uint64_t s2i_touch_tool_token(void);
uint64_t s2i_touch_layout_epoch(void);
uint64_t s2i_touch_game_size(void);
int s2i_touch_world_targets(float x, float y, int radius, float view_width,
                            float view_height, S2ITouchWorldTarget *targets,
                            unsigned capacity);
int s2i_touch_world_confirm(int x, int y, uint64_t key);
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
uint64_t s2i_touch_swipe_feedback(void);
void s2i_touch_stop_fling(void);
int s2i_touch_fling(float x, float y, float view_width, float view_height,
                    int amount, unsigned context, uint64_t game_size,
                    unsigned epoch, uint64_t owner);
int s2i_touch_ui_pick(float x, float y, float diameter,
                      float view_width, float view_height,
                      int *kind, float *picked_x, float *picked_y);
/* Nonblocking primary-pointer UI pick for UIKit. begin: 1 immediate, 0 queued, -1 rejected. poll: 1 complete, 0 pending, -1 stale. */
int s2i_touch_ui_pick_start(float x, float y, float diameter, float view_width, float view_height,
                            uint32_t *serial, int *kind, float *picked_x, float *picked_y);
int s2i_touch_ui_pick_poll(uint32_t serial, float view_width, float view_height,
                           int *kind, float *picked_x, float *picked_y);
void s2i_touch_ui_pick_cancel(uint32_t serial);
/* Build/Buy object lifecycle. All coordinates are normalized to the Metal view. */
/* Exact APK GameActivity native state and UI commands. */
int s2i_touch_rewards(void);
int s2i_touch_photo(void);
int s2i_touch_floor_button_used(void);
int s2i_touch_ui_scale(void);
int s2i_touch_set_ui_scale(int percent);
int s2i_touch_pan_cas(float normalized_dy);
int s2i_touch_tool_menu(int action, unsigned context, uint64_t game_size, unsigned epoch);
int s2i_touch_text_read(float x, float y, float view_width, float view_height,
                        uint8_t value[513], unsigned *length);
uint64_t s2i_touch_text_replace(const uint8_t *value, unsigned length);
uint64_t s2i_touch_text_status(unsigned serial);
void s2i_touch_text_cancel(void);
int s2i_touch_object_preview(uint64_t tool);
int s2i_touch_object_cost(void);
int s2i_touch_fill_kind(void);
/* Native cheat registry; rows are copied into caller-owned UTF-8 buffers. */
uint64_t s2i_touch_cheats_request(const char *command);
uint64_t s2i_touch_cheats_status(unsigned serial);
void s2i_touch_cheats_cancel(void);
int s2i_touch_testing_cheats(void);
int s2i_touch_cheats_rows(unsigned serial, unsigned *count);
int s2i_touch_cheats_row(unsigned serial, unsigned index, char *out, unsigned capacity);
void s2i_touch_key(unsigned key, int down);
int s2i_touch_neighborhood_input(const char *source);
void s2i_touch_key_untracked(unsigned key, int down);
int s2i_touch_catalog_info(float x, float y, float view_width, float view_height,
                           unsigned context, uint64_t game_size, unsigned epoch);
int s2i_touch_clear_catalog(void);
int s2i_touch_object_height_capable(uint64_t tool);
uint64_t s2i_touch_rotate_object(float x, float y, float view_width, float view_height, uint64_t tool, unsigned context,
                                 uint64_t game_size, unsigned epoch, int direction);
uint64_t s2i_touch_rotate_object_status(unsigned serial);
uint64_t s2i_touch_height_object(float x, float y, float view_width, float view_height, uint64_t tool, unsigned context,
                                 uint64_t game_size, unsigned epoch, int direction);
uint64_t s2i_touch_fill_room(float x, float y, float view_width, float view_height, uint64_t tool, unsigned context,
                             uint64_t game_size, unsigned epoch);
uint64_t s2i_touch_fill_room_status(unsigned serial);
#ifdef __cplusplus
}
#endif
