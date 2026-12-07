#!/usr/bin/env python3
"""Adapt the shared process entry to return from guest ExitProcess on iOS."""
from __future__ import annotations
from pathlib import Path

def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

def main() -> None:
    path = Path("upstream/android/host/main.c")
    if not path.is_file():
        raise SystemExit("pinned upstream main.c is missing")
    source = path.read_text(encoding="utf-8")

    source = replace_once(source,
        "__attribute__((weak)) void void_android_screen_size(int *w, int *h) { *w = 0; *h = 0; }",
        """#if defined(VOID_IOS_APP)
extern void void_ios_screen_size(int *w, int *h);
#else
__attribute__((weak)) void void_android_screen_size(int *w, int *h) { *w = 0; *h = 0; }
#endif""",
        "provide the live iOS drawable-size callback")

    source = replace_once(source,
        "    else void_android_screen_size(&screen_w, &screen_h);",
        """#if defined(VOID_IOS_APP)
    else void_ios_screen_size(&screen_w, &screen_h);
    void_log("[ios] physical drawable=%dx%d", screen_w, screen_h);
#else
    else void_android_screen_size(&screen_w, &screen_h);
#endif""",
        "use the actual iPhone drawable for game settings")

    source = replace_once(source, "#include <unistd.h>",
        "#include <unistd.h>\n#if defined(VOID_IOS_APP)\n#include <setjmp.h>\n#include <pthread.h>\n#endif",
        "include iOS game-thread exit support")

    source = replace_once(source, "static int exiting;",
        """static int exiting;
#if defined(VOID_IOS_APP)
static __thread jmp_buf ios_game_exit_env;
static __thread int ios_game_exit_env_active;
static __thread uint32_t ios_game_exit_code;
#endif""", "add thread-local iOS guest-exit state")

    source = replace_once(source, "void void_process_exit(uint32_t code, int run_detach)\n{",
        """void void_process_exit(uint32_t code, int run_detach)
{
#if defined(VOID_IOS_APP)
    /* A guest ExitProcess must end the game thread, not terminate SpringBoard's app process. */
    void_audio_close();
#endif""", "stop iOS audio when the guest process exits")

    source = replace_once(source,
        """    void_log_flush();
    _exit((int)code);
}""",
        """    void_log_flush();
#if defined(VOID_IOS_APP)
    if (ios_game_exit_env_active) {
        ios_game_exit_code = code;
        longjmp(ios_game_exit_env, 1);
    }
    pthread_exit(NULL);
#endif
    _exit((int)code);
}""", "return guest process exit to the iOS game-thread boundary")

    source = replace_once(source,
        """    void_machine_enter();
    if (!s2_is_castaway()) s2_extender_guest_init();""",
        """    void_machine_enter();
#if defined(VOID_IOS_APP)
    if (setjmp(ios_game_exit_env)) {
        ios_game_exit_env_active = 0;
        void_machine_leave();
        void_log_flush();
        return (int)ios_game_exit_code;
    }
    ios_game_exit_env_active = 1;
#endif
    if (!s2_is_castaway()) s2_extender_guest_init();""",
        "install the iOS guest-exit recovery boundary")

    source = replace_once(source,
        """    void_machine_leave();
    void_log_flush();
    return code;""",
        """    void_machine_leave();
#if defined(VOID_IOS_APP)
    ios_game_exit_env_active = 0;
#endif
    void_log_flush();
    return code;""", "clear the iOS guest-exit boundary on normal return")

    source = replace_once(source, "#ifndef VOID_ANDROID_APP\n__attribute__((weak)) void *void_android_window_acquire",
        "#if !defined(VOID_ANDROID_APP) && !defined(VOID_IOS_APP)\n__attribute__((weak)) void *void_android_window_acquire",
        "exclude the command-line main entry from the UIKit iOS app")

    source = replace_once(source,
        "    if (!void_guest_reserve()) return 65;",
        """    if (!void_guest_reserve()) {
        /* Flush the exact VM reservation failure before returning to UIKit. */
        void_log_flush();
        return 65;
    }""",
        "flush guest virtual-memory reservation diagnostics")

    path.write_text(source, encoding="utf-8", newline="\n")
    print("PASS: iOS guest ExitProcess boundary, live CAMetalLayer screen dimensions, and CLI main exclusion")

if __name__ == "__main__":
    main()
