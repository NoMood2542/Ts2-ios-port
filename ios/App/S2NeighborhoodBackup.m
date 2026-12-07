#import "S2NeighborhoodBackup.h"
#import <Foundation/Foundation.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>

static NSString * const S2NBErrorDomain = @"S2NeighborhoodBackup";

static NSError *S2NBError(NSInteger code, NSString *message)
{
    return [NSError errorWithDomain:S2NBErrorDomain code:code
        userInfo:@{NSLocalizedDescriptionKey: message ?: @"Neighborhood backup failed."}];
}

static BOOL S2NBExists(NSURL *url)
{
    return [[NSFileManager defaultManager] fileExistsAtPath:url.path];
}

static BOOL S2NBWriteMarker(NSURL *backups, NSString *state, NSError **error)
{
    NSFileManager *fm = NSFileManager.defaultManager;
    if (![fm createDirectoryAtURL:backups withIntermediateDirectories:YES attributes:nil error:error]) return NO;
    NSURL *temporary = [backups URLByAppendingPathComponent:@"Neighborhoods.session.properties.tmp"];
    NSURL *marker = [backups URLByAppendingPathComponent:@"Neighborhoods.session.properties"];
    NSString *contents = [NSString stringWithFormat:@"state=%@\n", state];
    NSData *data = [contents dataUsingEncoding:NSUTF8StringEncoding];
    int fd = open(temporary.fileSystemRepresentation, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) {
        if (error) *error = S2NBError(errno, [NSString stringWithFormat:@"Cannot create session marker: %s", strerror(errno)]);
        return NO;
    }
    const uint8_t *bytes = data.bytes;
    size_t remaining = data.length;
    BOOL ok = YES;
    while (remaining) {
        ssize_t written = write(fd, bytes, remaining);
        if (written < 0 && errno == EINTR) continue;
        if (written <= 0) { ok = NO; break; }
        bytes += written;
        remaining -= (size_t)written;
    }
    if (ok && fsync(fd) != 0) ok = NO;
    int savedErrno = errno;
    if (close(fd) != 0 && ok) { ok = NO; savedErrno = errno; }
    if (ok && rename(temporary.fileSystemRepresentation, marker.fileSystemRepresentation) != 0) {
        ok = NO; savedErrno = errno;
    }
    if (!ok) {
        unlink(temporary.fileSystemRepresentation);
        if (error) *error = S2NBError(savedErrno, [NSString stringWithFormat:@"Cannot publish session marker: %s", strerror(savedErrno)]);
    }
    return ok;
}

static NSString *S2NBSessionState(NSURL *backups)
{
    NSURL *marker = [backups URLByAppendingPathComponent:@"Neighborhoods.session.properties"];
    if (!S2NBExists(marker)) return nil;
    NSString *text = [NSString stringWithContentsOfURL:marker encoding:NSUTF8StringEncoding error:nil];
    if (!text || text.length > 1024) return @"invalid";
    for (NSString *line in [text componentsSeparatedByCharactersInSet:NSCharacterSet.newlineCharacterSet]) {
        if ([line hasPrefix:@"state="]) return [line substringFromIndex:6];
    }
    return @"invalid";
}

/* A deterministic inventory prevents promoting a partial copy. Symlinks and special files
   are rejected rather than followed outside the app's save directory. */
static NSArray<NSString *> *S2NBInventory(NSURL *root, NSError **error)
{
    NSFileManager *fm = NSFileManager.defaultManager;
    NSNumber *isDirectory = nil, *rootSymlink = nil;
    if (![root getResourceValue:&isDirectory forKey:NSURLIsDirectoryKey error:error] ||
        ![root getResourceValue:&rootSymlink forKey:NSURLIsSymbolicLinkKey error:error] ||
        !isDirectory.boolValue || rootSymlink.boolValue) {
        if (error && !*error) *error = S2NBError(2, @"Neighborhood save folder is not a directory.");
        return nil;
    }
    NSMutableArray<NSString *> *items = [NSMutableArray array];
    __block NSError *enumerationError = nil;
    NSDirectoryEnumerator<NSURL *> *enumerator = [fm enumeratorAtURL:root
        includingPropertiesForKeys:@[NSURLIsDirectoryKey, NSURLIsSymbolicLinkKey, NSURLFileSizeKey, NSURLContentModificationDateKey]
        options:0 errorHandler:^BOOL(NSURL *url, NSError *failure) {
            (void)url;
            enumerationError = failure;
            return NO;
        }];
    for (NSURL *url in enumerator) {
        NSNumber *directory = nil, *symlink = nil, *size = nil;
        NSDate *modified = nil;
        if (![url getResourceValue:&directory forKey:NSURLIsDirectoryKey error:error] ||
            ![url getResourceValue:&symlink forKey:NSURLIsSymbolicLinkKey error:error]) return nil;
        if (symlink.boolValue) {
            [enumerator skipDescendants];
            if (error) *error = S2NBError(3, @"Neighborhood save contains a symbolic link; backup was held for safety.");
            return nil;
        }
        NSString *relative = [url.path substringFromIndex:root.path.length];
        while ([relative hasPrefix:@"/"]) relative = [relative substringFromIndex:1];
        if (directory.boolValue) {
            [items addObject:[NSString stringWithFormat:@"D:%@", relative]];
        } else {
            NSDictionary *attributes = [fm attributesOfItemAtPath:url.path error:error];
            if (![url getResourceValue:&size forKey:NSURLFileSizeKey error:error] ||
                ![url getResourceValue:&modified forKey:NSURLContentModificationDateKey error:error] ||
                ![attributes[NSFileType] isEqualToString:NSFileTypeRegular]) {
                if (error && !*error) *error = S2NBError(4, @"Neighborhood save contains a non-regular file or could not be inspected.");
                return nil;
            }
            [items addObject:[NSString stringWithFormat:@"F:%@:%llu:%.0f", relative,
                size.unsignedLongLongValue, modified.timeIntervalSince1970 * 1000.0]];
        }
    }
    if (enumerationError) {
        if (error) *error = enumerationError;
        return nil;
    }
    if (error && *error) return nil;
    [items sortUsingSelector:@selector(compare:)];
    return items;
}

