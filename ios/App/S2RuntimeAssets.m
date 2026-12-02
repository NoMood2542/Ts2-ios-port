#import "S2RuntimeAssets.h"
#import "S2ZipImporter.h"
#import <CommonCrypto/CommonDigest.h>

static NSError *S2RuntimeError(NSInteger code, NSString *message)
{
    return [NSError errorWithDomain:@"S2RuntimeAssets" code:code
        userInfo:@{ NSLocalizedDescriptionKey: message ?: @"Runtime resource error" }];
}

static NSString *S2RuntimeSHA256(NSURL *url, NSError **error)
{
    NSInputStream *stream = [NSInputStream inputStreamWithURL:url];
    [stream open];
    if (stream.streamStatus == NSStreamStatusError) {
        if (error) *error = stream.streamError ?: S2RuntimeError(1, @"Could not read runtime.zip.");
        [stream close];
        return nil;
    }

    CC_SHA256_CTX context;
    CC_SHA256_Init(&context);
    uint8_t buffer[64 * 1024];
    for (;;) {
        NSInteger count = [stream read:buffer maxLength:sizeof(buffer)];
        if (count < 0) {
            if (error) *error = stream.streamError ?: S2RuntimeError(2, @"Could not hash runtime.zip.");
            [stream close];
            return nil;
        }
        if (count == 0) break;
        CC_SHA256_Update(&context, buffer, (CC_LONG)count);
    }
    [stream close];

    uint8_t digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(digest, &context);
    NSMutableString *hex = [NSMutableString stringWithCapacity:CC_SHA256_DIGEST_LENGTH * 2];
    for (NSUInteger i = 0; i < CC_SHA256_DIGEST_LENGTH; ++i)
        [hex appendFormat:@"%02x", digest[i]];
    return hex;
}

static BOOL S2RuntimePathExists(NSURL *root, NSString *relative, BOOL directory)
{
    NSURL *url = root;
    NSArray<NSString *> *parts = [relative componentsSeparatedByString:@"/"];
    for (NSUInteger i = 0; i < parts.count; ++i) {
        BOOL finalDirectory = directory && (i + 1 == parts.count);
        url = [url URLByAppendingPathComponent:parts[i] isDirectory:finalDirectory];
    }
    BOOL isDirectory = NO;
    if (![[NSFileManager defaultManager] fileExistsAtPath:url.path isDirectory:&isDirectory]) return NO;
    return directory ? isDirectory : !isDirectory;
}

static BOOL S2RuntimeIsValid(NSURL *root)
{
    /* The APK's shader cache is optional; the renderer translates uncached
       shaders at runtime. The pinned Legacy PE images and overlay are required. */
    return S2RuntimePathExists(root, @"overlay", YES)
        && S2RuntimePathExists(root, @"overlay/EP9/TSBin/Sims2EP9.exe", NO)
        && S2RuntimePathExists(root, @"overlay/EP9/TSBin/ijl15.dll", NO);
}

static BOOL S2RuntimeRemove(NSURL *url, NSError **error)
{
    NSFileManager *fm = NSFileManager.defaultManager;
    if (![fm fileExistsAtPath:url.path]) return YES;
    return [fm removeItemAtURL:url error:error];
}

@implementation S2RuntimeAssets

