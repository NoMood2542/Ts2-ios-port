#import "RootViewController.h"
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#include <limits.h>
#include <stdlib.h>
#include <stdint.h>
#include <pthread.h>
#import "S2ZipImporter.h"
#import "S2RuntimeAssets.h"
#import "S2NeighborhoodBackup.h"
#import "metal_window.h"
#import "s2r_ios_bridge.h"
#import "S2TouchOverlay.h"
#import "S2GamepadController.h"

#ifndef S2_IOS_LAUNCHER_ONLY
extern void void_clock_pause(int paused);
extern void void_files_flush_for_pause(void);
extern void void_registry_flush(void);
extern int void_neighborhood_active(int interaction);
extern int void_neighborhood_background(void);
#endif



/* Match the Original launcher's Install.child(): Windows game paths are case-insensitive. */
static NSURL *S2ChildURL(NSURL *parent, NSString *component)
{
    NSFileManager *fm = NSFileManager.defaultManager;
    NSArray<NSURL *> *children = [fm contentsOfDirectoryAtURL:parent
        includingPropertiesForKeys:@[NSURLIsDirectoryKey] options:0 error:nil];
    for (NSURL *child in children) {
        if ([child.lastPathComponent caseInsensitiveCompare:component] == NSOrderedSame) return child;
    }
    return nil;
}

static NSURL *S2ResolveRelativePath(NSURL *root, NSString *relative)
{
    NSURL *current = root;
    for (NSString *part in [relative componentsSeparatedByString:@"/"]) {
        if (part.length == 0) continue;
        current = S2ChildURL(current, part);
        if (!current) return nil;
    }
    return current;
}

static BOOL S2IsDirectory(NSURL *url)
{
    NSNumber *isDirectory = nil;
    return url && [url getResourceValue:&isDirectory forKey:NSURLIsDirectoryKey error:nil]
        && isDirectory.boolValue;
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

/* Keep the Legacy game-language values identical to Android GamePreferences.CODES
   and the native resolver in android/host/sims2_shims.c. */
static NSArray<NSDictionary<NSString *, NSString *> *> *S2GameLanguageChoices(void)
{
    static NSArray *choices;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        choices = @[
            @{@"code": @"system", @"title": @"System language (English fallback)"},
            @{@"code": @"english", @"title": @"English"},
            @{@"code": @"french", @"title": @"Français"},
            @{@"code": @"german", @"title": @"Deutsch"},
            @{@"code": @"italian", @"title": @"Italiano"},
            @{@"code": @"spanish", @"title": @"Español"},
            @{@"code": @"swedish", @"title": @"Svenska"},
            @{@"code": @"finnish", @"title": @"Suomi"},
            @{@"code": @"dutch", @"title": @"Nederlands"},
            @{@"code": @"danish", @"title": @"Dansk"},
            @{@"code": @"brazilian", @"title": @"Português (Brasil)"},
            @{@"code": @"czech", @"title": @"Čeština"},
            @{@"code": @"japanese", @"title": @"日本語"},
            @{@"code": @"koreana", @"title": @"한국어"},
            @{@"code": @"russian", @"title": @"Русский"},
            @{@"code": @"schinese", @"title": @"简体中文"},
            @{@"code": @"tchinese", @"title": @"繁體中文"},
            @{@"code": @"polish", @"title": @"Polski"},
            @{@"code": @"thai", @"title": @"ไทย"},
            @{@"code": @"norwegian", @"title": @"Norsk"},
            @{@"code": @"portuguese", @"title": @"Português"},
            @{@"code": @"hungarian", @"title": @"Magyar"}
        ];
    });
    return choices;
}

static NSString *S2SelectedGameLanguage(void)
{
    NSString *saved = [NSUserDefaults.standardUserDefaults stringForKey:@"game_language"];
    for (NSDictionary *choice in S2GameLanguageChoices()) {
        if ([choice[@"code"] isEqualToString:saved]) return saved;
    }
    return @"system";
}

/* Mirror GamePreferences.systemLanguage(Locale): the native guest resolver
   accepts these Steam language names, not raw BCP-47 tags such as th-TH. */
static NSString *S2SystemGameLanguage(void)
{
    NSString *identifier = NSLocale.preferredLanguages.firstObject ?: @"en";
    NSLocale *locale = [[NSLocale alloc] initWithLocaleIdentifier:identifier];
    NSString *language = [[locale objectForKey:NSLocaleLanguageCode] lowercaseString] ?: @"en";
    NSString *country = [[locale objectForKey:NSLocaleCountryCode] uppercaseString] ?: @"";
    NSString *script = [[locale objectForKey:NSLocaleScriptCode] capitalizedString] ?: @"";

    if ([language isEqualToString:@"pt"])
        return [country isEqualToString:@"BR"] ? @"brazilian" : @"portuguese";
    if ([language isEqualToString:@"zh"])
        return ([script isEqualToString:@"Hant"] ||
                [@[@"TW", @"HK", @"MO"] containsObject:country]) ? @"tchinese" : @"schinese";
    if ([language isEqualToString:@"nb"] || [language isEqualToString:@"nn"] ||
        [language isEqualToString:@"no"]) return @"norwegian";

    NSDictionary *mapping = @{
        @"en": @"english", @"fr": @"french", @"de": @"german",
        @"it": @"italian", @"es": @"spanish", @"sv": @"swedish",
        @"fi": @"finnish", @"nl": @"dutch", @"da": @"danish",
        @"cs": @"czech", @"ja": @"japanese", @"ko": @"koreana",
        @"ru": @"russian", @"pl": @"polish", @"th": @"thai",
        @"hu": @"hungarian"
    };
    return mapping[language] ?: @"english";
}

