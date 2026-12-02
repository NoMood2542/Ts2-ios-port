#import <UIKit/UIKit.h>
#import <QuartzCore/CAMetalLayer.h>
#include <pthread.h>
#include <stdint.h>
#include <math.h>
#include "metal_window.h"

#if defined(S2_ENGINE_LINKED)
extern void void_input_screen_size(int *w, int *h);
extern void void_input_mouse_move(int dx, int dy);
extern void void_input_mouse_warp(int x, int y);
extern void void_input_mouse_button(int button, int down);
extern void void_input_key(uint32_t vk, int down);
#else
/* Link-safe no-op input hooks for the launcher-only build. The real host
 * input.c definitions replace these weak symbols in the engine build. */
__attribute__((weak)) void void_input_screen_size(int *w, int *h)
{ if (w) *w = 0; if (h) *h = 0; }
__attribute__((weak)) void void_input_mouse_move(int dx, int dy) { (void)dx; (void)dy; }
__attribute__((weak)) void void_input_mouse_warp(int x, int y) { (void)x; (void)y; }
__attribute__((weak)) void void_input_mouse_button(int button, int down) { (void)button; (void)down; }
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
@property (nonatomic, strong) UITouch *primaryTouch;
@property (nonatomic, strong) UITouch *secondaryTouch;
@property (nonatomic, assign) CGPoint lastPrimaryPoint;
@end

static BOOL s2_game_dimensions(int *width, int *height)
{
    if (!void_input_screen_size) return NO;
    void_input_screen_size(width, height);
    return *width > 0 && *height > 0;
}

/* Match Android view_to_game(): preserve the game's aspect ratio and centered
 * letterbox offsets. UIKit points and logical game pixels share the same
 * transform; the drawable's backing scale cancels out. Points in the bars
 * are rejected rather than clamped into a clickable edge pixel. */
static BOOL s2_game_point(S2MetalView *view, CGPoint point, int width, int height, CGPoint *game)
{
    if (!view || !game || width <= 0 || height <= 0 ||
        !isfinite(point.x) || !isfinite(point.y)) return NO;
    CGFloat sw = view.bounds.size.width;
    CGFloat sh = view.bounds.size.height;
    if (!(sw > 0) || !(sh > 0)) return NO;
    CGFloat scale = MIN(sw / (CGFloat)width, sh / (CGFloat)height);
    if (!(scale > 0) || !isfinite(scale)) return NO;
    CGFloat dx = (sw - width * scale) * 0.5;
    CGFloat dy = (sh - height * scale) * 0.5;
    CGFloat fx = (point.x - dx) / scale;
    CGFloat fy = (point.y - dy) / scale;
    BOOL inside = fx >= 0 && fy >= 0 && fx < width && fy < height;
    game->x = MIN(MAX(fx, 0), width - 1);
    game->y = MIN(MAX(fy, 0), height - 1);
    return inside;
}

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

- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
    (void)event;
    for (UITouch *touch in touches) {
        CGPoint point = [touch locationInView:self];
        if (!self.primaryTouch) {
            self.primaryTouch = touch;
            self.lastPrimaryPoint = point;
            int width = 0, height = 0;
            if (s2_game_dimensions(&width, &height) && void_input_mouse_warp) {
                CGPoint game;
                if (s2_game_point(self, point, width, height, &game)) {
                    void_input_mouse_warp((int)game.x, (int)game.y);
                    if (void_input_mouse_button) void_input_mouse_button(0, 1);
                }
            }
        } else if (!self.secondaryTouch) {
            /* Track a second contact for the upcoming APK-compatible gesture
             * controller. Never translate a second finger into a PC right-click. */
            self.secondaryTouch = touch;
        }
    }
}

- (void)touchesMoved:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
    (void)event;
    if (!self.primaryTouch || !void_input_mouse_move) return;
    for (UITouch *touch in touches) {
        if (touch != self.primaryTouch) continue;
        CGPoint point = [touch locationInView:self];
        int width = 0, height = 0;
        CGPoint previousGame, currentGame;
        if (s2_game_dimensions(&width, &height) &&
            s2_game_point(self, self.lastPrimaryPoint, width, height, &previousGame) &&
            s2_game_point(self, point, width, height, &currentGame)) {
            int dx = (int)lround(currentGame.x - previousGame.x);
            int dy = (int)lround(currentGame.y - previousGame.y);
            if ((dx || dy) && void_input_mouse_move) void_input_mouse_move(dx, dy);
        }
        self.lastPrimaryPoint = point;
    }
}

- (void)touchesEnded:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
    (void)event;
    for (UITouch *touch in touches) {
        if (touch == self.primaryTouch) {
            int width = 0, height = 0;
            CGPoint game;
            CGPoint point = [touch locationInView:self];
            if (s2_game_dimensions(&width, &height) &&
                s2_game_point(self, point, width, height, &game) &&
                void_input_mouse_button) void_input_mouse_button(0, 0);
            self.primaryTouch = nil;
        }
        if (touch == self.secondaryTouch) self.secondaryTouch = nil;
    }
}

- (void)touchesCancelled:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{
    (void)touches; (void)event;
    if (self.primaryTouch && void_input_mouse_button) void_input_mouse_button(0, 0);
    self.primaryTouch = nil;
    self.secondaryTouch = nil;
}

- (void)pressesBegan:(NSSet<UIPress *> *)presses withEvent:(UIPressesEvent *)event
{
    for (UIPress *press in presses) {
        if (!press.key || !void_input_key) continue;
        uint32_t vk = s2_vk_from_hid((uint16_t)press.key.keyCode);
        if (vk) void_input_key(vk, 1);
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
