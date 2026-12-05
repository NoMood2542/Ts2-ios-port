#!/usr/bin/env python3
"""Install asynchronous UIKit touch picking and bounded native camera diagnostics."""
from pathlib import Path

ROOT = Path("upstream")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)


header_path = ROOT / "android/host/sims2_settings.h"
touch_path = ROOT / "android/host/sims2_touch.c"
header = header_path.read_text(encoding="utf-8")
touch = touch_path.read_text(encoding="utf-8")

if "s2_touch_ui_pick_begin" not in header:
    header = replace_once(
        header,
        "int s2_touch_ui_pick(int x, int y, int side, uint64_t *point);",
        """int s2_touch_ui_pick(int x, int y, int side, uint64_t *point);
/* iOS UIKit path: enqueue on the native owner thread and poll without blocking the main thread.
 * begin returns a nonzero serial; poll returns 1=complete, 0=pending, -1=superseded/invalid. */
uint32_t s2_touch_ui_pick_begin(int x, int y, int side);
int s2_touch_ui_pick_poll(uint32_t serial, int *result, uint64_t *point);
void s2_touch_ui_pick_cancel(uint32_t serial);""",
        "async touch-pick API",
    )

if "s2_touch_ui_pick_begin" not in touch:
    touch = replace_once(
        touch,
        """int s2_touch_ui_pick(int x, int y, int side, uint64_t *point)
{
    return point && side > 0 && side <= 512 ? touch_query(x, y, -side, point, 0, NULL) : 0;
}""",
        """int s2_touch_ui_pick(int x, int y, int side, uint64_t *point)
{
    return point && side > 0 && side <= 512 ? touch_query(x, y, -side, point, 0, NULL) : 0;
}

/* UIKit must not wait on the game owner thread. A single query slot is enough:
 * the overlay owns one primary gesture and cancels it when that gesture ends.
 * The exact same touch_input_pick/UI target logic runs in s2_touch_barrier. */
uint32_t s2_touch_ui_pick_begin(int x, int y, int side)
{
    if (side <= 0 || side > 512) return 0;
#ifdef VOID_HAS_CASTAWAY
    if (s2_is_castaway()) return 0;
#endif
    pthread_mutex_lock(&pick_lock);
    ui_command_expire();
    if (slider_state == SLIDER_QUEUED || slider_state == SLIDER_STARTED ||
        ui_command_kind || ui_command_started || pick_pending) {
        pthread_mutex_unlock(&pick_lock);
        return 0;
    }
    unsigned serial = pick_serial + 1;
    if (!serial) ++serial;
    if (!void_input_touch_barrier(serial)) {
        pthread_mutex_unlock(&pick_lock);
        return 0;
    }
    pick_x = x;
    pick_y = y;
    pick_radius = -side;
    pick_world_key = 0;
    pick_pending = 1;
    pick_diagnostic = 0;
    pick_serial = serial;
    pthread_mutex_unlock(&pick_lock);
    return serial;
}

/* Returns immediately. The owner thread publishes result and packed game point
 * under pick_lock at the end of s2_touch_barrier. */
int s2_touch_ui_pick_poll(uint32_t serial, int *result, uint64_t *point)
{
    if (!serial || !result || !point) return -1;
    pthread_mutex_lock(&pick_lock);
    int status;
    if (pick_done == serial) {
        *result = pick_result;
        *point = pick_point;
        status = 1;
    } else if (pick_serial != serial || !pick_pending) {
        status = -1;
    } else {
        status = 0;
    }
    pthread_mutex_unlock(&pick_lock);
    return status;
}

void s2_touch_ui_pick_cancel(uint32_t serial)
{
    if (!serial) return;
    pthread_mutex_lock(&pick_lock);
    if (pick_serial == serial && pick_pending) {
        pick_pending = 0;
        ++pick_serial;
        if (!pick_serial) ++pick_serial;
    }
    pthread_mutex_unlock(&pick_lock);
}""",
        "async touch-pick implementation",
    )