@interface RootViewController () <UIDocumentPickerDelegate>
@property (nonatomic, strong) S2MetalView *metalView;
@property (nonatomic, strong) S2TouchOverlay *touchOverlay;
@property (nonatomic, strong) S2GamepadController *gamepadController;
@property (nonatomic, strong) UILabel *statusLabel;
@property (nonatomic, strong) UIButton *importButton;
@property (nonatomic, strong) UIButton *launchButton;
@property (nonatomic, strong) UIButton *languageButton;
@property (nonatomic, strong) UIButton *diagnosticsButton;
@property (nonatomic, strong) UIActivityIndicatorView *importSpinner;
@property (nonatomic, strong) UIVisualEffectView *panelView;
@property (nonatomic, strong) NSURL *gameRootURL;
@property (nonatomic, assign) BOOL engineRunning;
@property (nonatomic, assign) BOOL rendererHasPresented;
#ifndef S2_IOS_LAUNCHER_ONLY
@property (nonatomic, assign) UIBackgroundTaskIdentifier lifecycleFlushTask;
#endif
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

    self.touchOverlay = [[S2TouchOverlay alloc] initWithFrame:self.view.bounds];
    self.touchOverlay.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    self.touchOverlay.hidden = YES;
    [self.view addSubview:self.touchOverlay];
    self.gamepadController = [[S2GamepadController alloc] initWithOverlay:self.touchOverlay];

#ifndef S2_IOS_LAUNCHER_ONLY
    self.lifecycleFlushTask = UIBackgroundTaskInvalid;
    NSNotificationCenter *lifecycleNotifications = NSNotificationCenter.defaultCenter;
    [lifecycleNotifications addObserver:self selector:@selector(applicationWillResignActive:)
        name:UIApplicationWillResignActiveNotification object:nil];
    [lifecycleNotifications addObserver:self selector:@selector(applicationDidBecomeActive:)
        name:UIApplicationDidBecomeActiveNotification object:nil];
    [lifecycleNotifications addObserver:self selector:@selector(applicationDidEnterBackground:)
        name:UIApplicationDidEnterBackgroundNotification object:nil];
#endif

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
    self.statusLabel.text = @"Import your Sims 2 game data folder to continue.";
    self.statusLabel.font = [UIFont systemFontOfSize:14 weight:UIFontWeightMedium];
    self.statusLabel.textColor = UIColor.whiteColor;
    self.statusLabel.numberOfLines = 0;

    self.importButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.importButton.translatesAutoresizingMaskIntoConstraints = NO;
    [self.importButton setTitle:@"Import game folder or ZIP" forState:UIControlStateNormal];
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

    self.languageButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.languageButton.translatesAutoresizingMaskIntoConstraints = NO;
    self.languageButton.backgroundColor = UIColor.darkGrayColor;
    [self.languageButton setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
    self.languageButton.titleLabel.font = [UIFont systemFontOfSize:15 weight:UIFontWeightSemibold];
    self.languageButton.layer.cornerRadius = 10.0;
    self.languageButton.accessibilityLabel = @"Choose game language";
    [self.languageButton addTarget:self action:@selector(chooseGameLanguage) forControlEvents:UIControlEventTouchUpInside];
    [self updateGameLanguageButtonTitle];

    UILabel *swipeSettingLabel = [[UILabel alloc] init];
    swipeSettingLabel.text = @"UI swipe controls";
    swipeSettingLabel.font = [UIFont systemFontOfSize:15 weight:UIFontWeightMedium];
    swipeSettingLabel.textColor = UIColor.whiteColor;
    UISwitch *swipeSettingSwitch = [[UISwitch alloc] init];
    id savedSwipeSetting = [NSUserDefaults.standardUserDefaults objectForKey:@"ui_swipe_controls"];
    swipeSettingSwitch.on = savedSwipeSetting ? [savedSwipeSetting boolValue] : YES;
    swipeSettingSwitch.accessibilityLabel = @"Enable UI swipe controls";
    [swipeSettingSwitch addTarget:self action:@selector(uiSwipeControlsChanged:) forControlEvents:UIControlEventValueChanged];
    UIStackView *swipeSettingRow = [[UIStackView alloc] initWithArrangedSubviews:@[swipeSettingLabel, swipeSettingSwitch]];
    swipeSettingRow.axis = UILayoutConstraintAxisHorizontal;
    swipeSettingRow.alignment = UIStackViewAlignmentCenter;
    swipeSettingRow.distribution = UIStackViewDistributionEqualSpacing;

    self.importSpinner = [[UIActivityIndicatorView alloc] initWithActivityIndicatorStyle:UIActivityIndicatorViewStyleMedium];
    self.importSpinner.color = UIColor.whiteColor;
    self.importSpinner.hidesWhenStopped = YES;

    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[title, self.statusLabel, self.importSpinner, self.importButton, self.launchButton, self.languageButton, swipeSettingRow]];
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
        [self.launchButton.heightAnchor constraintEqualToConstant:48],
        [self.languageButton.heightAnchor constraintEqualToConstant:44]
    ]];


    self.diagnosticsButton = [UIButton buttonWithType:UIButtonTypeSystem];
    self.diagnosticsButton.translatesAutoresizingMaskIntoConstraints = NO;
    [self.diagnosticsButton setTitle:@"LOG · WAITING" forState:UIControlStateNormal];
    self.diagnosticsButton.titleLabel.font = [UIFont systemFontOfSize:12 weight:UIFontWeightBold];
    self.diagnosticsButton.backgroundColor = [UIColor colorWithWhite:0 alpha:0.78];
    [self.diagnosticsButton setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
    self.diagnosticsButton.layer.cornerRadius = 9.0;
    self.diagnosticsButton.accessibilityLabel = @"Copy renderer diagnostics";
    NSString *previousLogPath = [[[S2ApplicationSupportDirectory() URLByAppendingPathComponent:@"Data" isDirectory:YES]
        URLByAppendingPathComponent:@"sims2.log"] path];
    self.diagnosticsButton.hidden = ![NSFileManager.defaultManager fileExistsAtPath:previousLogPath];
    [self.diagnosticsButton addTarget:self action:@selector(showRendererDiagnostics) forControlEvents:UIControlEventTouchUpInside];
    [self.view addSubview:self.diagnosticsButton];
    [NSLayoutConstraint activateConstraints:@[
        [self.diagnosticsButton.topAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.topAnchor constant:8],
        [self.diagnosticsButton.trailingAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.trailingAnchor constant:-8],
        [self.diagnosticsButton.widthAnchor constraintGreaterThanOrEqualToConstant:112],
        [self.diagnosticsButton.heightAnchor constraintEqualToConstant:34]
    ]];

    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(rendererPresented) name:S2RendererFramePresentedNotification object:nil];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(rendererFailed:) name:S2RendererFailureNotification object:nil];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(gameExited:) name:S2GameExitedNotification object:nil];

    [self loadPreviouslyImportedGame];
}

