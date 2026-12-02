#import <Foundation/Foundation.h>

@interface S2RuntimeAssets : NSObject
/* Installs the APK-owned overlay and shader resources into Application Support. */
+ (NSURL * _Nullable)installAndVerify:(NSError * _Nullable * _Nullable)error;
@end
