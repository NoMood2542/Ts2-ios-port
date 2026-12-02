#import <Foundation/Foundation.h>

@interface S2ZipImporter : NSObject
+ (BOOL)extractArchiveAtURL:(NSURL *)sourceURL
                      toURL:(NSURL *)destinationURL
                      error:(NSError * _Nullable * _Nullable)error;
@end