+ (NSURL *)installAndVerify:(NSError **)error
{
    NSBundle *bundle = NSBundle.mainBundle;
    NSURL *archiveURL = [bundle URLForResource:@"runtime" withExtension:@"zip"];
    NSURL *versionURL = [bundle URLForResource:@"runtime" withExtension:@"version"];
    if (!archiveURL || !versionURL) {
        if (error) *error = S2RuntimeError(3,
            @"This game build is missing its pinned runtime.zip and runtime.version resources.");
        return nil;
    }

    NSError *readError = nil;
    NSString *expected = [NSString stringWithContentsOfURL:versionURL
        encoding:NSASCIIStringEncoding error:&readError];
    expected = [expected stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    NSCharacterSet *invalidHex = [[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdef"] invertedSet];
    if (expected.length != 64 || [expected rangeOfCharacterFromSet:invalidHex].location != NSNotFound) {
        if (error) *error = readError ?: S2RuntimeError(4, @"runtime.version is not a 64-character SHA-256 digest.");
        return nil;
    }

    NSFileManager *fm = NSFileManager.defaultManager;
    NSURL *applicationSupport = [fm URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask].firstObject;
    NSURL *support = [applicationSupport URLByAppendingPathComponent:@"TheSims2" isDirectory:YES];
    if (!applicationSupport || ![fm createDirectoryAtURL:support withIntermediateDirectories:YES attributes:nil error:error])
        return nil;

    NSURL *target = [support URLByAppendingPathComponent:@"Runtime" isDirectory:YES];
    NSURL *ready = [target URLByAppendingPathComponent:@".ready"];
    NSString *installedVersion = [NSString stringWithContentsOfURL:ready
        encoding:NSASCIIStringEncoding error:nil];
    /* Avoid hashing the bundled archive on every launch. The version marker
       and required installed files are enough once the immutable bundle was
       verified during its first installation. */
    if ([installedVersion isEqualToString:expected] && S2RuntimeIsValid(target))
        return target;

    NSString *actual = S2RuntimeSHA256(archiveURL, error);
    if (!actual) return nil;
    if (![actual isEqualToString:expected]) {
        if (error) *error = S2RuntimeError(5, @"The bundled runtime.zip does not match runtime.version.");
        return nil;
    }

    NSURL *staging = [support URLByAppendingPathComponent:@"Runtime.importing" isDirectory:YES];
    NSURL *backup = [support URLByAppendingPathComponent:@"Runtime.previous" isDirectory:YES];
    if (!S2RuntimeRemove(staging, error) || !S2RuntimeRemove(backup, error)) return nil;

    NSError *extractError = nil;
    if (![S2ZipImporter extractArchiveAtURL:archiveURL toURL:staging error:&extractError]) {
        S2RuntimeRemove(staging, nil);
        if (error) *error = extractError ?: S2RuntimeError(6, @"Could not extract the pinned runtime resources.");
        return nil;
    }

    /* The Legacy APK's runtime archive contains only the overlay and shader roots. */
    NSArray<NSURL *> *roots = [fm contentsOfDirectoryAtURL:staging
        includingPropertiesForKeys:nil options:0 error:&extractError];
    NSSet<NSString *> *allowed = [NSSet setWithArray:@[@"overlay", @"shaders"]];
    for (NSURL *entry in roots) {
        if (![allowed containsObject:entry.lastPathComponent]) {
            S2RuntimeRemove(staging, nil);
            if (error) *error = S2RuntimeError(7, @"runtime.zip contains an unexpected top-level resource.");
            return nil;
        }
    }
    if (!S2RuntimeIsValid(staging)) {
        S2RuntimeRemove(staging, nil);
        if (error) *error = extractError ?: S2RuntimeError(8,
            @"runtime.zip is missing the Legacy executable, JPEG library or resource directories.");
        return nil;
    }

    NSURL *stagingReady = [staging URLByAppendingPathComponent:@".ready"];
    if (![expected writeToURL:stagingReady atomically:YES encoding:NSASCIIStringEncoding error:error]) {
        S2RuntimeRemove(staging, nil);
        return nil;
    }

    BOOL hadTarget = [fm fileExistsAtPath:target.path];
    if (hadTarget && ![fm moveItemAtURL:target toURL:backup error:error]) {
        S2RuntimeRemove(staging, nil);
        return nil;
    }
    if (![fm moveItemAtURL:staging toURL:target error:error]) {
        if (hadTarget) [fm moveItemAtURL:backup toURL:target error:nil];
        S2RuntimeRemove(staging, nil);
        return nil;
    }
    S2RuntimeRemove(backup, nil);
    return target;
}

@end
