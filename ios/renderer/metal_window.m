#import <UIKit/UIKit.h>
#import <QuartzCore/CAMetalLayer.h>
#import "S2NativeTouchBridge.h"
#include <pthread.h>
#include <stdint.h>
#include <math.h>
#include "metal_window.h"

#if defined(S2_ENGINE_LINKED)
extern void void_input_key(uint32_t vk, int down);
#else
/* Link-safe no-op input hooks for the launcher-only build. The real host
 * input.c definitions replace these weak symbols in the engine build. */
__attribute__((weak)) void void_input_key(uint32_t vk, int down) { (void)vk; (void)down; }
#endif


static pthread_mutex_t g_window_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_window_changed = PTHREAD_COND_INITIALIZER;
static __strong CAMetalLayer *g_window_layer;
static CGSize g_window_size = { 0, 0 };
static uint32_t g_window_serial;
static uint32_t g_ack_serial;

static void publish_layer(CAMetalLayer *layer)
{
    pthread_mutex_lock(&g_window_lock);
    CGSize size = layer ? layer.drawableSize : CGSizeMake(0, 0);
    if (g_window_layer != layer || !CGSizeEqualToSize(g_window_size, size)) {
        g_window_layer = layer;
        g_window_size = size;
        if (++g_window_serial == 0) ++g_window_serial;
        pthread_cond_broadcast(&g_window_changed);
    }
    pthread_mutex_unlock(&g_window_lock);
}

static void unpublish_layer(CAMetalLayer *layer)
{
    pthread_mutex_lock(&g_window_lock);
    if (g_window_layer == layer) {
        g_window_layer = nil;
        g_window_size = CGSizeMake(0, 0);
        if (++g_window_serial == 0) ++g_window_serial;
        pthread_cond_broadcast(&g_window_changed);
    }
    pthread_mutex_unlock(&g_window_lock);
}

@interface S2MetalView ()
@end

static uint32_t s2_vk_from_hid(uint16_t usage)
{
    if (usage >= 0x04 && usage <= 0x1D) return (uint32_t)('A' + usage - 0x04);
    if (usage >= 0x1E && usage <= 0x26) return (uint32_t)('1' + usage - 0x1E);
    if (usage >= 0x3A && usage <= 0x45) return (uint32_t)(0x70 + usage - 0x3A);
    switch (usage) {
        case 0x27: return '0';
        case 0x28: return 0x0D; /* Enter */
        case 0x29: return 0x1B; /* Escape */
        case 0x2A: return 0x08; /* Backspace */
        case 0x2B: return 0x09; /* Tab */
        case 0x2C: return 0x20; /* Space */
        case 0x4F: return 0x27; /* Right */
        case 0x50: return 0x25; /* Left */
        case 0x51: return 0x28; /* Down */
        case 0x52: return 0x26; /* Up */
        case 0xE0: case 0xE4: return 0x11; /* Control */
        case 0xE1: case 0xE5: return 0x10; /* Shift */
        case 0xE2: case 0xE6: return 0x12; /* Alt */
        default: return 0;
    }
}

@implementation S2MetalView

- (instancetype)initWithFrame:(CGRect)frame
{
    self = [super initWithFrame:frame];
    if (self) self.multipleTouchEnabled = YES;
    return self;
}

- (BOOL)canBecomeFirstResponder { return YES; }

+ (Class)layerClass
{
    return [CAMetalLayer class];
}

- (void)pressesBegan:(NSSet<UIPress *> *)presses withEvent:(UIPressesEvent *)event
{
    for (UIPress *press in presses) {
        if (!press.key || !void_input_key) continue;
        uint32_t vk = s2_vk_from_hid((uint16_t)press.key.keyCode);
        if (vk) {
            (void)s2i_touch_neighborhood_input("hardware-key");
            void_input_key(vk, 1);
        }
    }
    [super pressesBegan:presses withEvent:event];
}

- (void)pressesEnded:(NSSet<UIPress *> *)presses withEvent:(UIPressesEvent *)event
{
    for (UIPress *press in presses) {
        if (!press.key || !void_input_key) continue;
        uint32_t vk = s2_vk_from_hid((uint16_t)press.key.keyCode);
        if (vk) void_input_key(vk, 0);
    }
    [super pressesEnded:presses withEvent:event];
}

- (void)pressesCancelled:(NSSet<UIPress *> *)presses withEvent:(UIPressesEvent *)event
{
    for (UIPress *press in presses) {
        if (!press.key || !void_input_key) continue;
        uint32_t vk = s2_vk_from_hid((uint16_t)press.key.keyCode);
        if (vk) void_input_key(vk, 0);
    }
    [super pressesCancelled:presses withEvent:event];
}

- (void)layoutSubviews
{
    [super layoutSubviews];
    CAMetalLayer *metal = (CAMetalLayer *)self.layer;
    CGFloat scale = self.window ? self.window.screen.scale : self.contentScaleFactor;
    if (scale <= 0) scale = 1;
    metal.contentsScale = scale;
    metal.drawableSize = CGSizeMake(self.bounds.size.width * scale,
                                    self.bounds.size.height * scale);
    if (self.window) publish_layer(metal);
}

- (void)didMoveToWindow
{
    [super didMoveToWindow];
    if (self.window) {
        [self setNeedsLayout];
        [self layoutIfNeeded];
        publish_layer((CAMetalLayer *)self.layer);
    } else {
        unpublish_layer((CAMetalLayer *)self.layer);
    }
}

@end

void *void_ios_metal_window_current(uint32_t *serial, int wait)
{
    pthread_mutex_lock(&g_window_lock);
    while (wait && !g_window_layer)
        pthread_cond_wait(&g_window_changed, &g_window_lock);
    if (serial) *serial = g_window_serial;
    void *result = g_window_layer ? (__bridge_retained void *)g_window_layer : NULL;
    pthread_mutex_unlock(&g_window_lock);
    return result;
}

void *void_ios_metal_window_acquire(uint32_t *serial)
{
    return void_ios_metal_window_current(serial, 0);
}

void void_ios_metal_window_release(void *layer)
{
    if (!layer) return;
    __unused id retained = (__bridge_transfer id)layer;
}

void void_ios_metal_window_ack(uint32_t serial)
{
    pthread_mutex_lock(&g_window_lock);
    if ((int32_t)(serial - g_ack_serial) > 0) g_ack_serial = serial;
    pthread_cond_broadcast(&g_window_changed);
    pthread_mutex_unlock(&g_window_lock);
}

void void_ios_metal_window_size(void *layer, uint32_t *width, uint32_t *height)
{
    CAMetalLayer *metal = (__bridge CAMetalLayer *)layer;
    CGSize size = metal ? metal.drawableSize : CGSizeMake(0, 0);
    if (width) *width = size.width > 0 ? (uint32_t)llround(size.width) : 0;
    if (height) *height = size.height > 0 ? (uint32_t)llround(size.height) : 0;
}


/* Shared game settings need the physical drawable dimensions before they
 * calculate UI scale and input coordinates. Wait until UIKit has published
 * the actual CAMetalLayer rather than accepting Android's zero-size fallback. */
void void_ios_screen_size(int *width, int *height)
{
    pthread_mutex_lock(&g_window_lock);
    while (!g_window_layer || g_window_size.width <= 0 || g_window_size.height <= 0)
        pthread_cond_wait(&g_window_changed, &g_window_lock);
    CGSize size = g_window_size;
    pthread_mutex_unlock(&g_window_lock);

    if (width) *width = (int)llround(size.width);
    if (height) *height = (int)llround(size.height);
}
