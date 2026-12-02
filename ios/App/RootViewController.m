#import "RootViewController.h"
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import <CommonCrypto/CommonDigest.h>
#import "metal_window.h"
#import "s2r_ios_bridge.h"

extern NSString * const S2RendererFramePresentedNotification;
extern NSString * const S2RendererFailureNotification;
extern NSString * const S2GameExitedNotification;

static NSString * const kExecutableSHA256 = @"7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88";
static NSString * const kJpegLibrarySHA256 = @"41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1";

static NSString *S2SHA256ForFile(NSURL *url)
{
    NSInputStream *stream = [NSInputStream inputStreamWithURL:url];
    if (!stream) return nil;
    [stream open];

    CC_SHA256_CTX context;
    CC_SHA256_Init(&context);
    uint8_t buffer[64 * 1024];
    NSInteger count = 0;
    while ((count = [stream read:buffer maxLength:sizeof buffer]) > 0) {
        CC_SHA256_Update(&context, buffer, (CC_LONG)count);
    }
    NSError *streamError = stream.streamError;
    [stream close];
    if (count < 0 || streamError) return nil;

    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(digest, &context);
    NSMutableString *hex = [NSMutableString stringWithCapacity:CC_SHA256_DIGEST_LENGTH * 2];
    for (NSUInteger i = 0; i < CC_SHA256_DIGEST_LENGTH; ++i) {
        [hex appendFormat:@"%02x", digest[i]];
    }
    return hex;
}

static NSURL *S2ApplicationSupportDirectory(void)
{
    NSFileManager *fm = NSFileManager.defaultManager;
    NSURL *base = [fm URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask].firstObject;
    NSURL *directory = [base URLByAppendingPathComponent:@"TheSims2" isDirectory:YES];
    [fm createDirectoryAtURL:directory withIntermediateDirectories:YES attributes:nil error:nil];
    NSURL *game = [directory URLByAppendingPathComponent:@"Game" isDirectory:YES];
    [fm createDirectoryAtURL:game withIntermediateDirectories:YES attributes:nil error:nil];
    NSURL *data = [directory URLByAppendingPathComponent:@"Data" isDirectory:YES];
    [fm createDirectoryAtURL:data withIntermediateDirectories:YES attributes:nil error:nil];
    NSURL *cache = [directory URLByAppendingPathComponent:@"Cache" isDirectory:YES];
    [fm createDirectoryAtURL:cache withIntermediateDirectories:YES attributes:nil error:nil];
    return directory;
}

@interface RootViewController () <UIDocumentPickerDelegate>
@property (nonatomic, strong) S2MetalView *metalView;
@property (nonatomic, strong) UILabel *statusLabel;
@property (nonatomic, strong) UIButton *importButton;
@property (nonatomic, strong) UIButton *launchButton;
@property (nonatomic, strong) UIVisualEffectView *panelView;
@property (nonatomic, strong) NSURL *gameRootURL;
@property (nonatomic, assign) BOOL engineRunning;
@end

@implementation RootViewController

