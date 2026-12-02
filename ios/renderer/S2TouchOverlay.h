#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

/* Transparent gameplay input surface above S2MetalView while the engine runs. */
@interface S2TouchOverlay : UIView
- (void)cancelActiveTouches;
@end

NS_ASSUME_NONNULL_END
