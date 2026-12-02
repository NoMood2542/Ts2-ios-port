#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN
@interface S2NeighborhoodBackup : NSObject
+ (BOOL)prepareSessionAtDataRoot:(NSURL *)dataRoot error:(NSError **)error;
+ (void)finishSessionAtDataRoot:(NSURL *)dataRoot exitCode:(int)exitCode;
@end
NS_ASSUME_NONNULL_END