- (void)updateGameLanguageButtonTitle
{
    NSString *selected = S2SelectedGameLanguage();
    NSString *title = @"System language (English fallback)";
    for (NSDictionary *choice in S2GameLanguageChoices()) {
        if ([choice[@"code"] isEqualToString:selected]) {
            title = choice[@"title"];
            break;
        }
    }
    [self.languageButton setTitle:[NSString stringWithFormat:@"Game language · %@", title]
                         forState:UIControlStateNormal];
}

- (void)chooseGameLanguage
{
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"Game language"
        message:@"Uses the game's original language selection and localization resources. Changes apply the next time the game starts."
        preferredStyle:UIAlertControllerStyleActionSheet];
    NSString *selected = S2SelectedGameLanguage();
    for (NSDictionary *choice in S2GameLanguageChoices()) {
        NSString *code = choice[@"code"];
        NSString *title = choice[@"title"];
        if ([code isEqualToString:selected]) title = [@"✓ " stringByAppendingString:title];
        [alert addAction:[UIAlertAction actionWithTitle:title style:UIAlertActionStyleDefault
            handler:^(__unused UIAlertAction *action) {
                [NSUserDefaults.standardUserDefaults setObject:code forKey:@"game_language"];
                [self updateGameLanguageButtonTitle];
            }]];
    }
    [alert addAction:[UIAlertAction actionWithTitle:@"Cancel" style:UIAlertActionStyleCancel handler:nil]];
    if (UI_USER_INTERFACE_IDIOM() == UIUserInterfaceIdiomPad) {
        alert.popoverPresentationController.sourceView = self.languageButton;
        alert.popoverPresentationController.sourceRect = self.languageButton.bounds;
    }
    [self presentViewController:alert animated:YES completion:nil];
}

- (void)uiSwipeControlsChanged:(UISwitch *)sender
{
    [NSUserDefaults.standardUserDefaults setBool:sender.isOn forKey:@"ui_swipe_controls"];
    UIAccessibilityPostNotification(UIAccessibilityAnnouncementNotification,
        sender.isOn ? @"UI swipe controls enabled." : @"UI swipe controls disabled.");
}


#ifndef S2_IOS_LAUNCHER_ONLY
- (void)applicationWillResignActive:(NSNotification *)notification
{
    (void)notification;
    if (!self.engineRunning) return;
    NSLog(@"[lifecycle] pausing Sims 2 clock before inactive state");
    void_clock_pause(1);
    [self.touchOverlay cancelActiveTouches];
}

- (void)applicationDidBecomeActive:(NSNotification *)notification
{
    (void)notification;
    if (!self.engineRunning) return;
    if (!void_neighborhood_active(0)) {
        NSLog(@"[lifecycle] ERROR: could not rearm neighborhood save tracker; keeping game clock paused");
        return;
    }
    void_clock_pause(0);
    [self.touchOverlay cancelActiveTouches];
    NSLog(@"[lifecycle] Sims 2 clock resumed; neighborhood tracker armed");
}

- (void)endLifecycleFlushTask
{
    UIBackgroundTaskIdentifier task = UIBackgroundTaskInvalid;
    @synchronized (self) {
        task = self.lifecycleFlushTask;
        self.lifecycleFlushTask = UIBackgroundTaskInvalid;
    }
    if (task != UIBackgroundTaskInvalid)
        [UIApplication.sharedApplication endBackgroundTask:task];
}

- (void)applicationDidEnterBackground:(NSNotification *)notification
{
    (void)notification;
    if (!self.engineRunning) return;
    UIApplication *application = UIApplication.sharedApplication;
    @synchronized (self) {
        if (self.lifecycleFlushTask != UIBackgroundTaskInvalid) return;
        self.lifecycleFlushTask = [application beginBackgroundTaskWithName:@"Sims2 Neighborhood Save Flush"
            expirationHandler:^{
                NSLog(@"[lifecycle] background save flush task expired; keeping session marker conservative");
                dispatch_async(dispatch_get_main_queue(), ^{ [self endLifecycleFlushTask]; });
            }];
    }
    if (self.lifecycleFlushTask == UIBackgroundTaskInvalid) {
        NSLog(@"[lifecycle] could not obtain background time for save flush");
        return;
    }
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        void_files_flush_for_pause();
        void_registry_flush();
        __block int clean = 0;
        dispatch_sync(dispatch_get_main_queue(), ^{
            if (UIApplication.sharedApplication.applicationState == UIApplicationStateBackground)
                clean = void_neighborhood_background();
        });
        NSLog(@"[lifecycle] background flush complete; neighborhood clean=%d", clean);
        dispatch_async(dispatch_get_main_queue(), ^{ [self endLifecycleFlushTask]; });
    });
}
#endif

- (void)dealloc
{
#ifndef S2_IOS_LAUNCHER_ONLY
    [self endLifecycleFlushTask];
#endif
    [NSNotificationCenter.defaultCenter removeObserver:self];
}

- (NSURL *)quarantineUnverifiedGameAtURL:(NSURL *)game parent:(NSURL *)parent error:(NSError **)error
{
    NSFileManager *fm = NSFileManager.defaultManager;
    if (![fm fileExistsAtPath:game.path]) return nil;
    NSString *baseName = @"Game.unverified";
    NSURL *target = [parent URLByAppendingPathComponent:baseName isDirectory:YES];
    NSUInteger suffix = 1;
    while ([fm fileExistsAtPath:target.path]) {
        target = [parent URLByAppendingPathComponent:[NSString stringWithFormat:@"%@.%lu", baseName, (unsigned long)suffix]
                                         isDirectory:YES];
        if (++suffix == NSUIntegerMax) {
            if (error) *error = [NSError errorWithDomain:@"Sims2ImportRecovery" code:1
                userInfo:@{NSLocalizedDescriptionKey: @"Could not allocate a safe quarantine name."}];
            return nil;
        }
    }
    if (![fm moveItemAtURL:game toURL:target error:error]) return nil;
    return target;
}

