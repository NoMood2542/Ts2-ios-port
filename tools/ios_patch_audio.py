#!/usr/bin/env python3
"""Apply a fail-closed iOS audio adapter patch to the pinned upstream audio host."""
from __future__ import annotations
from pathlib import Path

def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

def main() -> None:
    path = Path("upstream/android/host/audio.c")
    if not path.is_file():
        raise SystemExit("pinned upstream audio.c is missing")
    source = path.read_text(encoding="utf-8")
    source = replace_once(source, "#include <semaphore.h>",
        """#if defined(VOID_IOS_APP)
#include <dispatch/dispatch.h>
typedef dispatch_semaphore_t sem_t;
#else
#include <semaphore.h>
#endif""", "select Darwin dispatch semaphores")

    marker = "#include <dlfcn.h>\n"
    wrappers = """#if defined(VOID_IOS_APP)
static int sem_init(sem_t *sem, int pshared, unsigned value)
{
    (void)pshared;
    *sem = dispatch_semaphore_create((long)value);
    if (!*sem) { errno = ENOMEM; return -1; }
    return 0;
}
static int sem_post(sem_t *sem)
{
    dispatch_semaphore_signal(*sem);
    return 0;
}
static int sem_wait(sem_t *sem)
{
    long result = dispatch_semaphore_wait(*sem, DISPATCH_TIME_FOREVER);
    if (result) { errno = EINTR; return -1; }
    return 0;
}
static int sem_timedwait(sem_t *sem, const struct timespec *deadline)
{
    struct timespec now;
    clock_gettime(CLOCK_REALTIME, &now);
    int64_t ns = ((int64_t)deadline->tv_sec - now.tv_sec) * 1000000000LL
        + (int64_t)deadline->tv_nsec - now.tv_nsec;
    if (ns < 0) ns = 0;
    long result = dispatch_semaphore_wait(*sem, dispatch_time(DISPATCH_TIME_NOW, ns));
    if (result) { errno = ETIMEDOUT; return -1; }
    return 0;
}
static int sem_destroy(sem_t *sem)
{
#if !OS_OBJECT_USE_OBJC
    if (*sem) dispatch_release(*sem);
#endif
    *sem = NULL;
    return 0;
}
#endif
"""
    source = replace_once(source, marker, marker + wrappers, "insert iOS semaphore compatibility")
    source = replace_once(source,
        """#ifndef VOID_ANDROID_APP
uint64_t void_audio_pause_state(void) { return 0; }
#endif""",
        """#if defined(VOID_IOS_APP)
extern uint64_t void_ios_audio_pause_state(void);
uint64_t void_audio_pause_state(void) { return void_ios_audio_pause_state(); }
#elif !defined(VOID_ANDROID_APP)
uint64_t void_audio_pause_state(void) { return 0; }
#endif""", "bridge iOS app/audio pause epochs")

    fifo_marker = """    return n;
}

/* --------------------------------------------------- the producer's side */"""
    fifo_replacement = """    return n;
}

#if defined(VOID_IOS_APP)
/* RemoteIO's realtime callback drains the exact same PCM FIFO as AAudio. */
void void_ios_audio_render(int16_t *out, uint32_t frames)
{
    if (!out) return;
    if (void_audio_pause_state() & 1u) {
        memset(out, 0, (size_t)frames * 4u);
        return;
    }
    uint64_t at = atomic_load_explicit(&fifo_out, memory_order_relaxed);
    if (fifo_consume(out, frames, 1)) {
        uint32_t head = atomic_load_explicit(&age_head, memory_order_relaxed);
        age_ring[head % AGE_RING].frame = stream_frames;
        age_ring[head % AGE_RING].made =
            fifo_made_ns[(uint32_t)(at / BLOCK) & (FIFO_FRAMES / BLOCK - 1u)];
        atomic_store_explicit(&age_head, head + 1u, memory_order_release);
    }
    stream_frames += frames;
}
#endif

/* --------------------------------------------------- the producer's side */"""
    source = replace_once(source, fifo_marker, fifo_replacement, "expose lock-free FIFO drain to RemoteIO")

    state_marker = "static uint32_t stat_blocked_us, stat_blocker;\n"
    source = replace_once(source, state_marker,
        state_marker + "#if defined(VOID_IOS_APP)\nstatic int64_t ios_audio_retry_at;\n#endif\n",
        "add iOS audio restart backoff")

    service_marker = """#else
    (void)now;
    return 0;
#endif
}

/* The stream's life, run by the producer with the machine released. Returns"""
    service_replacement = """#elif defined(VOID_IOS_APP)
    extern int void_ios_audio_is_running(void);
    extern int void_ios_audio_take_reopen_request(void);
    extern int void_ios_audio_start(uint32_t sample_rate);
    extern void void_ios_audio_stop(void);
    uint64_t pause = void_audio_pause_state();
    if (void_ios_audio_take_reopen_request()) {
        void_ios_audio_stop();
        ios_audio_retry_at = 0;
    }
    if (!atomic_load(&active) || (pause & 1u)) {
        void_ios_audio_stop();
        return 0;
    }
    if (void_ios_audio_is_running()) return 1;
    if (now < ios_audio_retry_at) return 0;
    int result = void_ios_audio_start(out_rate);
    if (!result) {
        ios_audio_retry_at = 0;
        stream_frames = 0;
        age_tail = atomic_load(&age_head);
        atomic_store(&device_queue, 0);
        null_anchor = 0;
        audio_log_message("[audio] iOS RemoteIO output started at %u Hz", out_rate);
        return 1;
    }
    ++errors;
    ios_audio_retry_at = now + RETRY_MAX_NS;
    audio_log_message("[audio] iOS RemoteIO start failed (%d); retrying in %lld ms",
        result, (long long)(RETRY_MAX_NS / 1000000));
    return 0;
#else
    (void)now;
    return 0;
#endif
}

/* The stream's life, run by the producer with the machine released. Returns"""
    source = replace_once(source, service_marker, service_replacement, "add iOS RemoteIO stream lifecycle")

    open_marker = """#else
    out_rate = rate;
    burst_frames = rate / 100u;
    set_watermarks();
    atomic_store(&active, 1);
    audio_log_message("[audio] no audio device in this build: a null sink paces the game's mixer at %u Hz", rate);
#endif"""
    open_replacement = """#elif defined(VOID_IOS_APP)
    extern void void_ios_audio_stop(void);
    out_rate = rate;
    burst_frames = rate / 100u;
    set_watermarks();
    ios_audio_retry_at = 0;
    atomic_store(&active, 1);
    void_ios_audio_stop();
    audio_log_message("[audio] iOS RemoteIO output requested at %u Hz", rate);
#else
    out_rate = rate;
    burst_frames = rate / 100u;
    set_watermarks();
    atomic_store(&active, 1);
    audio_log_message("[audio] no audio device in this build: a null sink paces the game's mixer at %u Hz", rate);
#endif"""
    source = replace_once(source, open_marker, open_replacement, "select iOS RemoteIO output in audio open")

    close_marker = """    pthread_mutex_unlock(&device_lock);
#endif
    atomic_store(&fifo_in, 0);"""
    close_replacement = """    pthread_mutex_unlock(&device_lock);
#elif defined(VOID_IOS_APP)
    extern void void_ios_audio_stop(void);
    void_ios_audio_stop();
#endif
    atomic_store(&fifo_in, 0);"""
    source = replace_once(source, close_marker, close_replacement, "stop iOS RemoteIO when game audio closes")

    source = replace_once(source, '        pthread_setname_np(pthread_self(), "snd producer");',
        '#if defined(VOID_IOS_APP)\n        pthread_setname_np("snd producer");\n#else\n        pthread_setname_np(pthread_self(), "snd producer");\n#endif',
        "use Darwin pthread naming ABI for the audio producer")

    path.write_text(source, encoding="utf-8", newline="\n")
    print("PASS: iOS RemoteIO, dispatch semaphore and app lifecycle audio adaptations")

if __name__ == "__main__":
    main()