# Track a request after the owner thread detaches its message but before it publishes the hit-test result.
if "pick_running" not in touch:
    touch = replace_once(touch,
        "static unsigned pick_serial, pick_done;",
        "static unsigned pick_serial, pick_done, pick_running;",
        "separate in-flight pick state")
    touch = replace_once(touch,
        "ui_command_kind || ui_command_started || pick_pending) {",
        "ui_command_kind || ui_command_started || pick_pending || pick_running) {",
        "do not overlap a running async pick")
    touch = replace_once(touch,
        "else if (pick_serial != serial || !pick_pending) {",
        "else if (pick_serial != serial || (!pick_pending && pick_running != serial)) {",
        "recognize owner-in-flight result while polling")
    touch = replace_once(touch,
        """    if (pick_serial == serial && pick_pending) {
        pick_pending = 0;
        ++pick_serial;""",
        """    if (pick_serial == serial && (pick_pending || pick_running == serial)) {
        pick_pending = 0;
        ++pick_serial;""",
        "cancel pending or in-flight async pick")
    touch = replace_once(touch,
        "    if (pending) pick_pending = 0;",
        "    if (pending && !command && !step) { pick_pending = 0; pick_running = serial; }",
        "mark only native hit tests as in flight")
    touch = replace_once(touch,
        "    if (scan_world) atomic_store(&world_busy, 0);\n    pthread_cond_broadcast(&pick_ready);",
        "    if (scan_world) atomic_store(&world_busy, 0);\n    if (pick_running == serial) pick_running = 0;\n    pthread_cond_broadcast(&pick_ready);",
        "clear in-flight marker after owner processing")

# Log enqueue and completion only; polling stays silent and nonblocking.
if "[touch-ui-async] queued" not in touch:
    touch = replace_once(
        touch,
        """    pick_serial = serial;
    pthread_mutex_unlock(&pick_lock);
    return serial;
}""",
        """    pick_serial = serial;
    pthread_mutex_unlock(&pick_lock);
    if (atomic_fetch_add(&async_pick_trace_logs, 1) < 64)
        void_log("[touch-ui-async] queued serial=%u point=%d,%d side=%d context=%X tool=%llX",
            serial, x, y, side, s2_touch_context(), (unsigned long long)s2_touch_tool_token());
    return serial;
}""",
        "async touch-pick enqueue trace",
    )
    touch = replace_once(
        touch,
        """    } else {
        status = 0;
    }
    pthread_mutex_unlock(&pick_lock);
    return status;
}""",
        """    } else {
        status = 0;
    }
    pthread_mutex_unlock(&pick_lock);
    if (status == 1 && atomic_fetch_add(&async_pick_result_logs, 1) < 64)
        void_log("[touch-ui-async] complete serial=%u kind=%08X point=%d,%d",
            serial, *result, (int)(uint32_t)*point, (int)(uint32_t)(*point >> 32));
    return status;
}""",
        "async touch-pick result trace",
    )

