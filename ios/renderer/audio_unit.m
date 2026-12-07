#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <AVFAudio/AVFAudio.h>
#import <AudioToolbox/AudioToolbox.h>
#include <stdatomic.h>
#ifndef S2_IOS_LAUNCHER_ONLY
extern void void_audio_wake(void);
#endif
#include <stdint.h>
#include <time.h>

extern void void_ios_audio_render(int16_t *samples, uint32_t frames);

static AudioUnit g_audio_unit;
static _Atomic uint64_t g_pause_state;
static _Atomic int g_reopen_requested;
static int g_audio_running;
static int g_session_active;
static _Atomic uint64_t g_last_callback_ns;
static dispatch_once_t g_observers_once;

static void set_paused(int paused)
{
    uint64_t old = atomic_load_explicit(&g_pause_state, memory_order_relaxed);
    for (;;) {
        if ((old & 1u) == (uint64_t)(paused != 0)) return;
        uint64_t next = ((old & ~1ull) + 2ull) | (paused ? 1ull : 0ull);
        if (atomic_compare_exchange_weak_explicit(&g_pause_state, &old, next,
                memory_order_release, memory_order_relaxed)) {
#ifndef S2_IOS_LAUNCHER_ONLY
            void_audio_wake();
#endif
            return;
        }
    }
}

static void install_audio_observers(void)
{
    dispatch_once(&g_observers_once, ^{
        NSNotificationCenter *center = [NSNotificationCenter defaultCenter];
        [center addObserverForName:UIApplicationWillResignActiveNotification object:nil queue:nil
            usingBlock:^(__unused NSNotification *note) { set_paused(1); }];
        [center addObserverForName:UIApplicationDidBecomeActiveNotification object:nil queue:nil
            usingBlock:^(__unused NSNotification *note) { set_paused(0); }];
        [center addObserverForName:AVAudioSessionInterruptionNotification object:nil queue:nil
            usingBlock:^(NSNotification *note) {
                NSNumber *value = note.userInfo[AVAudioSessionInterruptionTypeKey];
                if (value.unsignedIntegerValue == AVAudioSessionInterruptionTypeBegan) {
                    set_paused(1);
                } else {
                    set_paused(UIApplication.sharedApplication.applicationState != UIApplicationStateActive);
                    atomic_store_explicit(&g_reopen_requested, 1, memory_order_release);
                }
            }];
        [center addObserverForName:AVAudioSessionRouteChangeNotification object:nil queue:nil
            usingBlock:^(__unused NSNotification *note) {
                atomic_store_explicit(&g_reopen_requested, 1, memory_order_release);
            }];
    });
}

static uint64_t monotonic_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static OSStatus render_callback(void *refCon, AudioUnitRenderActionFlags *flags,
    const AudioTimeStamp *time, UInt32 bus, UInt32 frames, AudioBufferList *buffers)
{
    (void)refCon; (void)flags; (void)time; (void)bus;
    if (!buffers || buffers->mNumberBuffers < 1 || !buffers->mBuffers[0].mData)
        return noErr;
    AudioBuffer *buffer = &buffers->mBuffers[0];
    buffer->mDataByteSize = frames * 2u * sizeof(int16_t);
    atomic_store_explicit(&g_last_callback_ns, monotonic_ns(), memory_order_relaxed);
    void_ios_audio_render((int16_t *)buffer->mData, frames);
    return noErr;
}

static void deactivate_session(void)
{
    if (!g_session_active) return;
    g_session_active = 0;
    [[AVAudioSession sharedInstance] setActive:NO
        withOptions:AVAudioSessionSetActiveOptionNotifyOthersOnDeactivation error:nil];
}

static void dispose_audio_unit(void)
{
    if (!g_audio_unit) {
        g_audio_running = 0;
        return;
    }
    if (g_audio_running) AudioOutputUnitStop(g_audio_unit);
    g_audio_running = 0;
    atomic_store_explicit(&g_last_callback_ns, 0, memory_order_relaxed);
    AudioUnitUninitialize(g_audio_unit);
    AudioComponentInstanceDispose(g_audio_unit);
    g_audio_unit = NULL;
}

uint64_t void_ios_audio_pause_state(void)
{
    return atomic_load_explicit(&g_pause_state, memory_order_acquire);
}

int void_ios_audio_take_reopen_request(void)
{
    return atomic_exchange_explicit(&g_reopen_requested, 0, memory_order_acq_rel);
}

int void_ios_audio_is_running(void)
{
    if (!g_audio_unit || !g_audio_running) return 0;
    uint64_t last = atomic_load_explicit(&g_last_callback_ns, memory_order_relaxed);
    uint64_t now = monotonic_ns();
    return last && now >= last && now - last < 500000000ull;
}

int void_ios_audio_start(uint32_t sample_rate)
{
    install_audio_observers();
    if (void_ios_audio_pause_state() & 1u) return -1;
    if (void_ios_audio_is_running()) return 0;
    dispose_audio_unit();
    deactivate_session();

    AVAudioSession *session = [AVAudioSession sharedInstance];
    NSError *error = nil;
    if (![session setCategory:AVAudioSessionCategoryPlayback
                         mode:AVAudioSessionModeDefault options:0 error:&error])
        return error ? (int)error.code : -2;
    error = nil;
    [session setPreferredSampleRate:(double)sample_rate error:&error];
    if (error) return (int)error.code;
    error = nil;
    [session setPreferredIOBufferDuration:0.01 error:&error];
    if (error) return (int)error.code;
    error = nil;
    if (![session setActive:YES error:&error])
        return error ? (int)error.code : -3;
    g_session_active = 1;

    AudioComponentDescription description = {};
    description.componentType = kAudioUnitType_Output;
    description.componentSubType = kAudioUnitSubType_RemoteIO;
    description.componentManufacturer = kAudioUnitManufacturer_Apple;
    AudioComponent component = AudioComponentFindNext(NULL, &description);
    if (!component) { deactivate_session(); return (int)kAudio_ParamError; }

    AudioUnit unit = NULL;
    OSStatus status = AudioComponentInstanceNew(component, &unit);
    if (status != noErr) { deactivate_session(); return (int)status; }

    AudioStreamBasicDescription format = {};
    format.mSampleRate = (Float64)sample_rate;
    format.mFormatID = kAudioFormatLinearPCM;
    format.mFormatFlags = kAudioFormatFlagIsSignedInteger | kAudioFormatFlagIsPacked;
    format.mBytesPerPacket = 4;
    format.mFramesPerPacket = 1;
    format.mBytesPerFrame = 4;
    format.mChannelsPerFrame = 2;
    format.mBitsPerChannel = 16;

    status = AudioUnitSetProperty(unit, kAudioUnitProperty_StreamFormat,
        kAudioUnitScope_Input, 0, &format, sizeof format);
    if (status == noErr) {
        AURenderCallbackStruct callback = { render_callback, NULL };
        status = AudioUnitSetProperty(unit, kAudioUnitProperty_SetRenderCallback,
            kAudioUnitScope_Input, 0, &callback, sizeof callback);
    }
    if (status == noErr) status = AudioUnitInitialize(unit);
    if (status == noErr) status = AudioOutputUnitStart(unit);
    if (status != noErr) {
        AudioUnitUninitialize(unit);
        AudioComponentInstanceDispose(unit);
        deactivate_session();
        return (int)status;
    }

    g_audio_unit = unit;
    g_audio_running = 1;
    atomic_store_explicit(&g_last_callback_ns, monotonic_ns(), memory_order_relaxed);
    return 0;
}

void void_ios_audio_stop(void)
{
    dispose_audio_unit();
    deactivate_session();
}
