#import <Foundation/Foundation.h>

@interface S2ZipImporter : NSObject
+ (NSNumber * _Nullable)expandedSizeOfArchiveAtURL:(NSURL *)sourceURL
                                              error:(NSError * _Nullable * _Nullable)error;
+ (BOOL)extractArchiveAtURL:(NSURL *)sourceURL
                      toURL:(NSURL *)destinationURL
                      error:(NSError * _Nullable * _Nullable)error;
@end