# All producers share one pick serial/result slot. Do not let another query or
# queued UI command overwrite a UIKit async request while it is pending/in flight.
if "S2_IOS_ASYNC_PICK_SLOT_GUARDS" not in touch:
    touch = replace_once(
        touch,
        """        (kind >= S2_UI_TEXT_READ && ui_command_kind) ||
        (kind == S2_UI_CAS_PAN && ui_command_kind == S2_UI_SCALE)) {""",
        """        pick_running || (pick_pending && !ui_command_kind) ||
        (kind >= S2_UI_TEXT_READ && ui_command_kind) ||
        (kind == S2_UI_CAS_PAN && ui_command_kind == S2_UI_SCALE)) {""",
        "prevent plain UI commands from stealing async pick slot",
    )
    touch = replace_once(
        touch,
        """    if ((!ui_command_started || ui_command_started == S2_UI_CAMERA) && slider_state != SLIDER_QUEUED && slider_state != SLIDER_STARTED &&
        (!pick_pending || ui_command_kind == S2_UI_CAMERA)) {""",
        """    if ((!ui_command_started || ui_command_started == S2_UI_CAMERA) && slider_state != SLIDER_QUEUED && slider_state != SLIDER_STARTED &&
        !pick_running && (!pick_pending || ui_command_kind == S2_UI_CAMERA)) {""",
        "prevent camera queue from replacing in-flight async pick",
    )
    touch = replace_once(
        touch,
        """    if (!ui_command_started && slider_state != SLIDER_QUEUED && slider_state != SLIDER_STARTED && !pick_pending) {""",
        """    if (!ui_command_started && slider_state != SLIDER_QUEUED && slider_state != SLIDER_STARTED &&
        !pick_pending && !pick_running) {""",
        "prevent camera pose from replacing in-flight async pick",
    )
    touch = replace_once(
        touch,
        """    if (!ui_command_started && slider_state != SLIDER_QUEUED && slider_state != SLIDER_STARTED &&
        (!pick_pending || (ui_command_kind == S2_UI_CATALOG && (info == 0 || info == 3) && catalog_request.info == info &&""",
        """    if (!ui_command_started && !pick_running && slider_state != SLIDER_QUEUED && slider_state != SLIDER_STARTED &&
        (!pick_pending || (ui_command_kind == S2_UI_CATALOG && (info == 0 || info == 3) && catalog_request.info == info &&""",
        "prevent catalog queue from replacing in-flight async pick",
    )
    touch = replace_once(
        touch,
        """    if (slider_state == SLIDER_QUEUED || slider_state == SLIDER_STARTED || ui_command_kind || ui_command_started) { pthread_mutex_unlock(&pick_lock); return S2_SLIDER_BUSY; }""",
        """    if (slider_state == SLIDER_QUEUED || slider_state == SLIDER_STARTED || ui_command_kind ||
        ui_command_started || pick_pending || pick_running) { pthread_mutex_unlock(&pick_lock); return S2_SLIDER_BUSY; }""",
        "prevent slider command from replacing async pick",
    )
    touch = replace_once(
        touch,
        """    if (slider_state == SLIDER_QUEUED || slider_state == SLIDER_STARTED || ui_command_kind || ui_command_started) { pthread_mutex_unlock(&pick_lock); return; }
    pick_x = x; pick_y = y; pick_radius = 0;""",
        """    if (slider_state == SLIDER_QUEUED || slider_state == SLIDER_STARTED || ui_command_kind ||
        ui_command_started || pick_pending || pick_running) { pthread_mutex_unlock(&pick_lock); return; }
    pick_x = x; pick_y = y; pick_radius = 0;""",
        "prevent diagnostic pick from replacing async request",
    )
    query_anchor = """    if (slider_state == SLIDER_QUEUED || slider_state == SLIDER_STARTED || ui_command_kind || ui_command_started) {
        int trace = query_zero_logs < 16;
        if (trace) ++query_zero_logs;
        unsigned busy = slider_serial;
        pthread_mutex_unlock(&pick_lock);
        if (trace) void_log("[touch-query] zero reason=sliderBusy point=%d,%d sliderSerial=%u", x, y, busy);
        return 0;
    }
    unsigned serial = ++pick_serial;"""
    query_replacement = """    if (slider_state == SLIDER_QUEUED || slider_state == SLIDER_STARTED || ui_command_kind || ui_command_started) {
        int trace = query_zero_logs < 16;
        if (trace) ++query_zero_logs;
        unsigned busy = slider_serial;
        pthread_mutex_unlock(&pick_lock);
        if (trace) void_log("[touch-query] zero reason=sliderBusy point=%d,%d sliderSerial=%u", x, y, busy);
        return 0;
    }
    if (pick_pending || pick_running) {
        int trace = query_zero_logs < 16;
        if (trace) ++query_zero_logs;
        unsigned pending = pick_serial;
        pthread_mutex_unlock(&pick_lock);
        if (trace) void_log("[touch-query] zero reason=queryBusy point=%d,%d serial=%u", x, y, pending);
        return 0;
    }
    unsigned serial = ++pick_serial;"""
    touch = replace_once(touch, query_anchor, query_replacement,
                         "serialize synchronous and asynchronous touch queries")
    touch = replace_once(
        touch,
        "/* Read-only UI picks and explicit native commands on the game's pump thread. */",
        "/* S2_IOS_ASYNC_PICK_SLOT_GUARDS */\n/* Read-only UI picks and explicit native commands on the game's pump thread. */",
        "mark async pick slot guards",
    )

