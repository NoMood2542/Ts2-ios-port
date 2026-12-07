#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The returned layer pointer is retained. Release it with the matching helper. */
void *void_ios_metal_window_current(uint32_t *serial, int wait);
void *void_ios_metal_window_acquire(uint32_t *serial);
void void_ios_metal_window_release(void *layer);
void void_ios_metal_window_ack(uint32_t serial);
void void_ios_metal_window_size(void *layer, uint32_t *width, uint32_t *height);
/* Physical CAMetalLayer drawable dimensions used by shared game settings. */
void void_ios_screen_size(int *width, int *height);

#ifdef __cplusplus
}
#endif

#if defined(__OBJC__)
#import <UIKit/UIKit.h>
@interface S2MetalView : UIView
@end
#endif
