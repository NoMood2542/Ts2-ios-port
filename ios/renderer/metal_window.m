#import <UIKit/UIKit.h>
#import <QuartzCore/CAMetalLayer.h>
#include <pthread.h>
#include <stdint.h>
#include <math.h>
#include "metal_window.h"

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

@implementation S2MetalView

+ (Class)layerClass
{
    return [CAMetalLayer class];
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
