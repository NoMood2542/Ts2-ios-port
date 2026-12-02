#import "AppDelegate.h"
#import "RootViewController.h"
#import "s2r_ios_bridge.h"

@implementation AppDelegate

- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)launchOptions
{
    (void)application;
    (void)launchOptions;
    void_ios_force_link_dependencies();
    self.window = [[UIWindow alloc] initWithFrame:[UIScreen mainScreen].bounds];
    self.window.rootViewController = [[RootViewController alloc] init];
    [self.window makeKeyAndVisible];
    return YES;
}

@end

/* Strong iOS implementations of the shared host's weak Android callbacks. */
void void_android_screen_size(int *width, int *height)
{
    CGRect bounds = UIScreen.mainScreen.bounds;
    CGFloat scale = UIScreen.mainScreen.scale;
    int w = (int)(bounds.size.width * scale + 0.5);
    int h = (int)(bounds.size.height * scale + 0.5);
    if (width) *width = MAX(w, h);
    if (height) *height = MIN(w, h);
}

void void_android_game_exited(int code)
{
    dispatch_async(dispatch_get_main_queue(), ^{
        [[NSNotificationCenter defaultCenter] postNotificationName:S2GameExitedNotification
            object:nil userInfo:@{ @"exitCode": @(code) }];
    });
}
