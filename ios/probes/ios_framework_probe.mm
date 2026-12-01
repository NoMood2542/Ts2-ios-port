#import <Foundation/Foundation.h>
#import <QuartzCore/CAMetalLayer.h>
#import <AudioToolbox/AudioToolbox.h>
#import <GameController/GameController.h>

/* Compile-only probe: these are the iOS platform APIs the app adapter needs. */
static CAMetalLayer *make_layer(void) {
    CAMetalLayer *layer = [CAMetalLayer layer];
    layer.framebufferOnly = NO;
    layer.pixelFormat = MTLPixelFormatBGRA8Unorm;
    return layer;
}
static OSStatus audio_probe(AudioComponentInstance unit) {
    return AudioOutputUnitStart(unit);
}
static void controller_probe(void) {
    (void)[GCController controllers];
}