- (void)loadPreviouslyImportedGame
{
    NSURL *parent = S2ApplicationSupportDirectory();
    NSURL *root = [parent URLByAppendingPathComponent:@"Game" isDirectory:YES];
    NSURL *previous = [parent URLByAppendingPathComponent:@"Game.previous" isDirectory:YES];
    NSURL *staging = [parent URLByAppendingPathComponent:@"Game.importing" isDirectory:YES];
    NSURL *normalized = [parent URLByAppendingPathComponent:@"Game.normalized" isDirectory:YES];
    NSFileManager *fm = NSFileManager.defaultManager;
    BOOL gameValid = [self verifyGameAtRoot:root showErrors:NO];
    BOOL previousValid = [self verifyGameAtRoot:previous showErrors:NO];

    /* Recover only complete, marker-verified trees. A valid installed Game always wins. */
    if (gameValid) {
        [fm removeItemAtURL:staging error:nil];
        [fm removeItemAtURL:normalized error:nil];
        [fm removeItemAtURL:previous error:nil];
    } else if (previousValid) {
        NSError *recoveryError = nil;
        NSURL *quarantined = [self quarantineUnverifiedGameAtURL:root parent:parent error:&recoveryError];
        if (![fm fileExistsAtPath:root.path] || quarantined) {
            if ([fm moveItemAtURL:previous toURL:root error:&recoveryError]) {
                [fm removeItemAtURL:staging error:nil];
                [fm removeItemAtURL:normalized error:nil];
                self.statusLabel.text = quarantined
                    ? @"Recovered the previous verified import. The unverified folder was preserved separately."
                    : @"Recovered the previous verified game import after an interrupted update.";
            } else {
                if (quarantined) [fm moveItemAtURL:quarantined toURL:root error:nil];
                self.statusLabel.text = [NSString stringWithFormat:@"Previous game data found but could not be restored: %@", recoveryError.localizedDescription ?: @"unknown file error"];
            }
        } else {
            self.statusLabel.text = [NSString stringWithFormat:@"Could not preserve the unverified game folder: %@", recoveryError.localizedDescription ?: @"unknown file error"];
        }
    } else {
        /* A verified staging tree may be recovered, but never delete an existing unverified Game tree. */
        NSURL *candidate = [self verifyGameAtRoot:staging showErrors:NO] ? staging :
                           ([self verifyGameAtRoot:normalized showErrors:NO] ? normalized : nil);
        if (candidate) {
            NSError *recoveryError = nil;
            NSURL *quarantined = [self quarantineUnverifiedGameAtURL:root parent:parent error:&recoveryError];
            if (![fm fileExistsAtPath:root.path] || quarantined) {
                if ([fm moveItemAtURL:candidate toURL:root error:&recoveryError]) {
                    [fm removeItemAtURL:staging error:nil];
                    [fm removeItemAtURL:normalized error:nil];
                    self.statusLabel.text = quarantined
                        ? @"Recovered a complete import. The previous unverified folder was preserved separately."
                        : @"Recovered a complete, verified game import after an interrupted installation.";
                } else {
                    if (quarantined) [fm moveItemAtURL:quarantined toURL:root error:nil];
                    self.statusLabel.text = [NSString stringWithFormat:@"A complete import was found but could not be restored: %@", recoveryError.localizedDescription ?: @"unknown file error"];
                }
            } else {
                self.statusLabel.text = [NSString stringWithFormat:@"Could not preserve the unverified game folder: %@", recoveryError.localizedDescription ?: @"unknown file error"];
            }
        } else if (![fm fileExistsAtPath:root.path]) {
            [fm removeItemAtURL:staging error:nil];
            [fm removeItemAtURL:normalized error:nil];
        }
    }

    if ([self verifyGameAtRoot:root showErrors:NO]) {
        self.gameRootURL = root;
        self.launchButton.enabled = YES;
#if defined(S2_ENGINE_LINKED)
        self.statusLabel.text = @"Supported game files verified. Ready to launch.";
#else
        self.statusLabel.text = @"Supported game files verified. The native game runtime is not linked into this build yet.";
#endif
    } else {
        self.statusLabel.text = @"Select the game data folder containing Base/TSData and EP9/TSData.";
    }
}

- (BOOL)verifyGameAtRoot:(NSURL *)root showErrors:(BOOL)show
{
    /* Mirrors android/port.json and Install.missing() in the Original:
       required Base/TSData/, EP9/TSData/, plus the Legacy marker file. */
    NSURL *baseData = S2ResolveRelativePath(root, @"Base/TSData");
    NSURL *epData = S2ResolveRelativePath(root, @"EP9/TSData");
    NSURL *marker = S2ResolveRelativePath(root, @"EP9/TSData/Res/Config/globalProps.xml");
    NSNumber *markerSize = nil;
    BOOL markerReadable = marker
        && [marker getResourceValue:&markerSize forKey:NSURLFileSizeKey error:nil]
        && markerSize.unsignedLongLongValue > 0;
    BOOL valid = S2IsDirectory(baseData) && S2IsDirectory(epData) && markerReadable;
    if (!valid && show) {
        [self showMessage:@"Game data not recognized"
            message:@"Choose the Sims 2 Legacy game data folder. It must contain Base/TSData/, EP9/TSData/, and EP9/TSData/Res/Config/globalProps.xml. Folder names are matched without regard to case, as in the Original launcher."];
    }
    return valid;
}