- (void)viewDidLoad
{
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.blackColor;
    if (!void_ios_moltenvk_linked()) {
        NSLog(@"[Sims2iOS] MoltenVK static loader is unavailable.");
    }
    if (!void_ios_glslang_linked()) {
        NSLog(@"[Sims2iOS] glslang static compiler is unavailable.");
    }

    self.metalView = [[S2MetalView alloc] initWithFrame:self.view.bounds];
    self.metalView.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    self.metalView.contentScaleFactor = UIScreen.mainScreen.scale;
    [self.view addSubview:self.metalView];

    self.panelView = [[UIVisualEffectView alloc] initWithEffect:[UIBlurEffect effectWithStyle:UIBlurEffectStyleSystemChromeMaterialDark]];
    UIVisualEffectView *panel = self.panelView;
    panel.translatesAutoresizingMaskIntoConstraints = NO;
    panel.layer.cornerRadius = 16.0;
    panel.clipsToBounds = YES;
    [self.view addSubview:panel];

    UILabel *title = [[UILabel alloc] init];
    title.translatesAutoresizingMaskIntoConstraints = NO;
    title.text = @"THE SIMS 2";
    title.font = [UIFont systemFontOfSize:27 weight:UIFontWeightBold];
    title.textColor = UIColor.whiteColor;

    self.statusLabel = [[UILabel alloc] init];
    self.statusLabel.translatesAutoresizingMaskIntoConstraints = NO;
    self.statusLabel.text = @"Import a supported Sims 2 Legacy Collection folder to continue.";
    self.statusLabel.font = [UIFont systemFontOfSize:14 weight:UIFontWeightMedium];
    self.statusLabel.textColor = UIColor.whiteColor;
    self.statusLabel.numberOfLines = 0;

    self.importButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.importButton.translatesAutoresizingMaskIntoConstraints = NO;
    [self.importButton setTitle:@"Import game folder" forState:UIControlStateNormal];
    self.importButton.titleLabel.font = [UIFont systemFontOfSize:16 weight:UIFontWeightSemibold];
    self.importButton.backgroundColor = UIColor.systemBlueColor;
    [self.importButton setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
    self.importButton.layer.cornerRadius = 10.0;
    [self.importButton addTarget:self action:@selector(importGameFolder) forControlEvents:UIControlEventTouchUpInside];

    self.launchButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.launchButton.translatesAutoresizingMaskIntoConstraints = NO;
    [self.launchButton setTitle:@"Start game" forState:UIControlStateNormal];
    self.launchButton.titleLabel.font = [UIFont systemFontOfSize:16 weight:UIFontWeightSemibold];
    self.launchButton.backgroundColor = UIColor.darkGrayColor;
    [self.launchButton setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
    self.launchButton.layer.cornerRadius = 10.0;
    self.launchButton.enabled = NO;
    [self.launchButton addTarget:self action:@selector(startGame) forControlEvents:UIControlEventTouchUpInside];

    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[title, self.statusLabel, self.importButton, self.launchButton]];
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = 14.0;
    [panel.contentView addSubview:stack];

    CGFloat panelWidth = MIN(MAX(280.0, self.view.bounds.size.width - 40.0), 440.0);
    [NSLayoutConstraint activateConstraints:@[
        [panel.centerXAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.centerXAnchor],
        [panel.centerYAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.centerYAnchor],
        [panel.widthAnchor constraintEqualToConstant:panelWidth],
        [stack.topAnchor constraintEqualToAnchor:panel.contentView.topAnchor constant:22],
        [stack.bottomAnchor constraintEqualToAnchor:panel.contentView.bottomAnchor constant:-22],
        [stack.leadingAnchor constraintEqualToAnchor:panel.contentView.leadingAnchor constant:22],
        [stack.trailingAnchor constraintEqualToAnchor:panel.contentView.trailingAnchor constant:-22],
        [self.importButton.heightAnchor constraintEqualToConstant:48],
        [self.launchButton.heightAnchor constraintEqualToConstant:48]
    ]];

    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(rendererPresented) name:S2RendererFramePresentedNotification object:nil];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(rendererFailed:) name:S2RendererFailureNotification object:nil];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(gameExited:) name:S2GameExitedNotification object:nil];

    [self loadPreviouslyImportedGame];
}

- (void)dealloc
{
    [NSNotificationCenter.defaultCenter removeObserver:self];
}

- (void)loadPreviouslyImportedGame
{
    NSURL *root = [S2ApplicationSupportDirectory() URLByAppendingPathComponent:@"Game" isDirectory:YES];
    if ([self verifyGameAtRoot:root showErrors:NO]) {
        self.gameRootURL = root;
        self.launchButton.enabled = YES;
#if defined(S2_ENGINE_LINKED)
        self.statusLabel.text = @"Supported game files verified. Ready to launch.";
#else
        self.statusLabel.text = @"Supported game files verified. The native game runtime is not linked into this build yet.";
#endif
    } else {
        self.statusLabel.text = @"Select the installation folder that contains EP9/TSBin/Sims2EP9.exe.";
    }
}

- (BOOL)verifyGameAtRoot:(NSURL *)root showErrors:(BOOL)show
{
    NSURL *bin = [[root URLByAppendingPathComponent:@"EP9" isDirectory:YES] URLByAppendingPathComponent:@"TSBin" isDirectory:YES];
    NSURL *exe = [bin URLByAppendingPathComponent:@"Sims2EP9.exe"];
    NSURL *dll = [bin URLByAppendingPathComponent:@"ijl15.dll"];
    NSString *exeHash = S2SHA256ForFile(exe);
    NSString *dllHash = S2SHA256ForFile(dll);
    BOOL valid = [exeHash isEqualToString:kExecutableSHA256] && [dllHash isEqualToString:kJpegLibrarySHA256];
    if (!valid && show) {
        [self showMessage:@"Unsupported game files" message:@"This port currently targets the hash-pinned Sims 2 Legacy Collection executable and ijl15.dll. Choose the correct game installation folder; other releases have not been verified."];
    }
    return valid;
}

- (void)importGameFolder
{
    UIDocumentPickerViewController *picker = [[UIDocumentPickerViewController alloc] initForOpeningContentTypes:@[UTTypeFolder] asCopy:NO];
    picker.delegate = self;
    picker.allowsMultipleSelection = NO;
    [self presentViewController:picker animated:YES completion:nil];
}

- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls
{
    (void)controller;
    NSURL *source = urls.firstObject;
    if (!source) return;
    BOOL scoped = [source startAccessingSecurityScopedResource];
    @try {
        if (![self verifyGameAtRoot:source showErrors:YES]) return;
        NSURL *parent = S2ApplicationSupportDirectory();
        NSURL *destination = [parent URLByAppendingPathComponent:@"Game" isDirectory:YES];
        NSFileManager *fm = NSFileManager.defaultManager;
        NSURL *staging = [parent URLByAppendingPathComponent:@"Game.importing" isDirectory:YES];
        [fm removeItemAtURL:staging error:nil];
        NSError *error = nil;
        if (![fm copyItemAtURL:source toURL:staging error:&error]) {
            [self showMessage:@"Import failed" message:error.localizedDescription ?: @"The selected folder could not be copied."];
            return;
        }
        if (![self verifyGameAtRoot:staging showErrors:YES]) {
            [fm removeItemAtURL:staging error:nil];
            return;
        }
        [fm removeItemAtURL:destination error:nil];
        if (![fm moveItemAtURL:staging toURL:destination error:&error]) {
            [self showMessage:@"Import failed" message:error.localizedDescription ?: @"The verified game folder could not be installed."];
            return;
        }
        self.gameRootURL = destination;
        self.launchButton.enabled = YES;
#if defined(S2_ENGINE_LINKED)
        self.statusLabel.text = @"Game files verified and imported. Ready to launch.";
#else
        self.statusLabel.text = @"Game files verified and imported. Native engine integration is still in progress.";
#endif
    } @finally {
        if (scoped) [source stopAccessingSecurityScopedResource];
    }
}

- (void)startGame
{
#if defined(S2_ENGINE_LINKED)
    if (self.engineRunning || !self.gameRootURL) return;
    self.engineRunning = YES;
    self.launchButton.enabled = NO;
    self.importButton.enabled = NO;
    self.statusLabel.text = @"Starting The Sims 2…";
    self.panelView.hidden = YES;
    [self.metalView becomeFirstResponder];
    NSURL *base = S2ApplicationSupportDirectory();
    NSString *game = self.gameRootURL.path;
    NSString *data = [[base URLByAppendingPathComponent:@"Data" isDirectory:YES] path];
    NSString *cache = [[base URLByAppendingPathComponent:@"Cache" isDirectory:YES] path];
    NSString *images = [[NSBundle mainBundle] resourcePath];
    s2r_ios_renderer_init(cache.UTF8String);
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        extern int void_game_main(const char *game, const char *data, const char *images, int selftest);
        int result = void_game_main(game.UTF8String, data.UTF8String, images.UTF8String, 0);
        dispatch_async(dispatch_get_main_queue(), ^{
            [self finishGameWithCode:result];
        });
    });
#else
    [self showMessage:@"Runtime not linked" message:@"The launcher and game-file verifier are ready, but this build does not contain the generated Sims 2 engine. The original game files are imported locally and are not bundled in the app."];
#endif
}

- (void)gameExited:(NSNotification *)notification
{
    int code = [notification.userInfo[@"exitCode"] intValue];
    [self finishGameWithCode:code];
}

- (void)finishGameWithCode:(int)code
{
    self.engineRunning = NO;
    self.panelView.hidden = NO;
    self.importButton.enabled = YES;
    /* The host process state is not reinitializable in-process after ExitProcess. */
    self.launchButton.enabled = NO;
    self.statusLabel.text = [NSString stringWithFormat:
        @"Game process exited (%d). Relaunch the app to start again.", code];
}

- (void)rendererPresented
{
    self.statusLabel.text = @"The renderer presented its first frame.";
}

- (void)rendererFailed:(NSNotification *)notification
{
    NSString *reason = notification.userInfo[@"reason"] ?: @"Unknown renderer failure";
    BOOL lost = [notification.userInfo[@"deviceLost"] boolValue];
    [self showMessage:lost ? @"Graphics device lost" : @"Renderer failed to start" message:reason];
    self.engineRunning = NO;
    self.panelView.hidden = NO;
    self.importButton.enabled = YES;
    self.launchButton.enabled = NO;
}

- (void)showMessage:(NSString *)title message:(NSString *)message
{
    dispatch_async(dispatch_get_main_queue(), ^{
        UIAlertController *alert = [UIAlertController alertControllerWithTitle:title message:message preferredStyle:UIAlertControllerStyleAlert];
        [alert addAction:[UIAlertAction actionWithTitle:@"OK" style:UIAlertActionStyleDefault handler:nil]];
        [self presentViewController:alert animated:YES completion:nil];
    });
}

@end