@implementation S2NeighborhoodBackup

+ (BOOL)prepareSessionAtDataRoot:(NSURL *)dataRoot error:(NSError **)error
{
    NSFileManager *fm = NSFileManager.defaultManager;
    NSURL *backups = [dataRoot URLByAppendingPathComponent:@"Backups" isDirectory:YES];
    NSURL *live = [dataRoot URLByAppendingPathComponent:@"Documents/EA Games/The Sims 2 Legacy/Neighborhoods" isDirectory:YES];
    NSURL *current = [backups URLByAppendingPathComponent:@"Neighborhoods" isDirectory:YES];
    NSURL *previous = [backups URLByAppendingPathComponent:@"Neighborhoods.previous" isDirectory:YES];
    NSURL *staging = [backups URLByAppendingPathComponent:@"Neighborhoods.staging" isDirectory:YES];

    if (![fm createDirectoryAtURL:backups withIntermediateDirectories:YES attributes:nil error:error]) return NO;

    /* Recover the last committed generation if a previous rotation was interrupted. */
    NSURL *rotatingRecovery = [backups URLByAppendingPathComponent:@"Neighborhoods.rotating" isDirectory:YES];
    if (!S2NBExists(current) && S2NBExists(rotatingRecovery)) {
        if (![fm moveItemAtURL:rotatingRecovery toURL:current error:error]) return NO;
    }
    if (!S2NBExists(current) && S2NBExists(previous)) {
        if (![fm moveItemAtURL:previous toURL:current error:error]) return NO;
    }
    [fm removeItemAtURL:staging error:nil];

    NSString *priorState = S2NBSessionState(backups);
    BOOL mayRefresh = !priorState || [priorState isEqualToString:@"clean"];
    if (mayRefresh && S2NBExists(live)) {
        NSError *inventoryError = nil;
        NSArray<NSString *> *before = S2NBInventory(live, &inventoryError);
        if (before) {
            NSError *copyError = nil;
            if ([fm copyItemAtURL:live toURL:staging error:&copyError]) {
                NSError *verifyError = nil;
                NSArray<NSString *> *after = S2NBInventory(staging, &verifyError);
                if (after && [before isEqualToArray:after]) {
                    NSURL *rotating = [backups URLByAppendingPathComponent:@"Neighborhoods.rotating" isDirectory:YES];
                    [fm removeItemAtURL:rotating error:nil];
                    if (S2NBExists(current) && ![fm moveItemAtURL:current toURL:rotating error:error]) {
                        [fm removeItemAtURL:staging error:nil];
                        return NO;
                    }
                    if (![fm moveItemAtURL:staging toURL:current error:error]) {
                        if (S2NBExists(rotating)) [fm moveItemAtURL:rotating toURL:current error:nil];
                        [fm removeItemAtURL:staging error:nil];
                        return NO;
                    }
                    [fm removeItemAtURL:previous error:nil];
                    if (S2NBExists(rotating)) [fm moveItemAtURL:rotating toURL:previous error:nil];
                } else {
                    NSLog(@"[Sims2iOS] Neighborhood backup verification failed; keeping previous generation: %@",
                        verifyError.localizedDescription ?: @"inventory mismatch");
                    [fm removeItemAtURL:staging error:nil];
                }
            } else {
                NSLog(@"[Sims2iOS] Neighborhood backup copy skipped: %@", copyError.localizedDescription);
                [fm removeItemAtURL:staging error:nil];
            }
        } else {
            NSLog(@"[Sims2iOS] Neighborhood backup held: %@", inventoryError.localizedDescription);
        }
    } else if ([priorState isEqualToString:@"running"]) {
        NSLog(@"[Sims2iOS] Previous session was not clean; preserving existing backup generation.");
    } else if (priorState && ![priorState isEqualToString:@"clean"]) {
        NSLog(@"[Sims2iOS] Session marker is invalid; preserving existing backup generation.");
    }

    /* This marker is the safety boundary: if it cannot be made durable, do not launch. */
    return S2NBWriteMarker(backups, @"running", error);
}

+ (void)finishSessionAtDataRoot:(NSURL *)dataRoot exitCode:(int)exitCode
{
    NSURL *backups = [dataRoot URLByAppendingPathComponent:@"Backups" isDirectory:YES];
    NSString *state = S2NBSessionState(backups);
    /* The native files.c save tracker owns the clean transition. A normal process
       return is not proof that the game's whole-save transaction committed. */
    if ([state isEqualToString:@"clean"]) {
        NSLog(@"[Sims2iOS] Native save tracker confirmed a clean neighborhood state at exit.");
    } else {
        NSLog(@"[Sims2iOS] Leaving neighborhood session unclean at exit (code=%d, marker=%@).",
            exitCode, state ?: @"missing");
    }
}

@end
