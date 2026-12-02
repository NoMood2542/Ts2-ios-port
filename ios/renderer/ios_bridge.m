#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import "s2r_ios_bridge.h"
#import <vulkan/vulkan.h>
#include <stddef.h>
#include <stdint.h>

NSString * const S2RendererFramePresentedNotification = @"S2RendererFramePresentedNotification";
NSString * const S2RendererFailureNotification = @"S2RendererFailureNotification";
NSString * const S2GameExitedNotification = @"S2GameExitedNotification";

/* These references are resolved from the force-loaded static archives in the
 * native-engine app configuration. They are probes only; do not call them. */
extern int s2r_glslang_compile(int pixel, const char *source,
    uint32_t **words, uint32_t *count, char *log, size_t log_cap);

int void_ios_moltenvk_linked(void)
{
    return (uintptr_t)&vkGetInstanceProcAddr != 0;
}

int void_ios_glslang_linked(void)
{
    return (uintptr_t)&s2r_glslang_compile != 0;
}

/* Called by AppDelegate so these external archive symbols remain reachable
 * even in the launcher-only target, where the game engine is not linked yet. */
void void_ios_force_link_dependencies(void)
{
    volatile uintptr_t moltenvk_symbol = (uintptr_t)&vkGetInstanceProcAddr;
    volatile uintptr_t glslang_symbol = (uintptr_t)&s2r_glslang_compile;
    (void)moltenvk_symbol;
    (void)glslang_symbol;
}

void void_ios_frame_presented(void)
{
    dispatch_async(dispatch_get_main_queue(), ^{
        [NSNotificationCenter.defaultCenter
            postNotificationName:S2RendererFramePresentedNotification
            object:nil];
    });
}

void void_ios_renderer_failed(const char *reason, int device_lost)
{
    NSString *message = reason ? [NSString stringWithUTF8String:reason] : @"Unknown renderer failure";
    if (!message) message = @"Renderer failure (invalid UTF-8 diagnostic)";
    NSDictionary *details = @{
        @"reason": message,
        @"deviceLost": @(device_lost != 0)
    };
    dispatch_async(dispatch_get_main_queue(), ^{
        [NSNotificationCenter.defaultCenter
            postNotificationName:S2RendererFailureNotification
            object:nil
            userInfo:details];
    });
}
