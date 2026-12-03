#import "RootViewController.h"
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import <CommonCrypto/CommonDigest.h>
#include <limits.h>
#import "metal_window.h"
#import "s2r_ios_bridge.h"

extern NSString * const S2RendererFramePresentedNotification;
extern NSString * const S2RendererFailureNotification;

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

    self.metalView = [[S2MetalView alloc] initWithFrame:self.view.bounds];
    self.metalView.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    self.metalView.contentScaleFactor = UIScreen.mainScreen.scale;
    [self.view addSubview:self.metalView];

    UIVisualEffectView *panel = [[UIVisualEffectView alloc] initWithEffect:[UIBlurEffect effectWithStyle:UIBlurEffectStyleSystemChromeMaterialDark]];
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

    [self reconcileImportTransaction];
    [self loadPreviouslyImportedGame];
}

- (void)dealloc
{
    [NSNotificationCenter.defaultCenter removeObserver:self];
}

- (NSURL *)gameDirectoryNamed:(NSString *)name
{
    return [S2ApplicationSupportDirectory() URLByAppendingPathComponent:name isDirectory:YES];
}

- (unsigned long long)folderBytesAtURL:(NSURL *)root safe:(BOOL *)safe
{
    NSFileManager *fm = NSFileManager.defaultManager;
    NSNumber *isDirectory = nil;
    NSNumber *isSymlink = nil;
    NSError *error = nil;
    if (![root getResourceValue:&isDirectory forKey:NSURLIsDirectoryKey error:&error] ||
        !isDirectory.boolValue) {
        if (safe) *safe = NO;
        return 0;
    }
    [root getResourceValue:&isSymlink forKey:NSURLIsSymbolicLinkKey error:nil];
    if (isSymlink.boolValue) {
        if (safe) *safe = NO;
        return 0;
    }

    unsigned long long total = 0;
    NSDirectoryEnumerator *enumerator = [fm enumeratorAtURL:root
        includingPropertiesForKeys:@[NSURLIsDirectoryKey, NSURLIsSymbolicLinkKey, NSURLFileSizeKey]
        options:0 errorHandler:^BOOL(NSURL *url, NSError *enumerationError) {
            (void)url; (void)enumerationError;
            if (safe) *safe = NO;
            return NO;
        }];
    for (NSURL *item in enumerator) {
        NSNumber *directory = nil, *symlink = nil, *size = nil;
        NSError *itemError = nil;
        if (![item getResourceValue:&directory forKey:NSURLIsDirectoryKey error:&itemError] ||
            itemError ||
            ![item getResourceValue:&symlink forKey:NSURLIsSymbolicLinkKey error:&itemError] ||
            itemError) {
            if (safe) *safe = NO;
            continue;
        }
        if (symlink.boolValue) {
            if (safe) *safe = NO;
            [enumerator skipDescendants];
            continue;
        }
        if (!directory.boolValue) {
            if (![item getResourceValue:&size forKey:NSURLFileSizeKey error:&itemError] || itemError) {
                if (safe) *safe = NO;
                continue;
            }
            unsigned long long bytes = size.unsignedLongLongValue;
            if (ULLONG_MAX - total < bytes) {
                if (safe) *safe = NO;
                return ULLONG_MAX;
            }
            total += bytes;
        }
    }
    return total;
}

- (BOOL)hasImportCapacityForSource:(NSURL *)source errorMessage:(NSString **)message
{
    BOOL safe = YES;
    unsigned long long bytes = [self folderBytesAtURL:source safe:&safe];
    if (!safe || bytes == 0 || bytes == ULLONG_MAX) {
        if (message) *message = @"The selected folder could not be measured safely. Symbolic links or unreadable files are not supported.";
        return NO;
    }
    NSURL *volume = [S2ApplicationSupportDirectory() URLByAppendingPathComponent:@"."];
    NSNumber *available = nil;
    NSError *error = nil;
    if (![volume getResourceValue:&available forKey:NSURLVolumeAvailableCapacityForImportantUsageKey error:&error] ||
        !available || available.longLongValue < 0) {
        if (message) *message = @"Could not verify available storage before import. Free up storage and try again.";
        return NO;
    }
    const unsigned long long reserve = 128ULL * 1024ULL * 1024ULL;
    unsigned long long required = bytes > ULLONG_MAX - reserve ? ULLONG_MAX : bytes + reserve;
    if (available.unsignedLongLongValue < required) {
        double needGB = (double)required / (1024.0 * 1024.0 * 1024.0);
        double freeGB = (double)available.unsignedLongLongValue / (1024.0 * 1024.0 * 1024.0);
        if (message) *message = [NSString stringWithFormat:@"Not enough free space. Import needs approximately %.2f GB including safety space; %.2f GB is available.", needGB, freeGB];
        return NO;
    }
    return YES;
}