- (NSURL *)findGameRootUnder:(NSURL *)root
{
    if ([self verifyGameAtRoot:root showErrors:NO]) return root;
    NSFileManager *fm = NSFileManager.defaultManager;
    NSDirectoryEnumerator<NSURL *> *enumerator = [fm enumeratorAtURL:root
        includingPropertiesForKeys:@[NSURLIsDirectoryKey]
        options:NSDirectoryEnumerationSkipsHiddenFiles
        errorHandler:^BOOL(NSURL *url, NSError *error) { return YES; }];
    NSUInteger visited = 0;
    for (NSURL *candidate in enumerator) {
        if (++visited > 20000) break;
        if ([self verifyGameAtRoot:candidate showErrors:NO]) return candidate;
        NSNumber *isDirectory = nil;
        [candidate getResourceValue:&isDirectory forKey:NSURLIsDirectoryKey error:nil];
        if (!isDirectory.boolValue) [enumerator skipDescendants];
    }
    return nil;
}

- (void)importGameFolder
{
    UIDocumentPickerViewController *picker = [[UIDocumentPickerViewController alloc] initForOpeningContentTypes:@[UTTypeFolder, [UTType typeWithFilenameExtension:@"zip"]] asCopy:NO];
    picker.delegate = self;
    picker.allowsMultipleSelection = NO;
    [self presentViewController:picker animated:YES completion:nil];
}

- (unsigned long long)directoryBytesAtURL:(NSURL *)url
{
    NSNumber *rootSymlink = nil;
    if (![url getResourceValue:&rootSymlink forKey:NSURLIsSymbolicLinkKey error:nil] ||
        rootSymlink.boolValue) return ULLONG_MAX;
    NSFileManager *fm = NSFileManager.defaultManager;
    __block BOOL enumerationFailed = NO;
    NSDirectoryEnumerator<NSURL *> *enumerator = [fm enumeratorAtURL:url
        includingPropertiesForKeys:@[NSURLIsDirectoryKey, NSURLIsSymbolicLinkKey, NSURLIsRegularFileKey, NSURLFileSizeKey]
        options:0 errorHandler:^BOOL(NSURL *item, NSError *error) {
            (void)item; (void)error; enumerationFailed = YES; return NO;
        }];
    unsigned long long total = 0;
    for (NSURL *item in enumerator) {
        NSNumber *directory = nil, *symlink = nil, *regular = nil, *size = nil;
        if (![item getResourceValue:&directory forKey:NSURLIsDirectoryKey error:nil] ||
            ![item getResourceValue:&symlink forKey:NSURLIsSymbolicLinkKey error:nil] ||
            ![item getResourceValue:&regular forKey:NSURLIsRegularFileKey error:nil]) return ULLONG_MAX;
        /* Folder imports must not copy symlinks or special files outside the
           user's selected game tree. ZIP imports enforce the same policy. */
        if (symlink.boolValue || (!directory.boolValue && !regular.boolValue)) return ULLONG_MAX;
        if (!directory.boolValue) {
            if (![item getResourceValue:&size forKey:NSURLFileSizeKey error:nil] || !size) return ULLONG_MAX;
            unsigned long long bytes = size.unsignedLongLongValue;
            if (ULLONG_MAX - total < bytes) return ULLONG_MAX;
            total += bytes;
        }
    }
    return enumerationFailed ? ULLONG_MAX : total;
}

- (BOOL)hasImportCapacityForBytes:(unsigned long long)required errorMessage:(NSString **)message
{
    NSURL *parent = S2ApplicationSupportDirectory();
    NSNumber *available = nil;
    NSError *capacityError = nil;
    [parent getResourceValue:&available forKey:NSURLVolumeAvailableCapacityKey error:&capacityError];
    /* Providers/filesystems may not expose capacity. Unknown is not a reason to reject an import. */
    if (!available || capacityError) return YES;
    const unsigned long long reserve = 512ULL * 1024ULL * 1024ULL;
    unsigned long long needed = required > ULLONG_MAX - reserve ? ULLONG_MAX : required + reserve;
    if (available.unsignedLongLongValue >= needed) return YES;
    if (message) *message = [NSString stringWithFormat:@"Not enough free storage. This import needs about %.1f GB plus a 0.5 GB safety margin; only %.1f GB is available. Free storage and try again.",
        (double)required / (1024.0 * 1024.0 * 1024.0),
        (double)available.unsignedLongLongValue / (1024.0 * 1024.0 * 1024.0)];
    return NO;
}

