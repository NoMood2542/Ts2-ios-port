#import "AppDelegate.h"
#import "RootViewController.h"
typedef void (*S2VkVoidFunction)(void);
extern S2VkVoidFunction vkGetInstanceProcAddr(void *instance, const char *name);

NSString * const S2RendererFramePresentedNotification = @"S2RendererFramePresentedNotification";
NSString * const S2RendererFailureNotification = @"S2RendererFailureNotification";
NSString * const S2GameExitedNotification = @"S2GameExitedNotification";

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

/* Keep a relocation to MoltenVK's static loader in the application binary. */
static S2VkVoidFunction (* volatile s2r_moltenvk_loader)(void *, const char *) = vkGetInstanceProcAddr;

int void_ios_moltenvk_linked(void)
{
    return s2r_moltenvk_loader != NULL;
}

typedef int (*S2GlslangCompile)(int, const char *, uint32_t **, uint32_t *, char *, size_t);
extern int s2r_glslang_compile(int pixel, const char *source, uint32_t **words,
    uint32_t *count, char *log, size_t log_cap);
static S2GlslangCompile volatile s2r_glslang_compiler = s2r_glslang_compile;

int void_ios_glslang_linked(void)
{
    return s2r_glslang_compiler != NULL;
}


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
