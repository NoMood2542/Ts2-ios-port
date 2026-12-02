#import <UIKit/UIKit.h>
#import "S2NativeTouchBridge.h"

NS_ASSUME_NONNULL_BEGIN
typedef void (^S2WorldTargetSelection)(S2ITouchWorldTarget target);
@interface S2WorldTargetMenu : UIView
@property(nonatomic,copy,nullable) dispatch_block_t cancelled;
- (instancetype)initWithFrame:(CGRect)frame
                      targets:(const S2ITouchWorldTarget *)targets
                        count:(NSUInteger)count
                     gameSize:(uint64_t)gameSize
                    selection:(S2WorldTargetSelection)selection;
@end
NS_ASSUME_NONNULL_END