- (NSString *)performImportFromURL:(NSURL *)source
{
    NSURL *parent = S2ApplicationSupportDirectory();
    NSURL *destination = [parent URLByAppendingPathComponent:@"Game" isDirectory:YES];
    NSFileManager *fm = NSFileManager.defaultManager;
    NSURL *staging = [parent URLByAppendingPathComponent:@"Game.importing" isDirectory:YES];
    [fm removeItemAtURL:staging error:nil];
    NSError *error = nil;
    BOOL isDirectory = NO;
    [fm fileExistsAtPath:source.path isDirectory:&isDirectory];

    unsigned long long importBytes = 0;
    if (isDirectory) {
        importBytes = [self directoryBytesAtURL:source];
        if (importBytes == ULLONG_MAX) {
            return @"The selected folder contains symbolic links, special files, or unreadable entries. Select a normal game folder without links and try again.";
        }
    } else if ([source.pathExtension.lowercaseString isEqualToString:@"zip"]) {
        NSError *sizeError = nil;
        NSNumber *expanded = [S2ZipImporter expandedSizeOfArchiveAtURL:source error:&sizeError];
        if (!expanded) return sizeError.localizedDescription ?: @"Could not estimate the ZIP's expanded size.";
        importBytes = expanded.unsignedLongLongValue;
    } else {
        return @"Choose a game data folder or a .zip archive.";
    }
    NSString *capacityMessage = nil;
    if (![self hasImportCapacityForBytes:importBytes errorMessage:&capacityMessage]) return capacityMessage;

    [fm removeItemAtURL:staging error:nil];

    if (isDirectory) {
        /* Folder providers often expose a wrapper directory rather than the
           game root. Match the Android launcher's folder discovery. */
        NSURL *foundRoot = [self findGameRootUnder:source];
        if (!foundRoot) {
            return @"The selected folder must contain Base/TSData/, EP9/TSData/, and EP9/TSData/Res/Config/globalProps.xml, directly or inside one enclosing folder.";
        }
        if (![fm copyItemAtURL:foundRoot toURL:staging error:&error]) {
            return error.localizedDescription ?: @"The selected game folder could not be copied.";
        }
    } else {
        if (![source.pathExtension.lowercaseString isEqualToString:@"zip"]) {
            return @"Choose a game data folder or a .zip archive.";
        }
        if (![S2ZipImporter extractArchiveAtURL:source toURL:staging error:&error]) {
            [fm removeItemAtURL:staging error:nil];
            return error.localizedDescription ?: @"The archive could not be safely extracted.";
        }
        NSURL *foundRoot = [self findGameRootUnder:staging];
        if (!foundRoot) {
            [fm removeItemAtURL:staging error:nil];
            return @"The ZIP must contain Base/TSData/, EP9/TSData/, and EP9/TSData/Res/Config/globalProps.xml under one game folder.";
        }
        if (![foundRoot isEqual:staging]) {
            NSURL *normalized = [parent URLByAppendingPathComponent:@"Game.normalized" isDirectory:YES];
            [fm removeItemAtURL:normalized error:nil];
            if (![fm moveItemAtURL:foundRoot toURL:normalized error:&error]) {
                [fm removeItemAtURL:staging error:nil];
                return error.localizedDescription ?: @"Could not normalize the game folder.";
            }
            [fm removeItemAtURL:staging error:nil];
            staging = normalized;
        }
    }

    if (![self verifyGameAtRoot:staging showErrors:NO]) {
        [fm removeItemAtURL:staging error:nil];
        return @"The imported data does not contain the required Legacy game files.";
    }

    /* Transactional swap: keep the previous import until the new staging copy is installed. */
    NSURL *backup = [parent URLByAppendingPathComponent:@"Game.previous" isDirectory:YES];
    [fm removeItemAtURL:backup error:nil];
    BOOL hadPrevious = [fm fileExistsAtPath:destination.path];
    if (hadPrevious && ![fm moveItemAtURL:destination toURL:backup error:&error]) {
        [fm removeItemAtURL:staging error:nil];
        return error.localizedDescription ?: @"Could not preserve the previous game data.";
    }
    if (![fm moveItemAtURL:staging toURL:destination error:&error]) {
        if (hadPrevious) [fm moveItemAtURL:backup toURL:destination error:nil];
        [fm removeItemAtURL:staging error:nil];
        return error.localizedDescription ?: @"The verified game folder could not be installed.";
    }
    if (![self verifyGameAtRoot:destination showErrors:NO]) {
        [fm removeItemAtURL:destination error:nil];
        if (hadPrevious) [fm moveItemAtURL:backup toURL:destination error:nil];
        return @"The installed game data failed its final verification. The previous import has been restored when available.";
    }
    /* Do not destroy the rollback copy until the installed tree passes verification. */
    [fm removeItemAtURL:backup error:nil];
    [fm removeItemAtURL:[parent URLByAppendingPathComponent:@"Game.normalized" isDirectory:YES] error:nil];
    return nil;
}

- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls
{
    (void)controller;
    NSURL *source = urls.firstObject;
    if (!source) return;
    BOOL scoped = [source startAccessingSecurityScopedResource];

    self.importButton.enabled = NO;
    self.launchButton.enabled = NO;
    self.statusLabel.text = @"Importing game files…";
    [self.importSpinner startAnimating];

    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        NSString *failure = nil;
        @try {
            failure = [self performImportFromURL:source];
        } @catch (NSException *exception) {
            failure = exception.reason ?: @"The import operation failed unexpectedly.";
        } @finally {
            if (scoped) [source stopAccessingSecurityScopedResource];
        }

        dispatch_async(dispatch_get_main_queue(), ^{
            [self.importSpinner stopAnimating];
            self.importButton.enabled = YES;
            if (failure) {
                self.launchButton.enabled = self.gameRootURL != nil;
                self.statusLabel.text = self.gameRootURL
                    ? @"Import failed. The previous game data is still available."
                    : @"Import failed. Select a valid game data folder or ZIP.";
                [self showMessage:@"Game import failed" message:failure];
                return;
            }

            self.gameRootURL = [S2ApplicationSupportDirectory() URLByAppendingPathComponent:@"Game" isDirectory:YES];
            self.launchButton.enabled = YES;
#if defined(S2_ENGINE_LINKED)
            self.statusLabel.text = @"Game files verified and imported. Ready to launch.";
#else
            self.statusLabel.text = @"Game files verified and imported. Native engine integration is still in progress.";
#endif
        });
    });
}