# Capture why native camera commands are accepted/rejected without changing queue behavior.
if "camera_queue_trace_logs" not in touch:
    touch = replace_once(
        touch,
        "static unsigned query_zero_logs, slider_reject_logs, pick_owner_context;",
        """static unsigned query_zero_logs, slider_reject_logs, pick_owner_context;
static _Atomic unsigned async_pick_trace_logs, async_pick_result_logs;
static _Atomic unsigned camera_queue_trace_logs, camera_apply_trace_logs;""",
        "camera diagnostic counters",
    )
    touch = replace_once(
        touch,
        """            atomic_store(&camera_navigation_intent, 1);
        }
    }
    pthread_mutex_unlock(&pick_lock);
    return accepted;
}

int s2_touch_camera""",
        """            atomic_store(&camera_navigation_intent, 1);
        }
    }
    unsigned queue_started = ui_command_started;
    unsigned queue_command = ui_command_kind;
    unsigned queue_pending = (unsigned)pick_pending;
    unsigned queue_slider = slider_state;
    pthread_mutex_unlock(&pick_lock);
    if (!accepted && atomic_fetch_add(&camera_queue_trace_logs, 1) < 32)
        void_log("[camera-queue] accepted=0 context=%X started=%u command=%u pending=%u slider=%u dx=%.4f dy=%.4f yaw=%.4f zoom=%.4f pitch=%.4f",
            context, queue_started, queue_command, queue_pending, queue_slider, dx, dy, radians, zoom, pitch);
    return accepted;
}

int s2_touch_camera""",
        "camera queue rejection trace",
    )
    touch = replace_once(
        touch,
        """        else if (command == S2_UI_CAS_PAN) {
            cas_pan_sync();
            int height;
            if (cas_editor_ready(cas_editor_window, 1, &height) && height < 600) {
                s2_touch_cancel_text();
                float dy;
                memcpy(&dy, &command_value, 4);
                if (!cas_pan_selected) cas_pan_y = (float)(height - 600);
                cas_pan_y += dy * height;
                cas_pan_selected = 1;
                cas_pan_move(cas_editor_window, height);
                applied = 1;
            }
        }
        void_regs_load(&saved);""",
        """        else if (command == S2_UI_CAS_PAN) {
            cas_pan_sync();
            int height;
            if (cas_editor_ready(cas_editor_window, 1, &height) && height < 600) {
                s2_touch_cancel_text();
                float dy;
                memcpy(&dy, &command_value, 4);
                if (!cas_pan_selected) cas_pan_y = (float)(height - 600);
                cas_pan_y += dy * height;
                cas_pan_selected = 1;
                cas_pan_move(cas_editor_window, height);
                applied = 1;
            }
        }
        if (command == S2_UI_CAMERA && atomic_fetch_add(&camera_apply_trace_logs, 1) < 64) {
            uint32_t camera = camera_context == S2_TOUCH_TOWN ? town_camera : lot_camera;
            void_log("[camera-apply] serial=%u applied=%d requestContext=%X currentContext=%X requestEpoch=%u currentEpoch=%u camera=%08X vtable=%08X type=%s dx=%.4f dy=%.4f yaw=%.4f zoom=%.4f pitch=%.4f absolute=%d",
                serial, applied, camera_context, s2_touch_context(), camera_epoch, s2_touch_layout_epoch(),
                camera, camera && void_vm_readable(camera, 4) ? MEM32(camera) : 0,
                touch_type(camera), camera_dx, camera_dy, camera_radians, camera_zoom, camera_pitch, camera_absolute);
        }
        void_regs_load(&saved);""",
        "camera owner-apply result trace",
    )

header_path.write_text(header, encoding="utf-8", newline="\n")
touch_path.write_text(touch, encoding="utf-8", newline="\n")
print("PASS: UIKit async UI-pick API installed; hit testing still runs on the game owner thread")
print("PASS: camera queue/apply diagnostics installed without changing camera acceptance or apply logic")