- (void)reconcileImportTransaction
{
    NSFileManager *fm = NSFileManager.defaultManager;
    NSURL *destination = [self gameDirectoryNamed:@"Game"];
    NSURL *previous = [self gameDirectoryNamed:@"Game.previous"];
    NSURL *staging = [self gameDirectoryNamed:@"Game.importing"];
    BOOL destinationExists = [fm fileExistsAtPath:destination.path];
    BOOL previousExists = [fm fileExistsAtPath:previous.path];
    BOOL stagingExists = [fm fileExistsAtPath:staging.path];
    BOOL destinationValid = destinationExists && [self verifyGameAtRoot:destination showErrors:NO];
    BOOL previousValid = previousExists && [self verifyGameAtRoot:previous showErrors:NO];

    if (destinationValid) {
        if (previousExists) [fm removeItemAtURL:previous error:nil];
        if (stagingExists) [fm removeItemAtURL:staging error:nil];
        return;
    }
    if (previousValid) {
        if (destinationExists && ![fm removeItemAtURL:destination error:nil]) {
            self.statusLabel.text = @"An interrupted import was detected. The previous verified game is preserved for recovery.";
            return;
        }
        NSError *restoreError = nil;
        if ([fm moveItemAtURL:previous toURL:destination error:&restoreError] &&
            [self verifyGameAtRoot:destination showErrors:NO]) {
            if (stagingExists) [fm removeItemAtURL:staging error:nil];
            self.statusLabel.text = @"Recovered the previous verified game after an interrupted import.";
            return;
        }
        self.statusLabel.text = [NSString stringWithFormat:@"Game recovery needs attention: %@", restoreError.localizedDescription ?: @"the previous game could not be restored."];
        return;
    }
    if (stagingExists && ![self verifyGameAtRoot:staging showErrors:NO]) {
        [fm removeItemAtURL:staging error:nil];
    }
    if (stagingExists && [fm fileExistsAtPath:staging.path]) {
        self.statusLabel.text = @"An interrupted import was found. The staged copy was preserved; import again to complete installation safely.";
    }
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

        NSString *capacityError = nil;
        if (![self hasImportCapacityForSource:source errorMessage:&capacityError]) {
            [self showMessage:@"Not enough safe storage" message:capacityError ?: @"The selected folder cannot be imported safely."];
            return;
        }

        NSURL *destination = [self gameDirectoryNamed:@"Game"];
        NSURL *staging = [self gameDirectoryNamed:@"Game.importing"];
        NSURL *previous = [self gameDirectoryNamed:@"Game.previous"];
        NSFileManager *fm = NSFileManager.defaultManager;
        NSError *error = nil;

        [fm removeItemAtURL:staging error:nil];
        if (![fm copyItemAtURL:source toURL:staging error:&error]) {
            [self showMessage:@"Import failed" message:error.localizedDescription ?: @"The selected folder could not be copied."];
            return;
        }
        if (![self verifyGameAtRoot:staging showErrors:YES]) {
            [fm removeItemAtURL:staging error:nil];
            return;
        }

        BOOL hadDestination = [fm fileExistsAtPath:destination.path];
        if (hadDestination) {
            [fm removeItemAtURL:previous error:nil];
            if (![fm moveItemAtURL:destination toURL:previous error:&error]) {
                [self showMessage:@"Import failed" message:error.localizedDescription ?: @"The existing game could not be preserved before installation."];
                return;
            }
        }

        error = nil;
        if (![fm moveItemAtURL:staging toURL:destination error:&error]) {
            if (hadDestination && [fm fileExistsAtPath:previous.path]) {
                NSError *restoreError = nil;
                [fm moveItemAtURL:previous toURL:destination error:&restoreError];
            }
            [self showMessage:@"Import failed" message:error.localizedDescription ?: @"The verified game folder could not be installed. The previous game was retained when possible."];
            return;
        }

        if (![self verifyGameAtRoot:destination showErrors:NO]) {
            [fm removeItemAtURL:destination error:nil];
            if (hadDestination && [fm fileExistsAtPath:previous.path]) {
                NSError *restoreError = nil;
                [fm moveItemAtURL:previous toURL:destination error:&restoreError];
            }
            [self showMessage:@"Import verification failed" message:@"The installed copy did not pass its integrity check. The previous game was restored when available."];
            return;
        }

        [fm removeItemAtURL:previous error:nil];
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
            self.engineRunning = NO;
            self.importButton.enabled = YES;
            self.launchButton.enabled = self.gameRootURL != nil;
            self.statusLabel.text = [NSString stringWithFormat:@"Game process exited (%d).", result];
        });
    });
#else
    [self showMessage:@"Runtime not linked" message:@"The launcher and game-file verifier are ready, but this build does not contain the generated Sims 2 engine. The original game files are imported locally and are not bundled in the app."];
#endif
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
    self.importButton.enabled = YES;
    self.launchButton.enabled = self.gameRootURL != nil;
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