- (void)startGame
{
#if defined(S2_ENGINE_LINKED)
    if (self.engineRunning || !self.gameRootURL) return;
    NSString *buildCommit = [NSBundle.mainBundle objectForInfoDictionaryKey:@"S2BuildCommitSHA"] ?: @"unknown";
    NSString *buildUpstream = [NSBundle.mainBundle objectForInfoDictionaryKey:@"S2BuildUpstreamSHA"] ?: @"unknown";
    NSString *buildOptimization = [NSBundle.mainBundle objectForInfoDictionaryKey:@"S2BuildOptLevel"] ?: @"unknown";
    NSString *buildMainSliceNS = [NSBundle.mainBundle objectForInfoDictionaryKey:@"S2BuildMainSliceNS"] ?: @"2000000";
    setenv("S2_BUILD_COMMIT_SHA", buildCommit.UTF8String ?: "unknown", 1);
    setenv("S2_BUILD_UPSTREAM_SHA", buildUpstream.UTF8String ?: "unknown", 1);
    setenv("S2_BUILD_OPT_LEVEL", buildOptimization.UTF8String ?: "unknown", 1);
    setenv("S2_IOS_MAIN_SLICE_NS", buildMainSliceNS.UTF8String ?: "2000000", 1);

    /* Match Android GamePreferences + GameActivity. The native game's existing
       s2_language_init() consumes PORT_OPTION_GAME_LANGUAGE and resolves
       "system" through S2_SYSTEM_LANGUAGE; no custom localization engine. */
    NSString *gameLanguage = S2SelectedGameLanguage();
    NSString *systemGameLanguage = S2SystemGameLanguage();
    setenv("S2_STEAM_LANGUAGE", "", 1);
    setenv("S2_LANGUAGE", "", 1);
    setenv("S2_SYSTEM_LANGUAGE", systemGameLanguage.UTF8String ?: "english", 1);
    setenv("PORT_OPTION_GAME_LANGUAGE", gameLanguage.UTF8String ?: "system", 1);
    NSLog(@"[language] selected=%@ system=%@", gameLanguage, systemGameLanguage);

    NSLog(@"[build] source_sha=%@ upstream_sha=%@ opt=%@ main_slice_ns=%@ engine=linked",
          buildCommit, buildUpstream, buildOptimization, buildMainSliceNS);
    self.engineRunning = YES;
    self.launchButton.enabled = NO;
    self.importButton.enabled = NO;
    self.statusLabel.text = @"Preparing game runtime resources…";
    [self.importSpinner startAnimating];
    NSURL *base = S2ApplicationSupportDirectory();
    NSString *game = self.gameRootURL.path;
    NSString *data = [[base URLByAppendingPathComponent:@"Data" isDirectory:YES] path];
    NSString *cache = [[base URLByAppendingPathComponent:@"Cache" isDirectory:YES] path];
    NSString *images = [[NSBundle mainBundle] resourcePath];
    /* Capture MoltenVK's Metal shader/pipeline compiler diagnostics on iOS. */
    setenv("MVK_CONFIG_LOG_LEVEL", "4", 1);
    setenv("MVK_CONFIG_DEBUG", "1", 1);
    s2r_ios_renderer_init(cache.UTF8String);
    /* The guest owns the interactive frame loop for the entire session.
       Keep it on a dedicated user-interactive queue rather than a background
       worker so Darwin does not throttle it behind non-interactive work. */
    dispatch_queue_attr_t engineAttributes =
        dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL,
                                                QOS_CLASS_USER_INTERACTIVE, 0);
    dispatch_queue_t engineQueue =
        dispatch_queue_create("com.nomood.sims2.engine", engineAttributes);
    dispatch_async(engineQueue, ^{
        pthread_setname_np("sims2-engine");
        (void)pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
        NSLog(@"[perf] engine thread started at USER_INTERACTIVE QoS");
        NSError *runtimeError = nil;
        NSURL *runtimeURL = [S2RuntimeAssets installAndVerify:&runtimeError];
        if (!runtimeURL) {
            dispatch_async(dispatch_get_main_queue(), ^{
                [self.importSpinner stopAnimating];
                self.engineRunning = NO;
                self.panelView.hidden = NO;
                self.importButton.enabled = YES;
                self.launchButton.enabled = (self.gameRootURL != nil);
                self.statusLabel.text = @"Port resources could not be installed.";
                [self showMessage:@"Runtime resources unavailable"
                    message:runtimeError.localizedDescription ?: @"The APK runtime resources are missing or invalid."];
            });
            return;
        }

        /* Match the Android launcher's one-time texture-card conversion.
           ETC2 is native on the A14 GPU and avoids repeated DXT -> RGBA8 CPU decode. */
        dispatch_sync(dispatch_get_main_queue(), ^{
            self.statusLabel.text = @"Preparing compressed textures (first launch only)…";
        });
        typedef struct {
            int state;
            int64_t done, total, bytes_done, bytes_total, levels;
        } s2r_ios_texture_progress;
        extern void s2r_ios_texture_cache_progress(s2r_ios_texture_progress *out);
        extern int s2r_ios_prepare_texture_cache(const char *game_dir, int threads);

        /* The upstream converter exposes the same package/byte/level progress
           that Android's launcher polls. Keep the UIKit status label live
           while the one-time cache is prepared on this background queue. */
        dispatch_source_t textureProgressTimer = dispatch_source_create(
            DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_global_queue(QOS_CLASS_UTILITY, 0));
        if (textureProgressTimer) {
            dispatch_source_set_timer(textureProgressTimer, DISPATCH_TIME_NOW,
                NSEC_PER_SEC / 2, NSEC_PER_SEC / 10);
            dispatch_source_set_event_handler(textureProgressTimer, ^{
                s2r_ios_texture_progress progress = {0};
                s2r_ios_texture_cache_progress(&progress);
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (!self.engineRunning || self.panelView.hidden) return;
                    if (progress.bytes_total > 0) {
                        double fraction = (double)progress.bytes_done / (double)progress.bytes_total;
                        if (fraction < 0.0) fraction = 0.0;
                        if (fraction > 1.0) fraction = 1.0;
                        int percent = (int)(fraction * 100.0);
                        self.statusLabel.text = [NSString stringWithFormat:
                            @"Preparing textures · %d%% · %lld mip levels",
                            percent, (long long)progress.levels];
                    } else {
                        self.statusLabel.text = @"Checking existing compressed texture cache…";
                    }
                });
            });
            dispatch_resume(textureProgressTimer);
        }
        NSLog(@"[texcache] launcher prepare begin game=%@", game);
        int textureCacheResult = s2r_ios_prepare_texture_cache(game.UTF8String, 2);
        NSString *textureCacheResultText = [NSString stringWithFormat:@"%d", textureCacheResult];
        setenv("S2_TEXCACHE_PREPARE_RESULT", textureCacheResultText.UTF8String, 1);
        setenv("S2_TEXCACHE_GAME_DIR", game.UTF8String ?: "unknown", 1);
        NSLog(@"[texcache] launcher prepare result=%d game=%@", textureCacheResult, game);
        if (textureProgressTimer) dispatch_source_cancel(textureProgressTimer);
        if (textureCacheResult < 0) {
            NSLog(@"[Sims2] texture cache unavailable; renderer will use its RGBA8 fallback");
        }

        dispatch_sync(dispatch_get_main_queue(), ^{
            [self.importSpinner stopAnimating];
            self.panelView.hidden = YES;
            self.touchOverlay.hidden = NO;
            self.diagnosticsButton.hidden = NO;
            self.rendererHasPresented = NO;
            [self.diagnosticsButton setTitle:@"LOG · WAITING" forState:UIControlStateNormal];
            [self.metalView becomeFirstResponder];
        });
        NSString *images = runtimeURL.path;
        extern int void_game_main(const char *game, const char *data, const char *images, int selftest);
        NSError *backupError = nil;
        NSURL *dataRoot = [base URLByAppendingPathComponent:@"Data" isDirectory:YES];
        if (![S2NeighborhoodBackup prepareSessionAtDataRoot:dataRoot error:&backupError]) {
            dispatch_async(dispatch_get_main_queue(), ^{
                self.engineRunning = NO;
                self.panelView.hidden = NO;
                self.touchOverlay.hidden = YES;
                self.importButton.enabled = YES;
                self.launchButton.enabled = NO;
                self.statusLabel.text = @"Save protection could not be initialized.";
                [self showMessage:@"Cannot safely start the game"
                    message:backupError.localizedDescription ?: @"The neighborhood session marker could not be written."];
            });
            return;
        }
        dispatch_sync(dispatch_get_main_queue(), ^{ [self.gamepadController start]; });
        int result = void_game_main(game.UTF8String, data.UTF8String, images.UTF8String, 0);
