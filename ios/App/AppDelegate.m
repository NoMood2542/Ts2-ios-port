#import "AppDelegate.h"
#import "RootViewController.h"

NSString * const S2RendererFramePresentedNotification = @"S2RendererFramePresentedNotification";
NSString * const S2RendererFailureNotification = @"S2RendererFailureNotification";

@implementation AppDelegate

- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)launchOptions
{
    (void)application;
    (void)launchOptions;
    self.window = [[UIWindow alloc] initWithFrame:[UIScreen mainScreen].bounds];
    self.window.rootViewController = [[RootViewController alloc] init];
    [self.window makeKeyAndVisible];
    return YES;
}

@end

void void_ios_frame_presented(void)
{
    dispatch_async(dispatch_get_main_queue(), ^{
        [[NSNotificationCenter defaultCenter] postNotificationName:S2RendererFramePresentedNotification object:nil];
    });
}

void void_ios_renderer_failed(const char *reason, int device_lost)
{
    NSString *message = reason ? [NSString stringWithUTF8String:reason] : @"Unknown renderer failure";
    if (!message) message = @"Unknown renderer failure";
    NSDictionary *info = @{
        @"reason": message,
        @"deviceLost": @(device_lost != 0)
    };
    dispatch_async(dispatch_get_main_queue(), ^{
        [[NSNotificationCenter defaultCenter] postNotificationName:S2RendererFailureNotification object:nil userInfo:info];
    });
}
