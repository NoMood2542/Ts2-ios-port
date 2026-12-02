#pragma once

#import <Foundation/Foundation.h>

FOUNDATION_EXPORT NSString * const S2RendererFramePresentedNotification;
FOUNDATION_EXPORT NSString * const S2RendererFailureNotification;
FOUNDATION_EXPORT NSString * const S2GameExitedNotification;

#ifdef __cplusplus
extern "C" {
#endif

/* Call on the main thread before void_game_main(). */
void s2r_ios_renderer_init(const char *cache_directory);

/* True when the statically linked MoltenVK loader symbol is present. */
int void_ios_moltenvk_linked(void);
int void_ios_glslang_linked(void);

/* Weak callbacks consumed by the shared renderer core. */
void void_ios_frame_presented(void);
void void_ios_renderer_failed(const char *reason, int device_lost);

#ifdef __cplusplus
}
#endif