#ifndef S2_IOS_LAUNCHER_ONLY
        void_files_flush_for_pause();
        void_registry_flush();
        int neighborhoodClean = void_neighborhood_background();
        NSLog(@"[lifecycle] game exit flush complete; neighborhood clean=%d", neighborhoodClean);
#endif
        [S2NeighborhoodBackup finishSessionAtDataRoot:dataRoot exitCode:result];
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
    [self.gamepadController stop];
    self.engineRunning = NO;
    [self.touchOverlay cancelActiveTouches];
    self.touchOverlay.hidden = YES;
    self.panelView.hidden = NO;
    self.importButton.enabled = YES;
    /* The host process state is not reinitializable in-process after ExitProcess. */
    self.launchButton.enabled = NO;
    self.statusLabel.text = [NSString stringWithFormat:
        @"Game engine returned (%d). Relaunch the app to start again.", code];

    /* Surface the native host log on-device; the app container is not Files-shared. */
    NSURL *dataRoot = [S2ApplicationSupportDirectory() URLByAppendingPathComponent:@"Data" isDirectory:YES];
    NSURL *logURL = [dataRoot URLByAppendingPathComponent:@"sims2.log"];
    NSString *logText = [NSString stringWithContentsOfURL:logURL encoding:NSUTF8StringEncoding error:nil];
    if (logText.length) {
        NSString *tail = logText.length > 7000
            ? [logText substringFromIndex:logText.length - 7000]
            : logText;
        [self showMessage:@"Game engine startup diagnostics"
            message:[NSString stringWithFormat:@"Engine return code: %d\\n\\n%@", code, tail]];
    } else if (code == 65) {
        [self showMessage:@"Game engine startup diagnostics"
            message:@"Engine returned 65 while reserving the guest virtual-memory window, but sims2.log is empty or unavailable. The next diagnostic build will report the VM error directly."];
    }
}

- (void)showRendererDiagnostics
{
#if defined(S2_ENGINE_LINKED)
    /* The full-engine target links core.c; launcher-only audits do not. */
    extern void void_log_flush(void);
    void_log_flush();
#endif

    NSURL *dataRoot = [S2ApplicationSupportDirectory() URLByAppendingPathComponent:@"Data" isDirectory:YES];
    NSURL *logURL = [dataRoot URLByAppendingPathComponent:@"sims2.log"];
    NSError *readError = nil;
    NSString *logText = [NSString stringWithContentsOfURL:logURL
        encoding:NSUTF8StringEncoding error:&readError];
    if (!logText) logText = @"";
    NSString *tail = logText.length > 6500
        ? [logText substringFromIndex:logText.length - 6500]
        : logText;
    NSString *frameState = self.rendererHasPresented
        ? @"A Vulkan frame has been presented."
        : @"No confirmed Vulkan present has been reported yet.";
    NSString *message = [NSString stringWithFormat:@"%@\nLog size: %lu characters\n\n%@",
        frameState, (unsigned long)logText.length,
        logText.length ? tail : (readError.localizedDescription ?: @"sims2.log is not available yet.")];

    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"Renderer diagnostics"
        message:message preferredStyle:UIAlertControllerStyleAlert];
    if (logText.length) {
        [alert addAction:[UIAlertAction actionWithTitle:@"Copy full log" style:UIAlertActionStyleDefault
            handler:^(__unused UIAlertAction *action) {
                UIPasteboard.generalPasteboard.string = logText;
                [self.diagnosticsButton setTitle:@"LOG · COPIED" forState:UIControlStateNormal];
            }]];
    }
    [alert addAction:[UIAlertAction actionWithTitle:@"Close" style:UIAlertActionStyleCancel handler:nil]];
    [self presentViewController:alert animated:YES completion:nil];
}

- (void)rendererPresented
{
    self.rendererHasPresented = YES;
    self.statusLabel.text = @"The Vulkan renderer presented its first frame.";
    [self.diagnosticsButton setTitle:@"LOG · PRESENT OK" forState:UIControlStateNormal];
}

- (void)rendererFailed:(NSNotification *)notification
{
    [self.gamepadController stop];
    NSString *reason = notification.userInfo[@"reason"] ?: @"Unknown renderer failure";
    BOOL lost = [notification.userInfo[@"deviceLost"] boolValue];
    [self showMessage:lost ? @"Graphics device lost" : @"Renderer failed to start" message:reason];
    self.engineRunning = NO;
    [self.touchOverlay cancelActiveTouches];
    self.touchOverlay.hidden = YES;
    self.panelView.hidden = NO;
    self.importButton.enabled = YES;
    self.launchButton.enabled = NO;
    self.diagnosticsButton.hidden = NO;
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
