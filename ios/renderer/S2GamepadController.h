#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

/* Native GameController adapter matching the Android GamepadLayer mapping. */
@interface S2GamepadController : NSObject
- (instancetype)initWithOverlay:(UIView *)overlay;
- (void)start;
- (void)stop;
@end

NS_ASSUME_NONNULL_END
