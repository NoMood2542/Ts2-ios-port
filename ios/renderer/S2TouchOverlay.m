#import "S2TouchOverlay.h"
#import <math.h>
#import <stdlib.h>
#import "S2NativeTouchBridge.h"
#import "S2WorldTargetMenu.h"

static const unsigned S2TouchOptions=2u, S2TouchCAS=4u, S2TouchChooser=8u, S2TouchLoading=16u,
 S2TouchLotInfo=32u, S2TouchTown=64u, S2TouchLive=128u, S2TouchBuy=256u, S2TouchBuild=512u, S2TouchTextFocus=1024u;
static const unsigned S2TouchSwipeHorizontal=256u, S2TouchSwipeVertical=512u;
static const unsigned S2TouchBlockers=1u|S2TouchOptions|8u|S2TouchLoading|S2TouchLotInfo;
static const unsigned S2TouchMoreButton=128u, S2TouchPieDismiss=16384u, S2TouchPieItem=32768u, S2TouchHoldButton=65536u;
static const unsigned S2TouchPanBackground=8192u;
static const unsigned S2TouchSwipeTimeState=1024u;

@interface S2TimeSwipeIndicator : UIView
@property (nonatomic,assign) NSInteger speed;
@property (nonatomic,assign) CGFloat progress;
@end
@implementation S2TimeSwipeIndicator
- (void)drawRect:(CGRect)rect {
    (void)rect;
    CGFloat width=MIN(280.0,MAX(200.0,self.bounds.size.width-32.0));
    CGFloat height=82.0,cx=CGRectGetMidX(self.bounds),cy=CGRectGetMidY(self.bounds);
    CGRect panel=CGRectMake(cx-width*.5,cy-height*.5,width,height);
    UIBezierPath *background=[UIBezierPath bezierPathWithRoundedRect:panel cornerRadius:11.0];
    [[UIColor colorWithWhite:0.06 alpha:.94] setFill];[background fill];
    CGFloat left=panel.origin.x+38.0,right=panel.origin.x+width-38.0,y=panel.origin.y+34.0;
    CGFloat step=(right-left)/3.0;CGContextRef context=UIGraphicsGetCurrentContext();
    CGContextSetLineCap(context,kCGLineCapRound);CGContextSetLineWidth(context,2.0);
    [[UIColor colorWithWhite:.46 alpha:1] setStroke];CGContextMoveToPoint(context,left,y);CGContextAddLineToPoint(context,right,y);CGContextStrokePath(context);
    CGFloat progress=MAX(0.0,MIN(3.0,self.progress));
    [[UIColor colorWithRed:.25 green:.78 blue:1 alpha:1] setStroke];CGContextSetLineWidth(context,3.0);
    CGContextMoveToPoint(context,left,y);CGContextAddLineToPoint(context,left+step*progress,y);CGContextStrokePath(context);
    NSArray<NSString *> *names=@[@"Ⅱ",@"1×",@"2×",@"3×"];
    UIFont *font=[UIFont systemFontOfSize:15.0 weight:UIFontWeightSemibold];
    for(NSInteger i=0;i<4;i++){
        CGFloat x=left+step*i;BOOL selected=i==self.speed;
        [[UIColor colorWithRed:(selected?.99:.82) green:(selected?.81:.90) blue:(selected?.42:.96) alpha:1] setFill];
        UIBezierPath *dot=[UIBezierPath bezierPathWithOvalInRect:CGRectMake(x-(selected?6.0:4.0),y-(selected?6.0:4.0),selected?12.0:8.0,selected?12.0:8.0)];[dot fill];
        NSDictionary *attrs=@{NSFontAttributeName:font,NSForegroundColorAttributeName:selected?[UIColor colorWithRed:1 green:.82 blue:.42 alpha:1]:UIColor.whiteColor};
        CGSize size=[names[i] sizeWithAttributes:attrs];[names[i] drawAtPoint:CGPointMake(x-size.width*.5,panel.origin.y+49.0) withAttributes:attrs];
    }
}
@end

@interface S2TouchOverlay () <UITextFieldDelegate>
@property (nonatomic,strong) UITouch *primary;
@property (nonatomic,strong) UITouch *secondary;
@property (nonatomic,strong) UITouch *tertiary;
@property (nonatomic,assign) CGPoint secondaryChordStart,tertiaryChordStart;
@property (nonatomic,assign) CFTimeInterval chordStartTimestamp;
@property (nonatomic,assign) BOOL chordPossible,floorSwipeActive,floorSwipeDone;
@property (nonatomic,assign) CGPoint downPoint,lastPoint,pickedPoint,pairCenter;
@property (nonatomic,assign) CGFloat pairDistance,pairAngle,accumulatedScroll;
@property (nonatomic,assign) uint64_t scrollOwner;
@property (nonatomic,assign) CGPoint velocityOrigin,touchVelocity,flingVelocity;
@property (nonatomic,assign) CFTimeInterval velocityOriginTime,flingLastTimestamp;
@property (nonatomic,assign) CGFloat flingRemainder,swipeRemainder;
@property (nonatomic,assign) BOOL flingHorizontal,flingActive,widgetSwipe,swipeHorizontal,chooserPaged,timeSpeedVisible;
@property (nonatomic,assign) NSInteger timeSpeed;
@property (nonatomic,strong) CADisplayLink *flingLink,*swipeFeedbackLink;
@property (nonatomic,assign) uint64_t seenSwipeFeedback;
@property (nonatomic,assign) unsigned swipeFeedbackGeneration;
@property (nonatomic,assign) CFTimeInterval swipeFeedbackStarted;
@property (nonatomic,strong) S2TimeSwipeIndicator *timeSwipeIndicator;
@property (nonatomic,strong) UILabel *swipeFeedbackLabel;
@property (nonatomic,assign) NSInteger hitKind;
@property (nonatomic,assign) unsigned originContext;
@property (nonatomic,assign) uint64_t originTool,originSize,originEpoch;
@property (nonatomic,assign) CGSize originViewSize;
@property (nonatomic,assign) BOOL moved,multi,cameraActive,validOrigin,pairGestureActive,singleCameraContinuation,heldButton;
@property (nonatomic,assign) BOOL uiPanActive,objectTwistActive,sliderCapture,heldWorldCapture;
@property (nonatomic,assign) CGFloat pairScrollRemainder,objectTurnRemainder;
@property (nonatomic,strong) S2WorldTargetMenu *targetMenu;
@property (nonatomic,strong) dispatch_block_t longPressTask;
@property (nonatomic,assign) BOOL longPressed,heldPress;
@property (nonatomic,assign) BOOL previewActive,catalogDrag,catalogPressStarted,fillArmed;
@property (nonatomic,assign) CGPoint previewPoint;
@property (nonatomic,assign) unsigned previewContext;
@property (nonatomic,assign) uint64_t previewTool,previewSize,previewEpoch;
@property (nonatomic,assign) unsigned pendingCommandSerial;
@property (nonatomic,assign) unsigned pendingControllerKeys;
@property (nonatomic,assign) BOOL townLotPlacePending,pickupAnchorValid;
@property (nonatomic,assign) CGPoint pickupAnchorPoint;
@property (nonatomic,assign) uint32_t pendingPickSerial;
@property (nonatomic,assign) CFTimeInterval pendingPickDeadline;
@property (nonatomic,assign) BOOL pendingPrimaryEnded;
@property (nonatomic,strong) UITouch *pendingSecondaryTouch;
@property (nonatomic,assign) uint32_t pendingSecondaryPickSerial;
@property (nonatomic,assign) CFTimeInterval pendingSecondaryPickDeadline;
@property (nonatomic,assign) CGPoint deferredSecondaryStart,deferredPrimaryStart;
@property (nonatomic,assign) BOOL deferredSecondaryBaseline;
@property (nonatomic,strong) UIButton *rotateButton,*placeButton,*cancelButton,*raiseButton,*lowerButton;
@property (nonatomic,strong) UILabel *objectCostLabel;
@property (nonatomic,strong) dispatch_block_t heightRepeatTask;
@property (nonatomic,assign) int heightRepeatDirection;
@property (nonatomic,assign) unsigned heightRepeatContext;
@property (nonatomic,assign) uint64_t heightRepeatTool,heightRepeatSize,heightRepeatEpoch;
 @property (nonatomic,strong) UIView *cheatPanel;
@property (nonatomic,strong) UIStackView *cheatStack;
@property (nonatomic,strong) UIScrollView *cheatScroll;
@property (nonatomic,strong) UITextField *cheatEntry;
@property (nonatomic,strong) UILabel *cheatHelp;
@property (nonatomic,strong) NSArray<NSDictionary *> *cheatRows;
@property (nonatomic,assign) unsigned cheatSerial,cheatContext,cheatGroup;
@property (nonatomic,assign) uint64_t cheatSize,cheatEpoch;
@property (nonatomic,assign) BOOL cheatCatalogRequest;
@property (nonatomic,strong) UIButton *settingsButton,*toolsButton,*photoShootButton,*photoCancelButton,*testingCheatsButton;
@property (nonatomic,strong) UISlider *targetRadiusSlider;
@property (nonatomic,strong) UILabel *targetRadiusValueLabel,*targetRadiusTitleLabel,*targetRadiusHintLabel,*apkHintLabel,*uiScaleValueLabel;
@property (nonatomic,strong) UIView *toolMenuPanel,*settingsPanel,*textEditPanel;
@property (nonatomic,strong) UITextField *textEditField;
@property (nonatomic,strong) UILabel *textEditError;
@property (nonatomic,strong) UIButton *textSaveButton;
@property (nonatomic,assign) unsigned toolMenuContext,toolMenuEpoch,textCommandSerial;
@property (nonatomic,assign) uint64_t toolMenuSize;
@property (nonatomic,strong) dispatch_block_t textPollTask,toolMenuPollTask;
@property (nonatomic,assign) BOOL textCommandPending,textHintShown,floorHintShown,timeHintShown,testingCheatsEnabled;
@property (nonatomic,assign) unsigned lastWorldContext;
- (BOOL)finishTap;
- (BOOL)worldTapAllowed;
- (BOOL)stableOriginForPickup;
- (void)syncToolToken:(uint64_t)value;
- (void)toggleTestingCheats;
- (BOOL)townLotControlsVisible;
- (BOOL)townLotReady;
- (BOOL)canPlaceTownLot;
- (BOOL)canCancelTownLot;
- (void)refreshObjectControls;
- (void)refreshAPKControls;
- (void)showAPKHint:(NSString *)message duration:(NSTimeInterval)duration;
- (void)sendCurrentStateKey:(unsigned)key;
- (void)cancelPendingPrimaryPick;
- (void)cancelPendingSecondaryPick;
- (void)scheduleSecondaryPickPoll;
- (void)finishSecondaryPickWithKind:(int)kind picked:(BOOL)picked;
- (void)cancelActiveTouches;
- (void)touchesMoved:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event;
@end

@implementation S2TouchOverlay
- (instancetype)initWithFrame:(CGRect)frame {
    self=[super initWithFrame:frame];
    if(self){
        self.multipleTouchEnabled=YES;self.backgroundColor=UIColor.clearColor;self.opaque=NO;
        self.userInteractionEnabled=YES;self.accessibilityElementsHidden=YES;
        [self buildObjectControls];[self buildTouchIndicators];[self buildAPKControls];
    }
    return self;
}
- (void)sendControllerKey:(unsigned)key {
    if(!key||![self originStillValid])return;
    self.pendingControllerKeys++;
    s2i_touch_key(key,1);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
        s2i_touch_key(key,0);
        if(self.pendingControllerKeys)self.pendingControllerKeys--;
        [self refreshObjectControls];
    });
}
- (void)sendCurrentStateKey:(unsigned)key {
    if(!key||![self townLotControlsVisible])return;
    self.pendingControllerKeys++;
    s2i_touch_key(key,1);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
        s2i_touch_key(key,0);
        if(self.pendingControllerKeys)self.pendingControllerKeys--;
        [self refreshObjectControls];
    });
}
- (BOOL)tryStartFloorSwipeWithTouch:(UITouch *)third {
    if(!third||!self.primary||!self.secondary||!self.chordPossible||self.floorSwipeActive||
       third.timestamp-self.chordStartTimestamp>.25||self.heldPress||self.longPressed||
       self.catalogDrag||self.pendingCommandSerial||![self originStillValid]||
       (self.hitKind&3)!=2||!(self.originContext==S2TouchLive||self.originContext==S2TouchBuy||self.originContext==S2TouchBuild))return NO;
    CGPoint a=[self.primary locationInView:self],b=[self.secondary locationInView:self],c=[third locationInView:self];
    if(hypot(a.x-self.downPoint.x,a.y-self.downPoint.y)>16.0||
       hypot(b.x-self.secondaryChordStart.x,b.y-self.secondaryChordStart.y)>16.0)return NO;
    CGPoint points[]={a,b,c};
    for(unsigned i=0;i<3;i++){
        float x=(float)(points[i].x/self.bounds.size.width),y=(float)(points[i].y/self.bounds.size.height);
        if((s2i_touch_hit_kind(x,y,(float)self.bounds.size.width,(float)self.bounds.size.height)&3)!=2||
           ![self originStillValid])return NO;
    }
    self.tertiary=third;self.tertiaryChordStart=c;
    [self cancelLongPress];[self endCameraContact];self.cameraActive=NO;self.pairGestureActive=NO;
    [self stopHeightRepeat];self.previewActive=NO;self.floorSwipeActive=YES;self.floorSwipeDone=NO;
    self.multi=YES;self.moved=YES;self.widgetSwipe=NO;self.timeSpeedVisible=NO;self.timeSwipeIndicator.hidden=YES;
    return YES;
}
- (void)updateChordEligibility {
    if(!self.chordPossible||!self.primary)return;
    CGPoint a=[self.primary locationInView:self];
    if(!self.secondary){
        if(hypot(a.x-self.downPoint.x,a.y-self.downPoint.y)>8.0)self.chordPossible=NO;
        return;
    }
    CGPoint b=[self.secondary locationInView:self];
    if(hypot(a.x-self.downPoint.x,a.y-self.downPoint.y)>16.0||
       hypot(b.x-self.secondaryChordStart.x,b.y-self.secondaryChordStart.y)>16.0)self.chordPossible=NO;
}
- (void)buildTouchIndicators {
    self.timeSwipeIndicator=[[S2TimeSwipeIndicator alloc]initWithFrame:self.bounds];
    self.timeSwipeIndicator.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    self.timeSwipeIndicator.backgroundColor=UIColor.clearColor;self.timeSwipeIndicator.userInteractionEnabled=NO;
    self.timeSwipeIndicator.hidden=YES;[self addSubview:self.timeSwipeIndicator];
    self.swipeFeedbackLabel=[[UILabel alloc]initWithFrame:CGRectZero];
    self.swipeFeedbackLabel.translatesAutoresizingMaskIntoConstraints=NO;
    self.swipeFeedbackLabel.backgroundColor=[UIColor colorWithWhite:.06 alpha:.94];
    self.swipeFeedbackLabel.textColor=[UIColor colorWithRed:.84 green:.93 blue:.97 alpha:1];
    self.swipeFeedbackLabel.font=[UIFont systemFontOfSize:15 weight:UIFontWeightSemibold];
    self.swipeFeedbackLabel.textAlignment=NSTextAlignmentCenter;self.swipeFeedbackLabel.layer.cornerRadius=10;
    self.swipeFeedbackLabel.layer.masksToBounds=YES;self.swipeFeedbackLabel.hidden=YES;
    self.swipeFeedbackLabel.userInteractionEnabled=NO;[self addSubview:self.swipeFeedbackLabel];
    [NSLayoutConstraint activateConstraints:@[
        [self.swipeFeedbackLabel.centerXAnchor constraintEqualToAnchor:self.centerXAnchor],
        [self.swipeFeedbackLabel.topAnchor constraintEqualToAnchor:self.safeAreaLayoutGuide.topAnchor constant:12],
        [self.swipeFeedbackLabel.widthAnchor constraintLessThanOrEqualToAnchor:self.widthAnchor constant:-32],
        [self.swipeFeedbackLabel.heightAnchor constraintEqualToConstant:40],
        [self.swipeFeedbackLabel.widthAnchor constraintGreaterThanOrEqualToConstant:150]
    ]];
}
- (BOOL)prefBool:(NSString *)key fallback:(BOOL)fallback {
    id value=[NSUserDefaults.standardUserDefaults objectForKey:key];
    return value? [value boolValue]:fallback;
}
- (NSInteger)targetRadiusValue {
    NSInteger value=[NSUserDefaults.standardUserDefaults integerForKey:@"world_target_radius"];
    if(![NSUserDefaults.standardUserDefaults objectForKey:@"world_target_radius"])value=16;
    return MAX(4,MIN(48,value));
}
- (void)buildAPKControls {
    self.settingsButton=[self controlButton:@"⚙" accessibility:@"Interface settings" action:@selector(showTouchSettings)];
    self.testingCheatsButton=[self controlButton:@"☐ testingcheats" accessibility:@"Shift-click testing cheats" action:@selector(toggleTestingCheats)];
    self.toolsButton=[self controlButton:@"…" accessibility:@"Game tools" action:@selector(showToolMenu)];
    UILongPressGestureRecognizer *toolLongPress=[[UILongPressGestureRecognizer alloc]initWithTarget:self action:@selector(toolButtonLongPressed:)];
    toolLongPress.minimumPressDuration=.45;toolLongPress.cancelsTouchesInView=NO;
    [self.toolsButton addGestureRecognizer:toolLongPress];
    self.photoShootButton=[self controlButton:@"PHOTO" accessibility:@"Take photo" action:@selector(takePhoto)];
    self.photoCancelButton=[self controlButton:@"×" accessibility:@"Exit photo mode" action:@selector(exitPhotoMode)];
    self.photoShootButton.titleLabel.font=[UIFont systemFontOfSize:13 weight:UIFontWeightBold];
    self.photoCancelButton.titleLabel.font=[UIFont systemFontOfSize:18 weight:UIFontWeightBold];
    for(UIView *v in @[self.settingsButton,self.testingCheatsButton,self.toolsButton,self.photoShootButton,self.photoCancelButton]){
        v.hidden=YES;[self addSubview:v];
    }
    self.targetRadiusSlider=[[UISlider alloc]initWithFrame:CGRectZero];
    self.targetRadiusSlider.minimumValue=4;self.targetRadiusSlider.maximumValue=48;
    self.targetRadiusSlider.value=(float)[self targetRadiusValue];
    self.targetRadiusSlider.transform=CGAffineTransformMakeRotation(-M_PI_2);
    self.targetRadiusSlider.accessibilityLabel=@"World target area radius";
    [self.targetRadiusSlider addTarget:self action:@selector(targetRadiusChanged:) forControlEvents:UIControlEventValueChanged];
    [self.targetRadiusSlider addTarget:self action:@selector(markNeighborhoodInput:) forControlEvents:UIControlEventTouchDown];
    self.targetRadiusSlider.hidden=YES;[self addSubview:self.targetRadiusSlider];
    self.targetRadiusTitleLabel=[[UILabel alloc]initWithFrame:CGRectZero];
    self.targetRadiusTitleLabel.text=@"Target area";self.targetRadiusTitleLabel.textColor=[UIColor colorWithRed:.14 green:.24 blue:.44 alpha:1];
    self.targetRadiusTitleLabel.backgroundColor=[UIColor colorWithRed:.78 green:.83 blue:.94 alpha:1];
    self.targetRadiusTitleLabel.font=[UIFont systemFontOfSize:14 weight:UIFontWeightSemibold];
    self.targetRadiusTitleLabel.textAlignment=NSTextAlignmentRight;self.targetRadiusTitleLabel.layer.cornerRadius=8;
    self.targetRadiusTitleLabel.clipsToBounds=YES;self.targetRadiusTitleLabel.hidden=YES;[self addSubview:self.targetRadiusTitleLabel];
    self.targetRadiusHintLabel=[[UILabel alloc]initWithFrame:CGRectZero];
    self.targetRadiusHintLabel.text=@"Adjust the selection radius around the screen centre.";
    self.targetRadiusHintLabel.textColor=[UIColor colorWithRed:.14 green:.24 blue:.44 alpha:1];
    self.targetRadiusHintLabel.backgroundColor=[UIColor colorWithRed:.78 green:.83 blue:.94 alpha:1];
    self.targetRadiusHintLabel.font=[UIFont systemFontOfSize:12];self.targetRadiusHintLabel.textAlignment=NSTextAlignmentRight;
    self.targetRadiusHintLabel.numberOfLines=0;self.targetRadiusHintLabel.layer.cornerRadius=8;
    self.targetRadiusHintLabel.clipsToBounds=YES;self.targetRadiusHintLabel.hidden=YES;[self addSubview:self.targetRadiusHintLabel];
    self.targetRadiusValueLabel=[[UILabel alloc]initWithFrame:CGRectZero];
    self.targetRadiusValueLabel.textColor=UIColor.whiteColor;
    self.targetRadiusValueLabel.font=[UIFont systemFontOfSize:12 weight:UIFontWeightSemibold];
    self.targetRadiusValueLabel.textAlignment=NSTextAlignmentRight;
    self.targetRadiusValueLabel.text=[NSString stringWithFormat:@"Target radius %ld",(long)[self targetRadiusValue]];
    self.targetRadiusValueLabel.hidden=YES;[self addSubview:self.targetRadiusValueLabel];
    self.apkHintLabel=[[UILabel alloc]initWithFrame:CGRectZero];
    self.apkHintLabel.textColor=UIColor.whiteColor;self.apkHintLabel.backgroundColor=[UIColor colorWithWhite:0 alpha:.82];
    self.apkHintLabel.font=[UIFont systemFontOfSize:14 weight:UIFontWeightSemibold];
    self.apkHintLabel.textAlignment=NSTextAlignmentCenter;self.apkHintLabel.numberOfLines=0;
    self.apkHintLabel.layer.cornerRadius=9;self.apkHintLabel.clipsToBounds=YES;
    self.apkHintLabel.hidden=YES;[self addSubview:self.apkHintLabel];
    [self refreshAPKControls];
}
- (void)layoutAPKControls {
    CGFloat left=MAX(12.0,self.safeAreaInsets.left+8.0);
    CGFloat right=MAX(12.0,self.safeAreaInsets.right+8.0);
    CGFloat top=MAX(12.0,self.safeAreaInsets.top+8.0);
    CGFloat bottom=MAX(12.0,self.safeAreaInsets.bottom+8.0);
    self.settingsButton.frame=CGRectMake(self.bounds.size.width-right-52,top,52,48);
    self.testingCheatsButton.frame=CGRectMake(self.bounds.size.width-right-194,top,134,44);
    self.toolsButton.frame=CGRectMake(self.bounds.size.width-right-52,self.bounds.size.height-bottom-48,52,48);
    self.photoCancelButton.frame=CGRectMake(self.bounds.size.width-right-48,self.bounds.size.height-bottom-48,44,44);
    self.photoShootButton.frame=CGRectMake(self.bounds.size.width-right-160,self.bounds.size.height-bottom-48,104,44);
    CGFloat radiusCenterX=self.bounds.size.width-right-26.0;
    CGFloat radiusCenterY=top+64.0+72.0;
    self.targetRadiusSlider.bounds=CGRectMake(0,0,144,52);
    self.targetRadiusSlider.center=CGPointMake(radiusCenterX,radiusCenterY);
    self.targetRadiusSlider.transform=CGAffineTransformMakeRotation(-M_PI_2);
    CGFloat labelRight=self.bounds.size.width-right-52.0-8.0;
    self.targetRadiusTitleLabel.frame=CGRectMake(MAX(left,labelRight-248.0),top+64.0,248,28);
    self.targetRadiusHintLabel.frame=CGRectMake(MAX(left,labelRight-248.0),top+96.0,248,60);
    self.targetRadiusValueLabel.frame=CGRectMake(MAX(left,labelRight-248.0),top+160.0,248,22);
    self.apkHintLabel.frame=CGRectMake(MAX(left,16),self.bounds.size.height-bottom-96,
        MAX(180,self.bounds.size.width-left-right-32),58);
    [self layoutObjectControls];
}
- (void)refreshAPKControls {
    unsigned mode=s2i_touch_context();
    unsigned world=mode&(S2TouchTown|S2TouchLive|S2TouchBuy|S2TouchBuild);
    if(world)self.lastWorldContext=world;
    BOOL blocked=self.cheatPanel||self.toolMenuPanel||self.settingsPanel||self.textEditPanel||self.targetMenu;
    BOOL options=(mode&(S2TouchOptions|1u|S2TouchChooser|S2TouchLoading|S2TouchLotInfo|S2TouchTextFocus))==S2TouchOptions;
    BOOL inLot=options&&(((world?world:self.lastWorldContext)&(S2TouchLive|S2TouchBuy|S2TouchBuild))!=0);
    self.settingsButton.hidden=blocked||!options;
    BOOL developerCheats=s2i_touch_testing_cheats()!=0;
    BOOL showTestingCheats=mode==S2TouchLive&&developerCheats;
    if(!developerCheats)self.testingCheatsEnabled=NO;
    self.testingCheatsButton.hidden=blocked||!showTestingCheats;
    [self.testingCheatsButton setTitle:(self.testingCheatsEnabled?@"☑ testingcheats":@"☐ testingcheats")
                              forState:UIControlStateNormal];
    self.testingCheatsButton.accessibilityValue=self.testingCheatsEnabled?@"On":@"Off";
    self.targetRadiusSlider.hidden=blocked||!inLot;
    self.targetRadiusTitleLabel.hidden=self.targetRadiusSlider.hidden;
    self.targetRadiusHintLabel.hidden=self.targetRadiusSlider.hidden||
        [self prefBool:@"world_target_radius_hint_shown" fallback:NO];
    self.targetRadiusValueLabel.hidden=self.targetRadiusSlider.hidden;
    NSInteger radius=[self targetRadiusValue];
    self.targetRadiusSlider.value=(float)radius;
    self.targetRadiusValueLabel.text=[NSString stringWithFormat:@"World target radius %ld",(long)radius];
    [self setNeedsDisplay];
    BOOL tools=(mode==S2TouchBuy||mode==S2TouchBuild)&&[self prefBool:@"show_game_tools" fallback:NO];
    self.toolsButton.hidden=blocked||!tools;
    BOOL photo=mode==S2TouchLive&&s2i_touch_photo();
    self.photoShootButton.hidden=blocked||!photo;
    self.photoCancelButton.hidden=blocked||!photo;
    if(!blocked && !self.hidden) {
        if(inLot&&![self prefBool:@"world_target_radius_hint_shown" fallback:NO]) {
            self.targetRadiusHintLabel.hidden=NO;
            [NSUserDefaults.standardUserDefaults setBool:YES forKey:@"world_target_radius_hint_shown"];
        }
        if((mode&S2TouchLive)&&[self prefBool:@"ui_swipe_controls" fallback:YES]&&
           ![self prefBool:@"time_swipe_hint_shown" fallback:NO]&&!self.timeHintShown) {
            self.timeHintShown=YES;
            [NSUserDefaults.standardUserDefaults setBool:YES forKey:@"time_swipe_hint_shown"];
            [self showAPKHint:@"Swipe horizontally across the time controls to pause or change speed." duration:4.5];
        }
        if((world&(S2TouchLive|S2TouchBuy|S2TouchBuild))&&s2i_touch_floor_button_used()&&
           ![self prefBool:@"floor_swipe_hint_shown" fallback:NO]&&!self.floorHintShown) {
            self.floorHintShown=YES;
            [NSUserDefaults.standardUserDefaults setBool:YES forKey:@"floor_swipe_hint_shown"];
            [self showAPKHint:@"Swipe up or down with three fingers to change floors." duration:4.5];
        }
    }
}
- (void)toggleTestingCheats {
    if(s2i_touch_context()!=S2TouchLive||!s2i_touch_testing_cheats())return;
    self.testingCheatsEnabled=!self.testingCheatsEnabled;
    [self refreshAPKControls];
    [self showAPKHint:(self.testingCheatsEnabled?@"Shift-click testing cheats enabled.":@"Shift-click testing cheats disabled.")
              duration:2.0];
}
- (void)showAPKHint:(NSString *)message duration:(NSTimeInterval)duration {
    if(!message.length)return;
    self.apkHintLabel.text=message;self.apkHintLabel.hidden=NO;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(duration*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
        if([self.apkHintLabel.text isEqualToString:message])self.apkHintLabel.hidden=YES;
    });
}
- (void)targetRadiusChanged:(UISlider *)sender {
    NSInteger radius=MAX(4,MIN(48,(NSInteger)lroundf(sender.value)));
    [NSUserDefaults.standardUserDefaults setInteger:radius forKey:@"world_target_radius"];
    [NSUserDefaults.standardUserDefaults setBool:YES forKey:@"world_target_radius_hint_shown"];
    self.targetRadiusHintLabel.hidden=YES;
    self.targetRadiusValueLabel.text=[NSString stringWithFormat:@"World target radius %ld",(long)radius];
    [self setNeedsDisplay];
}
- (void)takePhoto {
    if(s2i_touch_context()!=S2TouchLive||!s2i_touch_photo())return;
    s2i_touch_key(0x43u,1);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{s2i_touch_key(0x43u,0);});
}
- (void)exitPhotoMode {
    if(s2i_touch_context()!=S2TouchLive||!s2i_touch_photo())return;
    s2i_touch_key(0x1Bu,1);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{s2i_touch_key(0x1Bu,0);});
}
- (BOOL)toolMenuStillValid {
    return self.toolMenuPanel&&[self prefBool:@"show_game_tools" fallback:NO]&&
        (self.toolMenuContext==S2TouchBuy||self.toolMenuContext==S2TouchBuild)&&
        s2i_touch_context()==self.toolMenuContext&&s2i_touch_game_size()==self.toolMenuSize&&
        s2i_touch_layout_epoch()==self.toolMenuEpoch;
}
- (void)toolButtonLongPressed:(UILongPressGestureRecognizer *)recognizer {
    if(recognizer.state==UIGestureRecognizerStateBegan)[self showToolMenu];
}
- (void)scheduleToolMenuValidation {
    if(!self.toolMenuPanel)return;
    if(self.toolMenuPollTask){dispatch_block_cancel(self.toolMenuPollTask);self.toolMenuPollTask=nil;}
    __weak typeof(self) weakSelf=self;
    self.toolMenuPollTask=dispatch_block_create(0,^{
        __strong typeof(weakSelf) self=weakSelf;
        if(!self||!self.toolMenuPanel)return;
        self.toolMenuPollTask=nil;
        if(![self toolMenuStillValid]){[self closeToolMenu];return;}
        [self scheduleToolMenuValidation];
    });
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.25*NSEC_PER_SEC)),dispatch_get_main_queue(),self.toolMenuPollTask);
}
- (void)showToolMenu {
    unsigned context=s2i_touch_context();uint64_t size=s2i_touch_game_size();unsigned epoch=s2i_touch_layout_epoch();
    if(self.toolMenuPanel||![self prefBool:@"show_game_tools" fallback:NO]||
       (context!=S2TouchBuy&&context!=S2TouchBuild)||!size||self.cheatPanel||self.settingsPanel||self.textEditPanel)return;
    self.toolMenuContext=context;self.toolMenuSize=size;self.toolMenuEpoch=epoch;
    [self cancelGestureState];
    UIView *shade=[[UIView alloc]initWithFrame:self.bounds];shade.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    shade.backgroundColor=[UIColor colorWithRed:7.0/255.0 green:23.0/255.0 blue:46.0/255.0 alpha:.60];shade.accessibilityViewIsModal=YES;
    UIButton *backdrop=[UIButton buttonWithType:UIButtonTypeCustom];
    backdrop.frame=shade.bounds;backdrop.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    [backdrop addTarget:self action:@selector(closeToolMenu) forControlEvents:UIControlEventTouchUpInside];
    [shade addSubview:backdrop];
    self.toolMenuPanel=shade;[self addSubview:shade];
    NSArray<NSString *> *titles=@[@"Hand",@"Eyedropper",@"Design",@"Sledgehammer",@"Day / Night",@"45°",@"Top-down",@"Undo",@"Redo"];
    CGFloat radius=MIN(self.bounds.size.height*.36,180.0),cx=CGRectGetMidX(self.bounds),cy=CGRectGetMidY(self.bounds);
    for(NSUInteger i=0;i<titles.count;i++){
        UIButton *button=[self controlButton:titles[i] accessibility:titles[i] action:@selector(chooseToolMenuAction:)];
        button.tag=(NSInteger)i;button.titleLabel.font=[UIFont systemFontOfSize:13 weight:UIFontWeightSemibold];
        button.frame=CGRectMake(cx-50,cy-36,100,72);
        button.center=CGPointMake(cx+sin((double)i*2.0*M_PI/(double)titles.count)*radius,
                                  cy-cos((double)i*2.0*M_PI/(double)titles.count)*radius);
        [shade addSubview:button];
    }
    UIButton *close=[self controlButton:@"×" accessibility:@"Close game tools" action:@selector(closeToolMenu)];
    close.frame=CGRectMake(cx-28,cy-28,56,56);[shade addSubview:close];
    [self endCameraContact];[self stopFling];[self refreshAPKControls];[self scheduleToolMenuValidation];
}
- (void)chooseToolMenuAction:(UIButton *)sender {
    int action=(int)sender.tag;BOOL valid=[self toolMenuStillValid];
    unsigned context=self.toolMenuContext,epoch=self.toolMenuEpoch;
    uint64_t size=self.toolMenuSize;[self closeToolMenu];
    if(action<0||action>=9||!valid)return;
    if(!s2i_touch_tool_menu(action,context,size,epoch))[self showAPKHint:@"The selected tool is no longer available." duration:2.5];
}
- (void)closeToolMenu {
    if(!self.toolMenuPanel)return;
    if(self.toolMenuPollTask){dispatch_block_cancel(self.toolMenuPollTask);self.toolMenuPollTask=nil;}
    [self.toolMenuPanel removeFromSuperview];self.toolMenuPanel=nil;[self refreshAPKControls];
}
- (void)showTouchSettings {
    if(self.settingsPanel||self.cheatPanel||self.toolMenuPanel)return;
    UIView *shade=[[UIView alloc]initWithFrame:self.bounds];shade.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    shade.backgroundColor=[UIColor colorWithWhite:0 alpha:.80];shade.accessibilityViewIsModal=YES;
    UIView *panel=[[UIView alloc]initWithFrame:CGRectZero];panel.translatesAutoresizingMaskIntoConstraints=NO;
    panel.backgroundColor=[UIColor colorWithRed:.07 green:.10 blue:.17 alpha:1];panel.layer.cornerRadius=16;
    [shade addSubview:panel];
    UILabel *title=[[UILabel alloc]init];title.text=@"Interface settings";title.textColor=UIColor.whiteColor;
    title.font=[UIFont systemFontOfSize:20 weight:UIFontWeightBold];title.translatesAutoresizingMaskIntoConstraints=NO;
    [panel addSubview:title];
    UIStackView *stack=[[UIStackView alloc]init];stack.axis=UILayoutConstraintAxisVertical;stack.spacing=12;
    stack.translatesAutoresizingMaskIntoConstraints=NO;[panel addSubview:stack];
    [stack addArrangedSubview:[self settingSwitchRow:@"UI swipe controls" key:@"ui_swipe_controls" fallback:YES selector:@selector(uiSwipeSettingChanged:)]];
    [stack addArrangedSubview:[self settingSwitchRow:@"Object height buttons" key:@"object_height_buttons" fallback:YES selector:@selector(heightSettingChanged:)]];
    UILabel *gestureHelp=[[UILabel alloc]init];
    gestureHelp.text=@"Gestures: swipe the time controls to change speed, use three fingers to change floors, and use two fingers to move/rotate/zoom where supported.";
    gestureHelp.textColor=UIColor.whiteColor;gestureHelp.font=[UIFont systemFontOfSize:13];
    gestureHelp.numberOfLines=0;[stack addArrangedSubview:gestureHelp];
    UILabel *heightHelp=[[UILabel alloc]init];
    heightHelp.text=@"Object height buttons repeat while held. Keep the pointer over a supported object.";
    heightHelp.textColor=UIColor.whiteColor;heightHelp.font=[UIFont systemFontOfSize:13];
    heightHelp.numberOfLines=0;[stack addArrangedSubview:heightHelp];
    [stack addArrangedSubview:[self settingSwitchRow:@"Show Build / Buy game tools" key:@"show_game_tools" fallback:NO selector:@selector(gameToolsSettingChanged:)]];
    self.uiScaleValueLabel=[[UILabel alloc]init];self.uiScaleValueLabel.textColor=UIColor.whiteColor;
    self.uiScaleValueLabel.font=[UIFont systemFontOfSize:14 weight:UIFontWeightSemibold];
    self.uiScaleValueLabel.text=[NSString stringWithFormat:@"UI scale %d%%",s2i_touch_ui_scale()];
    [stack addArrangedSubview:self.uiScaleValueLabel];
    UISlider *scale=[[UISlider alloc]init];scale.minimumValue=100;scale.maximumValue=300;scale.value=(float)MAX(100,MIN(300,s2i_touch_ui_scale()));
    [scale addTarget:self action:@selector(uiScaleChanged:) forControlEvents:UIControlEventValueChanged];
    [scale addTarget:self action:@selector(markNeighborhoodInput:) forControlEvents:UIControlEventTouchDown];
    [scale addTarget:self action:@selector(uiScaleFinished:) forControlEvents:UIControlEventTouchUpInside|UIControlEventTouchUpOutside|UIControlEventTouchCancel];
    scale.accessibilityLabel=@"UI scale";[stack addArrangedSubview:scale];
    UIButton *close=[self controlButton:@"Close" accessibility:@"Close interface settings" action:@selector(closeTouchSettings)];
    close.titleLabel.font=[UIFont systemFontOfSize:15 weight:UIFontWeightSemibold];close.translatesAutoresizingMaskIntoConstraints=NO;
    [panel addSubview:close];self.settingsPanel=shade;[self addSubview:shade];
    [NSLayoutConstraint activateConstraints:@[
        [panel.centerXAnchor constraintEqualToAnchor:shade.centerXAnchor],[panel.centerYAnchor constraintEqualToAnchor:shade.centerYAnchor],
        [panel.leadingAnchor constraintGreaterThanOrEqualToAnchor:shade.safeAreaLayoutGuide.leadingAnchor constant:16],
        [panel.trailingAnchor constraintLessThanOrEqualToAnchor:shade.safeAreaLayoutGuide.trailingAnchor constant:-16],
        [panel.widthAnchor constraintLessThanOrEqualToConstant:420],[panel.widthAnchor constraintGreaterThanOrEqualToConstant:280],
        [title.topAnchor constraintEqualToAnchor:panel.topAnchor constant:20],[title.leadingAnchor constraintEqualToAnchor:panel.leadingAnchor constant:18],
        [stack.topAnchor constraintEqualToAnchor:title.bottomAnchor constant:18],[stack.leadingAnchor constraintEqualToAnchor:panel.leadingAnchor constant:18],
        [stack.trailingAnchor constraintEqualToAnchor:panel.trailingAnchor constant:-18],
        [close.topAnchor constraintEqualToAnchor:stack.bottomAnchor constant:18],[close.bottomAnchor constraintEqualToAnchor:panel.bottomAnchor constant:-18],
        [close.centerXAnchor constraintEqualToAnchor:panel.centerXAnchor],[close.widthAnchor constraintGreaterThanOrEqualToConstant:120],[close.heightAnchor constraintEqualToConstant:42]
    ]];
    [self endCameraContact];[self stopFling];
}
- (UIView *)settingSwitchRow:(NSString *)title key:(NSString *)key fallback:(BOOL)fallback selector:(SEL)selector {
    UIView *row=[[UIView alloc]initWithFrame:CGRectMake(0,0,280,36)];row.translatesAutoresizingMaskIntoConstraints=NO;
    UILabel *label=[[UILabel alloc]init];label.text=title;label.textColor=UIColor.whiteColor;label.font=[UIFont systemFontOfSize:15];
    label.translatesAutoresizingMaskIntoConstraints=NO;[row addSubview:label];
    UISwitch *toggle=[[UISwitch alloc]init];toggle.on=[self prefBool:key fallback:fallback];toggle.accessibilityLabel=title;
    toggle.translatesAutoresizingMaskIntoConstraints=NO;toggle.tag=(NSInteger)[key hash];[toggle addTarget:self action:selector forControlEvents:UIControlEventValueChanged];
toggle.translatesAutoresizingMaskIntoConstraints=NO;toggle.tag=(NSInteger)[key hash];[toggle addTarget:self action:selector forControlEvents:UIControlEventValueChanged];[toggle addTarget:self action:@selector(markNeighborhoodInput:) forControlEvents:UIControlEventTouchDown];
    [row addSubview:toggle];
    [NSLayoutConstraint activateConstraints:@[
        [row.heightAnchor constraintEqualToConstant:38],[label.leadingAnchor constraintEqualToAnchor:row.leadingAnchor],
        [label.centerYAnchor constraintEqualToAnchor:row.centerYAnchor],[toggle.trailingAnchor constraintEqualToAnchor:row.trailingAnchor],
        [toggle.centerYAnchor constraintEqualToAnchor:row.centerYAnchor],[label.trailingAnchor constraintLessThanOrEqualToAnchor:toggle.leadingAnchor constant:-10]
    ]];
    toggle.accessibilityIdentifier=key;return row;
}
- (void)cancelGestureState {
    [self cancelPendingPrimaryPick];[self cancelLongPress];[self stopHeightRepeat];[self endCameraContact];[self stopFling];
    if(self.heldWorldCapture){
        s2i_touch_key_untracked(0x1Bu,1);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{s2i_touch_key_untracked(0x1Bu,0);});
    }
    s2i_touch_mouse_button(0,0);
    self.primary=nil;self.secondary=nil;self.tertiary=nil;self.validOrigin=NO;
    self.scrollOwner=0;self.velocityOriginTime=0;self.floorSwipeActive=self.floorSwipeDone=self.chordPossible=NO;
    self.moved=self.multi=self.pairGestureActive=self.singleCameraContinuation=self.heldPress=self.heldButton=NO;
    self.uiPanActive=self.objectTwistActive=self.sliderCapture=self.heldWorldCapture=NO;
    self.widgetSwipe=self.chooserPaged=NO;self.swipeRemainder=self.accumulatedScroll=0;
    self.pairScrollRemainder=self.objectTurnRemainder=0;
    self.previewActive=self.fillArmed=self.catalogDrag=self.catalogPressStarted=NO;self.pickupAnchorValid=NO;
    self.timeSpeedVisible=NO;self.timeSwipeIndicator.hidden=YES;
    if(self.swipeFeedbackLink){[self.swipeFeedbackLink invalidate];self.swipeFeedbackLink=nil;}
}
- (void)uiSwipeSettingChanged:(UISwitch *)sender {
    [NSUserDefaults.standardUserDefaults setBool:sender.isOn forKey:@"ui_swipe_controls"];
    [self cancelGestureState];[self showAPKHint:sender.isOn?@"UI swipe controls enabled.":@"UI swipe controls disabled." duration:1.8];
}
- (void)heightSettingChanged:(UISwitch *)sender {
    [NSUserDefaults.standardUserDefaults setBool:sender.isOn forKey:@"object_height_buttons"];
    if(!sender.isOn)[self stopHeightRepeat];
    [self refreshObjectControls];
}
- (void)gameToolsSettingChanged:(UISwitch *)sender {
    [NSUserDefaults.standardUserDefaults setBool:sender.isOn forKey:@"show_game_tools"];[self refreshAPKControls];
}
- (void)uiScaleChanged:(UISlider *)sender {
    unsigned scale=(unsigned)MAX(100,MIN(300,(NSInteger)lroundf(sender.value)));
    (void)scale;
    self.uiScaleValueLabel.text=[NSString stringWithFormat:@"UI scale %u%%",scale];
}
- (void)uiScaleFinished:(UISlider *)sender {
    int value=(int)lroundf(sender.value);
    if(!s2i_touch_set_ui_scale(value))[self showAPKHint:@"UI scale is busy; try again." duration:2.0];
}
- (void)closeTouchSettings {
    [self.settingsPanel removeFromSuperview];self.settingsPanel=nil;self.uiScaleValueLabel=nil;[self refreshAPKControls];
}
- (void)startNativeTextEditAtPoint:(CGPoint)point {
    if(self.textEditPanel||self.settingsPanel||self.toolMenuPanel)return;
    unsigned char bytes[513]={0};unsigned length=0;
    BOOL read=s2i_touch_text_read((float)(point.x/self.bounds.size.width),(float)(point.y/self.bounds.size.height),
        (float)self.bounds.size.width,(float)self.bounds.size.height,bytes,&length);
    if(!read||length>512){s2i_touch_text_cancel();return;}
    NSString *original=[[NSString alloc]initWithBytes:bytes length:length encoding:NSUTF8StringEncoding];
    if(!original||original.length>128){s2i_touch_text_cancel();[self showAPKHint:@"This field is too long to edit here." duration:2.5];return;}
    UIView *shade=[[UIView alloc]initWithFrame:self.bounds];shade.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    shade.backgroundColor=[UIColor colorWithWhite:0 alpha:.82];shade.accessibilityViewIsModal=YES;
    UIView *panel=[[UIView alloc]initWithFrame:CGRectZero];panel.translatesAutoresizingMaskIntoConstraints=NO;
    panel.backgroundColor=[UIColor colorWithRed:.08 green:.11 blue:.18 alpha:1];panel.layer.cornerRadius=15;[shade addSubview:panel];
    UILabel *title=[[UILabel alloc]init];title.text=@"Edit text";title.textColor=UIColor.whiteColor;
    title.font=[UIFont systemFontOfSize:19 weight:UIFontWeightBold];title.translatesAutoresizingMaskIntoConstraints=NO;[panel addSubview:title];
    self.textEditField=[[UITextField alloc]init];self.textEditField.text=original;self.textEditField.textColor=UIColor.blackColor;
    self.textEditField.backgroundColor=UIColor.whiteColor;self.textEditField.borderStyle=UITextBorderStyleRoundedRect;
    self.textEditField.autocapitalizationType=UITextAutocapitalizationTypeSentences;
    self.textEditField.autocorrectionType=UITextAutocorrectionTypeDefault;self.textEditField.returnKeyType=UIReturnKeyDone;
    self.textEditField.delegate=(id<UITextFieldDelegate>)self;self.textEditField.translatesAutoresizingMaskIntoConstraints=NO;
    [panel addSubview:self.textEditField];
    self.textEditError=[[UILabel alloc]init];self.textEditError.textColor=[UIColor colorWithRed:1 green:.55 blue:.50 alpha:1];
    self.textEditError.font=[UIFont systemFontOfSize:12];self.textEditError.numberOfLines=0;self.textEditError.translatesAutoresizingMaskIntoConstraints=NO;
    [panel addSubview:self.textEditError];
    UIStackView *buttons=[[UIStackView alloc]init];buttons.axis=UILayoutConstraintAxisHorizontal;buttons.spacing=10;buttons.distribution=UIStackViewDistributionFillEqually;buttons.translatesAutoresizingMaskIntoConstraints=NO;
    UIButton *cancel=[self controlButton:@"Cancel" accessibility:@"Cancel text editing" action:@selector(cancelNativeTextEdit)];
    self.textSaveButton=[self controlButton:@"Done" accessibility:@"Save edited text" action:@selector(saveNativeTextEdit)];
    cancel.titleLabel.font=self.textSaveButton.titleLabel.font=[UIFont systemFontOfSize:15 weight:UIFontWeightSemibold];
    [buttons addArrangedSubview:cancel];[buttons addArrangedSubview:self.textSaveButton];[panel addSubview:buttons];
    self.textEditPanel=shade;[self addSubview:shade];
    [NSLayoutConstraint activateConstraints:@[
        [panel.centerXAnchor constraintEqualToAnchor:shade.centerXAnchor],[panel.centerYAnchor constraintEqualToAnchor:shade.centerYAnchor],
        [panel.leadingAnchor constraintGreaterThanOrEqualToAnchor:shade.safeAreaLayoutGuide.leadingAnchor constant:16],
        [panel.trailingAnchor constraintLessThanOrEqualToAnchor:shade.safeAreaLayoutGuide.trailingAnchor constant:-16],
        [panel.widthAnchor constraintLessThanOrEqualToConstant:420],[panel.widthAnchor constraintGreaterThanOrEqualToConstant:270],
        [title.topAnchor constraintEqualToAnchor:panel.topAnchor constant:18],[title.leadingAnchor constraintEqualToAnchor:panel.leadingAnchor constant:16],
        [title.trailingAnchor constraintEqualToAnchor:panel.trailingAnchor constant:-16],
        [self.textEditField.topAnchor constraintEqualToAnchor:title.bottomAnchor constant:15],
        [self.textEditField.leadingAnchor constraintEqualToAnchor:panel.leadingAnchor constant:16],
        [self.textEditField.trailingAnchor constraintEqualToAnchor:panel.trailingAnchor constant:-16],[self.textEditField.heightAnchor constraintEqualToConstant:42],
        [self.textEditError.topAnchor constraintEqualToAnchor:self.textEditField.bottomAnchor constant:7],
        [self.textEditError.leadingAnchor constraintEqualToAnchor:panel.leadingAnchor constant:16],
        [self.textEditError.trailingAnchor constraintEqualToAnchor:panel.trailingAnchor constant:-16],
        [buttons.topAnchor constraintEqualToAnchor:self.textEditError.bottomAnchor constant:15],
        [buttons.leadingAnchor constraintEqualToAnchor:panel.leadingAnchor constant:16],[buttons.trailingAnchor constraintEqualToAnchor:panel.trailingAnchor constant:-16],
        [buttons.bottomAnchor constraintEqualToAnchor:panel.bottomAnchor constant:-16],[buttons.heightAnchor constraintEqualToConstant:44]
    ]];
    self.textCommandSerial=0;self.textCommandPending=NO;
    [self.textEditField becomeFirstResponder];
}
- (void)saveNativeTextEdit {
    if(!self.textEditPanel||self.textCommandPending)return;
    NSString *value=self.textEditField.text?:@"";NSData *data=[value dataUsingEncoding:NSUTF8StringEncoding];
    if(value.length>128||data.length>512||[value rangeOfString:[NSString stringWithFormat:@"%C",(unichar)0]].location!=NSNotFound){
        self.textEditError.text=@"Text must be 128 characters or fewer.";return;
    }
    uint64_t receipt=s2i_touch_text_replace(data.bytes,(unsigned)data.length);
    [self handleNativeTextReceipt:receipt];
}
- (void)handleNativeTextReceipt:(uint64_t)receipt {
    unsigned serial=(unsigned)(receipt>>32),status=(unsigned)receipt&255u;
    if(self.textCommandSerial&&serial!=self.textCommandSerial)return;
    if(status==1u&&serial){self.textCommandSerial=serial;self.textCommandPending=YES;self.textSaveButton.enabled=NO;[self pollNativeTextStatus:0];return;}
    self.textCommandPending=NO;self.textCommandSerial=0;
    if(status==2u||status==3u){[self closeNativeTextEditCancel:NO];return;}
    self.textSaveButton.enabled=YES;
    if(status==4u)self.textEditError.text=@"The field changed before the edit was applied.";
    else if(status==5u)self.textEditError.text=@"Text edit was cancelled.";
    else if(status==6u)self.textEditError.text=@"The game is busy. Try again.";
    else self.textEditError.text=@"The game could not accept this text.";
}
- (void)pollNativeTextStatus:(unsigned)attempt {
    unsigned serial=self.textCommandSerial;if(!serial||!self.textEditPanel)return;
    if(self.textPollTask)dispatch_block_cancel(self.textPollTask);
    __weak typeof(self) weakSelf=self;
    self.textPollTask=dispatch_block_create(0,^{
        __strong typeof(weakSelf) self=weakSelf;if(!self||!self.textEditPanel||self.textCommandSerial!=serial)return;
        uint64_t status=s2i_touch_text_status(serial);
        if((unsigned)(status>>32)==serial&&(status&255u)==1u&&attempt<30){[self pollNativeTextStatus:attempt+1];return;}
        [self handleNativeTextReceipt:status];
    });
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.1*NSEC_PER_SEC)),dispatch_get_main_queue(),self.textPollTask);
}
- (void)cancelNativeTextEdit { [self closeNativeTextEditCancel:YES]; }
- (void)closeNativeTextEditCancel:(BOOL)cancel {
    if(self.textPollTask){dispatch_block_cancel(self.textPollTask);self.textPollTask=nil;}
    if(cancel)s2i_touch_text_cancel();
    [self.textEditField resignFirstResponder];[self.textEditPanel removeFromSuperview];
    self.textEditPanel=nil;self.textEditField=nil;self.textEditError=nil;self.textSaveButton=nil;
    self.textCommandPending=NO;self.textCommandSerial=0;[self refreshAPKControls];
}
- (NSString *)swipeLabelForReceipt:(uint64_t)receipt {
    static NSArray<NSArray<NSString *> *> *families;static dispatch_once_t onceToken;
    dispatch_once(&onceToken,^{families=@[
        @[@"Paused",@"1× speed",@"2× speed",@"3× speed"],
        @[@"Needs",@"Relationships",@"Career",@"Simology",@"Rewards",@"Roommates"],
        @[@"Personality",@"Interests",@"Memories",@"Chemistry",@"Hobbies"],
        @[@"Personality",@"Interests",@"Behaviors",@"Memories"],
        @[@"Basics",@"Head",@"Hair",@"Cosmetics",@"Clothing",@"Personality"],
        @[@"Face preset",@"Brows",@"Eyes",@"Nose",@"Mouth",@"Chin",@"Face shape"],
        @[@"Brows",@"Glasses",@"Makeup",@"Costume",@"Stubble",@"Facial hair",@"Jewelry"],
        @[@"Basics",@"Breed",@"Personality",@"Collar",@"Coat",@"Body",@"Personality"]
    ];});
    unsigned family=(unsigned)(receipt>>40)&15u,position=(unsigned)(receipt>>32)&15u,count=(unsigned)(receipt>>36)&15u;
    uint32_t id=(uint32_t)receipt;NSInteger index=-1;
    if(family==0||family==1){
        static const uint32_t speedIDs[]={0x27D7258Fu,0x57E01CC1u,0x37E01CC3u,0x47E01CC5u};
        static const uint32_t hudIDs[]={0x0D8AB291u,0x17DEFBF5u,0x57DEFBF4u,0x47DEFBF2u,0x8B85BA4Eu,0x8B85BADDu};
        const uint32_t *ids=family==0?speedIDs:hudIDs;NSUInteger n=family==0?4:6;
        for(NSUInteger i=0;i<n;i++)if(ids[i]==id)index=(NSInteger)i;
    }else if(family==2)index=(NSInteger)(id>>28)-4;
    else if(family==3)index=(NSInteger)id-0xB1;
    else if(family==4)index=(NSInteger)position-1;
    else index=(NSInteger)(id&0xFFFFu);
    if(family>=families.count||index<0||index>=families[family].count||position==0||position>count)return nil;
    return [NSString stringWithFormat:@"%@ · %u/%u",families[family][index],position,count];
}
- (void)startSwipeFeedbackPolling {
    if(self.swipeFeedbackLink)return;
    self.swipeFeedbackStarted=CACurrentMediaTime();
    self.swipeFeedbackLink=[CADisplayLink displayLinkWithTarget:self selector:@selector(pollSwipeFeedback:)];
    self.swipeFeedbackLink.preferredFramesPerSecond=30;
    [self.swipeFeedbackLink addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
}
- (void)pollSwipeFeedback:(CADisplayLink *)link {
    uint64_t receipt=s2i_touch_swipe_feedback();
    if(receipt&&receipt!=self.seenSwipeFeedback){
        self.seenSwipeFeedback=receipt;NSString *label=[self swipeLabelForReceipt:receipt];
        if(label.length){
            self.swipeFeedbackLabel.text=label;self.swipeFeedbackLabel.hidden=NO;
            unsigned generation=++self.swipeFeedbackGeneration;
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(1.4*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
                if(self.swipeFeedbackGeneration==generation)self.swipeFeedbackLabel.hidden=YES;
            });
            UIAccessibilityPostNotification(UIAccessibilityAnnouncementNotification,label);
        }
        [link invalidate];self.swipeFeedbackLink=nil;return;
    }
    if(link.timestamp-self.swipeFeedbackStarted>1.0){[link invalidate];self.swipeFeedbackLink=nil;}
}

- (void)markNeighborhoodInput:(id)sender
{
    (void)sender;
    (void)s2i_touch_neighborhood_input("touch-control");
}

- (UIButton *)controlButton:(NSString *)title accessibility:(NSString *)label action:(SEL)action {
    UIButton *button=[UIButton buttonWithType:UIButtonTypeSystem];
    [button setTitle:title forState:UIControlStateNormal];
    [button setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
    [button setTitleColor:[UIColor colorWithWhite:1 alpha:.35] forState:UIControlStateDisabled];
    button.titleLabel.font=[UIFont systemFontOfSize:22 weight:UIFontWeightSemibold];
    button.backgroundColor=[UIColor colorWithRed:.14 green:.22 blue:.43 alpha:.94];
    button.layer.cornerRadius=11;button.layer.borderWidth=1;
    button.layer.borderColor=[UIColor colorWithWhite:1 alpha:.55].CGColor;
    button.accessibilityLabel=label;
    [button addTarget:self action:action forControlEvents:UIControlEventTouchUpInside];
    [button addTarget:self action:@selector(markNeighborhoodInput:) forControlEvents:UIControlEventTouchDown];
    return button;
}
- (void)buildObjectControls {
    self.objectCostLabel=[[UILabel alloc]initWithFrame:CGRectZero];
    self.objectCostLabel.textColor=UIColor.whiteColor;
    self.objectCostLabel.backgroundColor=[UIColor colorWithWhite:0 alpha:.72];
    self.objectCostLabel.font=[UIFont systemFontOfSize:14 weight:UIFontWeightSemibold];
    self.objectCostLabel.textAlignment=NSTextAlignmentCenter;
    self.objectCostLabel.layer.cornerRadius=8;self.objectCostLabel.clipsToBounds=YES;
    self.objectCostLabel.hidden=YES;[self addSubview:self.objectCostLabel];
    self.rotateButton=[self controlButton:@"↻" accessibility:@"Rotate object" action:@selector(rotateObject)];
    self.placeButton=[self controlButton:@"✓" accessibility:@"Place object" action:@selector(placeObject)];
    self.cancelButton=[self controlButton:@"×" accessibility:@"Cancel object placement" action:@selector(cancelObject)];
    self.raiseButton=[self controlButton:@"↑" accessibility:@"Raise object" action:nil];
    self.lowerButton=[self controlButton:@"↓" accessibility:@"Lower object" action:nil];
    self.raiseButton.tag=1;self.lowerButton.tag=-1;
    for(UIButton *b in @[self.raiseButton,self.lowerButton]){
        [b addTarget:self action:@selector(heightButtonDown:) forControlEvents:UIControlEventTouchDown];
        [b addTarget:self action:@selector(heightButtonUp:) forControlEvents:UIControlEventTouchUpInside|UIControlEventTouchUpOutside|UIControlEventTouchCancel];
    }
    for(UIButton *b in @[self.rotateButton,self.placeButton,self.cancelButton,self.raiseButton,self.lowerButton]){
        b.hidden=YES;[self addSubview:b];
    }
}
- (BOOL)buildBuyContext:(unsigned)c { return c==256u||c==512u; }
- (BOOL)townLotControlsVisible {
    unsigned context=s2i_touch_context();
    return context==S2TouchTown&&(uint32_t)s2i_touch_tool_token()==7u;
}
- (BOOL)townLotReady {
    return [self townLotControlsVisible]&&!self.primary&&!self.secondary&&!self.tertiary&&
        !self.pendingPickSerial&&!self.pendingSecondaryPickSerial&&!self.pendingCommandSerial&&
        !self.pendingControllerKeys&&!self.heldPress&&!self.heldButton&&!self.catalogPressStarted&&
        !self.targetMenu&&!self.townLotPlacePending;
}
- (BOOL)canPlaceTownLot { return [self townLotReady]; }
- (BOOL)canCancelTownLot {
    return [self townLotControlsVisible]&&!self.primary&&!self.secondary&&!self.tertiary&&
        !self.pendingPickSerial&&!self.pendingSecondaryPickSerial&&!self.pendingCommandSerial&&
        !self.pendingControllerKeys&&!self.heldPress&&!self.heldButton&&!self.catalogPressStarted&&
        !self.targetMenu;
}
- (BOOL)uiSwipeControlsEnabled {
    id saved=[NSUserDefaults.standardUserDefaults objectForKey:@"ui_swipe_controls"];
    return saved ? [saved boolValue] : YES;
}
- (BOOL)previewStillValid {
    return self.previewActive&&[self buildBuyContext:s2i_touch_context()]&&
      s2i_touch_context()==self.previewContext&&s2i_touch_tool_token()==self.previewTool&&
      s2i_touch_game_size()==self.previewSize&&s2i_touch_layout_epoch()==self.previewEpoch&&
      self.bounds.size.width>0&&self.bounds.size.height>0;
}
- (void)refreshObjectControls {
    BOOL objectVisible=[self buildBuyContext:s2i_touch_context()]&&s2i_touch_tool_token()==2&&
        !self.targetMenu&&self.bounds.size.width>0&&self.bounds.size.height>0;
    BOOL townLotVisible=[self townLotControlsVisible]&&!self.targetMenu&&
        self.bounds.size.width>0&&self.bounds.size.height>0;
    BOOL visible=objectVisible||townLotVisible;
    self.objectCostLabel.hidden=!objectVisible;
    for(UIView *v in @[self.rotateButton,self.placeButton,self.cancelButton,self.raiseButton,self.lowerButton])v.hidden=!visible;
    if(!visible){[self stopHeightRepeat];self.previewActive=NO;self.pendingCommandSerial=0;return;}
    if(objectVisible){
        int cost=s2i_touch_object_cost();
        self.objectCostLabel.text=cost>=0?[NSString stringWithFormat:@"§ %d",cost]:@"";
    }else{
        self.previewActive=NO;self.objectCostLabel.text=@"";
    }
    BOOL objectReady=objectVisible&&self.previewActive&&[self previewStillValid]&&
        self.pendingCommandSerial==0&&!self.primary&&!self.heldPress&&!self.pendingPickSerial;
    BOOL lotReady=townLotVisible&&[self townLotReady];
    BOOL objectCancelReady=objectVisible&&self.pendingCommandSerial==0&&!self.primary&&
        !self.heldPress&&!self.pendingPickSerial&&!self.pendingSecondaryPickSerial&&!self.pendingControllerKeys;
    self.rotateButton.accessibilityLabel=townLotVisible?@"Rotate lot":@"Rotate object";
    self.placeButton.accessibilityLabel=townLotVisible?@"Place lot":@"Place object";
    self.cancelButton.accessibilityLabel=townLotVisible?@"Cancel lot placement":@"Cancel object placement";
    self.rotateButton.enabled=objectReady||lotReady;
    self.placeButton.enabled=objectReady||lotReady;
    BOOL heightVisible=objectVisible&&[self prefBool:@"object_height_buttons" fallback:YES]&&
        s2i_touch_object_height_capable(s2i_touch_tool_token());
    BOOL heightReady=objectReady&&heightVisible;
    self.raiseButton.hidden=!heightVisible;self.lowerButton.hidden=!heightVisible;
    if(!heightVisible)[self stopHeightRepeat];
    self.raiseButton.enabled=heightReady;
    self.lowerButton.enabled=heightReady;
    self.cancelButton.enabled=objectCancelReady||(townLotVisible&&[self canCancelTownLot]);
    [self refreshAPKControls];
}
- (void)scheduleObjectControlRefresh:(unsigned)attempts {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.12*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
        [self refreshObjectControls];
        if(attempts>1)[self scheduleObjectControlRefresh:attempts-1];
    });
}
- (void)layoutObjectControls {
    CGFloat right=MAX(12.0,self.safeAreaInsets.right+8.0);
    CGFloat top=MAX(12.0,self.safeAreaInsets.top+8.0);
    CGFloat bottom=MAX(12.0,self.safeAreaInsets.bottom+8.0);
    CGFloat width=54,height=46,gap=6;
    CGFloat x=self.bounds.size.width-right-width;
    CGFloat centerY=(self.bounds.size.height+top-bottom)*.5;
    CGFloat total=height*3+gap*2;
    CGFloat y=MAX(top,MIN(self.bounds.size.height-bottom-total,centerY-total*.5));
    self.objectCostLabel.frame=CGRectMake(x-4,y-30,width+8,24);
    self.rotateButton.frame=CGRectMake(x,y,width,height);
    self.placeButton.frame=CGRectMake(x,y+height+gap,width,height);
    self.cancelButton.frame=CGRectMake(x,y+(height+gap)*2,width,height);
    self.raiseButton.frame=CGRectMake(x,top,width,height);
    self.lowerButton.frame=CGRectMake(x,top+height+gap,width,height);
}
- (void)updatePreviewAtPoint:(CGPoint)p {
    unsigned context=s2i_touch_context();uint64_t tool=s2i_touch_tool_token();
    uint64_t size=s2i_touch_game_size(),epoch=s2i_touch_layout_epoch();
    if(![self buildBuyContext:context]||tool!=2||!size||!s2i_touch_object_preview(tool))return;
    /* Android Click retains its pickupAnchor aimX/aimY while the catalog tool token changes.
       Replay that anchor before the current drag sample so the native preview starts at the
       same cursor point, then follows the active finger exactly as Android does. */
    if(self.pickupAnchorValid){
        CGPoint anchor=self.pickupAnchorPoint;
        s2i_touch_mouse_warp((float)(anchor.x/self.bounds.size.width),(float)(anchor.y/self.bounds.size.height),
                             (float)self.bounds.size.width,(float)self.bounds.size.height);
        self.pickupAnchorValid=NO;
    }
    s2i_touch_mouse_warp((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
                         (float)self.bounds.size.width,(float)self.bounds.size.height);
    self.previewActive=YES;self.previewPoint=p;self.previewContext=context;
    self.previewTool=tool;self.previewSize=size;self.previewEpoch=epoch;
    [self refreshObjectControls];
}
- (void)sendPlacementClick {
    if(![self previewStillValid])return;
    CGPoint p=self.previewPoint;
    s2i_touch_mouse_warp((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
                         (float)self.bounds.size.width,(float)self.bounds.size.height);
    s2i_touch_mouse_button(0,1);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.05*NSEC_PER_SEC)),dispatch_get_main_queue(),^{s2i_touch_mouse_button(0,0);});
    self.previewActive=NO;[self refreshObjectControls];
}
- (void)pollObjectCommand:(unsigned)serial kind:(int)kind attempts:(unsigned)attempts {
    if(!serial||self.pendingCommandSerial!=serial)return;
    uint64_t receipt=kind==1?s2i_touch_rotate_object_status(serial):s2i_touch_fill_room_status(serial);
    if((unsigned)(receipt>>32)==serial&&(receipt&255u)==1u&&attempts<24){
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.1*NSEC_PER_SEC)),dispatch_get_main_queue(),^{[self pollObjectCommand:serial kind:kind attempts:attempts+1];});
        return;
    }
    self.pendingCommandSerial=0;[self refreshObjectControls];
}
- (void)sendObjectCommand:(uint64_t)receipt kind:(int)kind {
    unsigned serial=(unsigned)(receipt>>32);unsigned status=(unsigned)receipt&255u;
    if(status==1&&serial){self.pendingCommandSerial=serial;[self pollObjectCommand:serial kind:kind attempts:0];}
    else [self refreshObjectControls];
}
- (void)changeObjectRotationDirection:(int)direction {
    if(![self previewStillValid]||self.pendingCommandSerial)return;
    CGPoint p=self.previewPoint;
    uint64_t r=s2i_touch_rotate_object((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
        (float)self.bounds.size.width,(float)self.bounds.size.height,self.previewTool,self.previewContext,self.previewSize,(unsigned)self.previewEpoch,direction<0?-1:1);
    [self sendObjectCommand:r kind:1];
}
- (void)placeTownLot {
    if(![self canPlaceTownLot])return;
    self.townLotPlacePending=YES;[self refreshObjectControls];
    /* Android places the lot at the cursor left by the lot-drag gesture; do not warp it. */
    s2i_touch_mouse_button(0,1);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
        s2i_touch_mouse_button(0,0);self.townLotPlacePending=NO;[self refreshObjectControls];
    });
}
- (void)cancelTownLot {
    if(![self canCancelTownLot])return;
    [self cancelGestureState];
    [self sendCurrentStateKey:0x1Bu];
    [self refreshObjectControls];
}
- (void)rotateObject {
    if([self townLotControlsVisible]){
        if([self townLotReady])[self sendCurrentStateKey:0xBCu];
        return;
    }
    [self changeObjectRotationDirection:-1];
}
- (void)placeObject {
    if([self townLotControlsVisible]){[self placeTownLot];return;}
    [self sendPlacementClick];
}
- (void)cancelObject {
    if([self townLotControlsVisible]){[self cancelTownLot];return;}
    if(![self buildBuyContext:s2i_touch_context()]||s2i_touch_tool_token()!=2||self.pendingCommandSerial)return;
    s2i_touch_mouse_button(0,0);s2i_touch_key(0x1B,1);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{s2i_touch_key(0x1B,0);});
    (void)s2i_touch_clear_catalog();self.previewActive=NO;[self refreshObjectControls];
}
- (void)changeObjectHeight:(int)direction {
    if(![self previewStillValid]||self.pendingCommandSerial||!s2i_touch_object_height_capable(self.previewTool))return;
    CGPoint p=self.previewPoint;
    uint64_t r=s2i_touch_height_object((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
        (float)self.bounds.size.width,(float)self.bounds.size.height,self.previewTool,self.previewContext,self.previewSize,(unsigned)self.previewEpoch,direction);
    [self sendObjectCommand:r kind:1];
}
- (void)stopHeightRepeat {
    if(self.heightRepeatTask){dispatch_block_cancel(self.heightRepeatTask);self.heightRepeatTask=nil;}
}
- (void)scheduleHeightRepeat:(NSTimeInterval)delay {
    [self stopHeightRepeat];
    __weak typeof(self) weakSelf=self;
    self.heightRepeatTask=dispatch_block_create(0,^{
        __strong typeof(weakSelf) self=weakSelf;if(!self)return;
        UIButton *button=self.heightRepeatDirection>0?self.raiseButton:self.lowerButton;
        BOOL valid=button.isHighlighted&&self.previewActive&&[self previewStillValid]&&
          self.previewContext==self.heightRepeatContext&&self.previewTool==self.heightRepeatTool&&
          self.previewSize==self.heightRepeatSize&&self.previewEpoch==self.heightRepeatEpoch;
        if(!valid){[self stopHeightRepeat];return;}
        [self changeObjectHeight:self.heightRepeatDirection];
        [self scheduleHeightRepeat:0.15];
    });
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(delay*NSEC_PER_SEC)),dispatch_get_main_queue(),self.heightRepeatTask);
}
- (void)heightButtonDown:(UIButton *)button {
    [self stopHeightRepeat];
    if(![self previewStillValid]||!s2i_touch_object_height_capable(self.previewTool))return;
    self.heightRepeatDirection=(int)button.tag;
    self.heightRepeatContext=self.previewContext;self.heightRepeatTool=self.previewTool;
    self.heightRepeatSize=self.previewSize;self.heightRepeatEpoch=self.previewEpoch;
    [self changeObjectHeight:self.heightRepeatDirection];
    [self scheduleHeightRepeat:0.4];
}
- (void)heightButtonUp:(UIButton *)button {(void)button;[self stopHeightRepeat];}
- (void)startCatalogClickAt:(CGPoint)p {
    if(self.catalogPressStarted)return;
    self.catalogPressStarted=YES;
    self.pickupAnchorPoint=p;self.pickupAnchorValid=YES;
    s2i_touch_mouse_warp((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
                         (float)self.bounds.size.width,(float)self.bounds.size.height);
    s2i_touch_mouse_button(0,1);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.05*NSEC_PER_SEC)),dispatch_get_main_queue(),^{s2i_touch_mouse_button(0,0);});
}
- (BOOL)townLotGesture {
    return self.originContext==S2TouchTown&&(uint32_t)self.originTool==7u;
}
- (BOOL)isNavigationContext:(unsigned)c tool:(uint64_t)t {
    if(c&(S2TouchBlockers|S2TouchTextFocus))return NO;
    if(c&S2TouchCAS)return YES;
    if(c&S2TouchTown)return t!=7;
    return t==1||((c&S2TouchLive)&&t==0);
}
- (BOOL)originStillValid {
    return self.validOrigin&&self.bounds.size.width>0&&self.bounds.size.height>0&&
      s2i_touch_context()==self.originContext&&s2i_touch_tool_token()==self.originTool&&
      s2i_touch_game_size()==self.originSize&&s2i_touch_layout_epoch()==self.originEpoch;
}
- (void)endCameraContact {if(self.cameraActive){self.cameraActive=NO;s2i_touch_camera_contact(0);}}
- (void)cancelLongPress { if(self.longPressTask){dispatch_block_cancel(self.longPressTask);self.longPressTask=nil;} }

- (BOOL)cheatMenuStillValid {
    return self.cheatPanel && s2i_touch_context()==self.cheatContext &&
      s2i_touch_game_size()==self.cheatSize && s2i_touch_layout_epoch()==self.cheatEpoch &&
      !(self.cheatContext&S2TouchBlockers);
}
- (NSUInteger)cheatGroupForName:(NSString *)name {
    NSString *n=name.lowercaseString;
    if([n containsString:@"money"]||[n containsString:@"fund"]||[n isEqual:@"kaching"]||[n isEqual:@"motherlode"]||[n containsString:@"aspiration"]||[n containsString:@"motive"]||[n containsString:@"careerreward"])return 0;
    if([n containsString:@"aging"]||[n containsString:@"agesim"]||[n containsString:@"simdna"]||[n containsString:@"simoutfit"]||[n containsString:@"skeleton"]||[n containsString:@"headline"]||[n containsString:@"plumbbob"]||[n containsString:@"neighbortofamily"]||[n isEqual:@"forcetwins"]||[n isEqual:@"faceblendlimits"])return 1;
    if([n containsString:@"object"]||[n containsString:@"wall"]||[n containsString:@"fence"]||[n containsString:@"awning"]||[n containsString:@"roof"]||[n containsString:@"floor"]||[n containsString:@"level"]||[n containsString:@"placement"])return 2;
    if([n containsString:@"neighborhood"]||[n containsString:@"lot"]||[n containsString:@"terrain"]||[n containsString:@"vacation"])return 3;
    if([n isEqual:@"sethour"]||[n containsString:@"slowmotion"]||[n containsString:@"speed"]||[n containsString:@"time"]||[n hasPrefix:@"displayanim"])return 4;
    if([n containsString:@"bloom"]||[n containsString:@"vignette"]||[n containsString:@"filmgrain"]||[n containsString:@"letterbox"]||[n containsString:@"render"]||[n containsString:@"vsync"]||[n containsString:@"effect"]||[n containsString:@"audio"]||[n isEqual:@"eh"]||[n isEqual:@"aev"]||[n isEqual:@"ams"]||[n isEqual:@"listener"]||[n isEqual:@"fog"]||[n containsString:@"overlay"]||[n containsString:@"lightmap"]||[n isEqual:@"unlitroomcolor"])return 5;
    if([n isEqual:@"testingcheatsenabled"]||[n hasSuffix:@"prop"]||[n isEqual:@"help"]||[n isEqual:@"clear"]||[n isEqual:@"exit"]||[n isEqual:@"expand"]||[n isEqual:@"history"]||[n isEqual:@"gameversion"])return 6;
    return 7;
}
- (NSArray<NSDictionary *> *)readCheatRows:(unsigned)serial {
    unsigned count=0;if(!s2i_touch_cheats_rows(serial,&count)||count>8192)return @[];
    NSMutableArray *rows=[NSMutableArray arrayWithCapacity:count+1];BOOL hasTesting=NO;
    for(unsigned i=0;i<count;i++){
        char buffer[13000]={0};if(!s2i_touch_cheats_row(serial,i,buffer,sizeof(buffer)))continue;
        NSString *line=[[NSString alloc]initWithUTF8String:buffer];if(!line.length)continue;
        NSRange tab=[line rangeOfString:@"\t"];
        NSString *name=tab.location==NSNotFound?line:[line substringToIndex:tab.location];
        NSString *help=tab.location==NSNotFound?@"" : [line substringFromIndex:tab.location+1];
        if(!name.length)continue;
        if([name caseInsensitiveCompare:@"testingcheatsenabled"]==NSOrderedSame)hasTesting=YES;
        [rows addObject:@{@"name":name,@"input":name,@"help":help,@"group":@([self cheatGroupForName:name])}];
    }
    if(!hasTesting)[rows addObject:@{@"name":@"testingcheatsenabled",@"input":@"boolProp testingcheatsenabled true",@"help":@"Use true to enable developer mode and show the testingcheats checkbox in Live mode. Use false to turn it off.",@"group":@6}];
    [rows sortUsingComparator:^NSComparisonResult(NSDictionary *a,NSDictionary *b){return [a[@"name"] localizedCaseInsensitiveCompare:b[@"name"]];}];
    return rows;
}
- (UIButton *)cheatButton:(NSString *)title action:(SEL)action {
    UIButton *b=[UIButton buttonWithType:UIButtonTypeSystem];[b setTitle:title forState:UIControlStateNormal];
    [b setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];b.titleLabel.font=[UIFont systemFontOfSize:16 weight:UIFontWeightMedium];
    b.backgroundColor=[UIColor colorWithRed:.17 green:.25 blue:.43 alpha:1];b.layer.cornerRadius=10;
    b.contentEdgeInsets=UIEdgeInsetsMake(10,12,10,12);[b addTarget:self action:action forControlEvents:UIControlEventTouchUpInside];return b;
}
- (void)cheatAddButton:(NSString *)title action:(SEL)action {
    UIButton *b=[self cheatButton:title action:action];b.contentHorizontalAlignment=UIControlContentHorizontalAlignmentLeft;
    [self.cheatStack addArrangedSubview:b];
}
- (void)buildCheatShell {
    if(self.cheatPanel)return;
    UIView *shade=[[UIView alloc]initWithFrame:self.bounds];shade.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    shade.backgroundColor=[UIColor colorWithWhite:0 alpha:.78];shade.accessibilityViewIsModal=YES;
    UIView *panel=[[UIView alloc]initWithFrame:CGRectZero];panel.backgroundColor=[UIColor colorWithRed:.07 green:.10 blue:.17 alpha:1];
    panel.layer.cornerRadius=18;panel.layer.borderWidth=1;panel.layer.borderColor=[UIColor colorWithWhite:1 alpha:.22].CGColor;
    panel.translatesAutoresizingMaskIntoConstraints=NO;[shade addSubview:panel];
    UILabel *title=[[UILabel alloc]init];title.text=@"Game Cheats";title.textColor=UIColor.whiteColor;
    title.font=[UIFont systemFontOfSize:21 weight:UIFontWeightBold];title.translatesAutoresizingMaskIntoConstraints=NO;
    UIButton *close=[self cheatButton:@"Close" action:@selector(closeCheats)];close.translatesAutoresizingMaskIntoConstraints=NO;
    UIScrollView *scroll=[[UIScrollView alloc]init];scroll.translatesAutoresizingMaskIntoConstraints=NO;
    UIStackView *stack=[[UIStackView alloc]init];stack.axis=UILayoutConstraintAxisVertical;stack.spacing=9;stack.translatesAutoresizingMaskIntoConstraints=NO;
    [scroll addSubview:stack];[panel addSubview:title];[panel addSubview:close];[panel addSubview:scroll];[self addSubview:shade];
    UILayoutGuide *safe=self.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
      [panel.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:12],[panel.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-12],
      [panel.topAnchor constraintGreaterThanOrEqualToAnchor:safe.topAnchor constant:12],[panel.bottomAnchor constraintLessThanOrEqualToAnchor:safe.bottomAnchor constant:-12],
      [panel.centerYAnchor constraintEqualToAnchor:safe.centerYAnchor],[panel.heightAnchor constraintLessThanOrEqualToAnchor:safe.heightAnchor constant:-24],
      [title.topAnchor constraintEqualToAnchor:panel.topAnchor constant:16],[title.leadingAnchor constraintEqualToAnchor:panel.leadingAnchor constant:18],
      [title.trailingAnchor constraintLessThanOrEqualToAnchor:close.leadingAnchor constant:-8],
      [close.centerYAnchor constraintEqualToAnchor:title.centerYAnchor],[close.trailingAnchor constraintEqualToAnchor:panel.trailingAnchor constant:-12],
      [scroll.topAnchor constraintEqualToAnchor:title.bottomAnchor constant:14],[scroll.leadingAnchor constraintEqualToAnchor:panel.leadingAnchor constant:14],
      [scroll.trailingAnchor constraintEqualToAnchor:panel.trailingAnchor constant:-14],[scroll.bottomAnchor constraintEqualToAnchor:panel.bottomAnchor constant:-14],
      [stack.topAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.topAnchor],[stack.bottomAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.bottomAnchor],
      [stack.leadingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.leadingAnchor],[stack.trailingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.trailingAnchor],
      [stack.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor]
    ]];
    self.cheatPanel=shade;self.cheatScroll=scroll;self.cheatStack=stack;self.accessibilityElementsHidden=NO;
}
- (void)showCheatGroups {
    if(![self cheatMenuStillValid]){[self closeCheats];return;}
    [self.cheatStack.arrangedSubviews makeObjectsPerformSelector:@selector(removeFromSuperview)];
    NSArray *groups=@[@"Money, needs and rewards",@"Sims and family",@"Building and objects",@"Neighborhood and lots",@"Time and animation",@"Graphics, effects and audio",@"Properties and console",@"Diagnostics and other commands"];
    for(NSUInteger i=0;i<groups.count;i++){
        NSUInteger count=[[self.cheatRows filteredArrayUsingPredicate:[NSPredicate predicateWithFormat:@"group == %lu",(unsigned long)i]] count];
        [self cheatAddButton:[NSString stringWithFormat:@"%@ (%lu)",groups[i],(unsigned long)count] action:@selector(selectCheatGroup:)];
        ((UIButton *)self.cheatStack.arrangedSubviews.lastObject).tag=(NSInteger)i;
    }
    [self cheatAddButton:@"Console" action:@selector(showCheatConsole)];
    [self.cheatScroll setContentOffset:CGPointZero animated:NO];
}
- (void)selectCheatGroup:(UIButton *)sender {
    if(![self cheatMenuStillValid]){[self closeCheats];return;}
    self.cheatGroup=(unsigned)sender.tag;[self.cheatStack.arrangedSubviews makeObjectsPerformSelector:@selector(removeFromSuperview)];
    NSArray *items=[self.cheatRows filteredArrayUsingPredicate:[NSPredicate predicateWithFormat:@"group == %u",self.cheatGroup]];
    [self cheatAddButton:@"‹ All groups" action:@selector(showCheatGroups)];
    for(NSDictionary *row in items){[self cheatAddButton:row[@"name"] action:@selector(selectCheatCommand:)];((UIButton *)self.cheatStack.arrangedSubviews.lastObject).tag=[self.cheatRows indexOfObject:row];}
    [self cheatAddButton:@"Console" action:@selector(showCheatConsole)];
    [self.cheatScroll setContentOffset:CGPointZero animated:NO];
}
- (void)selectCheatCommand:(UIButton *)sender {
    if(sender.tag<self.cheatRows.count){NSDictionary *row=self.cheatRows[sender.tag];NSString *initial=row[@"input"];if(!initial)initial=row[@"name"];[self showCheatConsoleWithCommand:initial help:row[@"help"]];}
}
- (void)showCheatConsole { [self showCheatConsoleWithCommand:@"" help:@"Enter a game command. Select a cheat to read its original syntax."]; }
- (void)showCheatConsoleWithCommand:(NSString *)command help:(NSString *)help {
    if(![self cheatMenuStillValid]){[self closeCheats];return;}
    [self.cheatStack.arrangedSubviews makeObjectsPerformSelector:@selector(removeFromSuperview)];
    [self cheatAddButton:@"‹ All groups" action:@selector(showCheatGroups)];
    self.cheatEntry=[[UITextField alloc]init];self.cheatEntry.text=command;self.cheatEntry.textColor=UIColor.whiteColor;
    self.cheatEntry.tintColor=UIColor.whiteColor;self.cheatEntry.backgroundColor=[UIColor colorWithWhite:1 alpha:.12];
    self.cheatEntry.borderStyle=UITextBorderStyleRoundedRect;self.cheatEntry.autocapitalizationType=UITextAutocapitalizationTypeNone;
    self.cheatEntry.autocorrectionType=UITextAutocorrectionTypeNo;self.cheatEntry.spellCheckingType=UITextSpellCheckingTypeNo;
    self.cheatEntry.returnKeyType=UIReturnKeyDone;self.cheatEntry.delegate=(id<UITextFieldDelegate>)self;
    self.cheatEntry.accessibilityLabel=@"Game cheat command";[self.cheatStack addArrangedSubview:self.cheatEntry];
    UILabel *helpLabel=[[UILabel alloc]init];helpLabel.text=help;helpLabel.textColor=UIColor.whiteColor;helpLabel.numberOfLines=0;
    helpLabel.font=[UIFont systemFontOfSize:14];self.cheatHelp=helpLabel;[self.cheatStack addArrangedSubview:helpLabel];
    [self cheatAddButton:@"Execute" action:@selector(executeCheat)];
    [self.cheatEntry becomeFirstResponder];[self.cheatScroll setContentOffset:CGPointZero animated:NO];
}
- (BOOL)textFieldShouldReturn:(UITextField *)textField {
    if(textField==self.textEditField){[self saveNativeTextEdit];return YES;}
    [self executeCheat];return YES;
}
- (void)executeCheat {
    if(![self cheatMenuStillValid]||self.cheatSerial)return;
    NSString *command=[self.cheatEntry.text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    if(!command.length||command.length>128||[command containsString:@"\n"]||[command containsString:@"\r"]){self.cheatHelp.text=@"Invalid command.";return;}
    uint64_t receipt=s2i_touch_cheats_request(command.UTF8String);[self handleCheatReceipt:receipt];
}
- (void)handleCheatReceipt:(uint64_t)receipt {
    unsigned serial=(unsigned)(receipt>>32),status=(unsigned)receipt&255u;
    if(self.cheatSerial&&serial!=self.cheatSerial)return;
    if(status==1u&&serial){self.cheatSerial=serial;[self pollCheatStatus:0];return;}
    self.cheatSerial=0;
    if(status==2u&&self.cheatCatalogRequest&&[self cheatMenuStillValid]){
        self.cheatRows=[self readCheatRows:serial];self.cheatCatalogRequest=NO;[self showCheatGroups];return;
    }
    if(status==2u){self.cheatHelp.text=@"Command sent to the game.";}
    else if(status==5u){self.cheatHelp.text=@"Command cancelled before execution.";}
    else if(status==6u){self.cheatHelp.text=@"Please wait for the current command.";}
    else {self.cheatHelp.text=@"The game could not accept this command. Check syntax and game mode.";}
    UIAccessibilityPostNotification(UIAccessibilityAnnouncementNotification,self.cheatHelp.text?:@"");
}
- (void)pollCheatStatus:(unsigned)attempt {
    unsigned serial=self.cheatSerial;if(!serial)return;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.1*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
        if(!self.cheatPanel||![self cheatMenuStillValid]||self.cheatSerial!=serial){s2i_touch_cheats_cancel();self.cheatSerial=0;return;}
        uint64_t status=s2i_touch_cheats_status(serial);
        if((unsigned)(status>>32)==serial&&(status&255u)==1u&&attempt<24){[self pollCheatStatus:attempt+1];return;}
        [self handleCheatReceipt:status];
    });
}
- (void)openCheats {
    if(self.cheatPanel||!self.validOrigin||![self originStillValid]||
       (self.originContext&S2TouchBlockers)||!self.originSize)return;
    self.cheatContext=self.originContext;self.cheatSize=self.originSize;self.cheatEpoch=self.originEpoch;
    self.cheatCatalogRequest=YES;self.cheatRows=@[];[self buildCheatShell];[self showCheatLoading];
    [self refreshObjectControls];[self handleCheatReceipt:s2i_touch_cheats_request(NULL)];
    UIAccessibilityPostNotification(UIAccessibilityScreenChangedNotification,self.cheatPanel);
}
- (void)showCheatLoading {
    [self.cheatStack.arrangedSubviews makeObjectsPerformSelector:@selector(removeFromSuperview)];
    UILabel *label=[[UILabel alloc]init];label.text=@"Loading game cheats…";label.textColor=UIColor.whiteColor;label.numberOfLines=0;
    [self.cheatStack addArrangedSubview:label];
}
- (void)closeCheats {
    if(!self.cheatPanel)return;
    if(self.cheatSerial)s2i_touch_cheats_cancel();
    self.cheatSerial=0;self.cheatCatalogRequest=NO;[self.cheatEntry resignFirstResponder];
    [self.cheatPanel removeFromSuperview];self.accessibilityElementsHidden=YES;self.cheatPanel=nil;self.cheatStack=nil;self.cheatScroll=nil;self.cheatEntry=nil;self.cheatHelp=nil;
    UIAccessibilityPostNotification(UIAccessibilityScreenChangedNotification,self);
    [self refreshObjectControls];
}

- (void)recordVelocityForTouch:(UITouch *)touch event:(UIEvent *)event {
    NSArray<UITouch *> *samples=[event coalescedTouchesForTouch:touch];
    if(!samples.count)samples=@[touch];
    for(UITouch *sample in samples){
        CGPoint point=[sample locationInView:self];CFTimeInterval timestamp=sample.timestamp;
        if(self.velocityOriginTime<=0||timestamp<=self.velocityOriginTime||timestamp-self.velocityOriginTime>.12){
            self.velocityOrigin=point;self.velocityOriginTime=timestamp;self.touchVelocity=CGPointZero;
        }else{
            CFTimeInterval dt=timestamp-self.velocityOriginTime;
            if(dt>.001){self.touchVelocity=CGPointMake((point.x-self.velocityOrigin.x)/dt,(point.y-self.velocityOrigin.y)/dt);}
        }
    }
}
- (void)stopFling {
    BOOL cancel=self.flingActive;self.flingActive=NO;
    if(self.flingLink){[self.flingLink invalidate];self.flingLink=nil;}
    self.flingVelocity=CGPointZero;self.flingRemainder=0;self.flingLastTimestamp=0;
    if(cancel)s2i_touch_stop_fling();
}
- (BOOL)startFling {
    if(self.widgetSwipe||!self.scrollOwner||![self originStillValid]||(self.hitKind&9)!=9||(self.hitKind&(4|64))!=0)return NO;
    CGFloat speed=self.flingHorizontal?self.touchVelocity.x:self.touchVelocity.y;
    if(fabs(speed)<50.0)return NO;
    speed=copysign(MIN(fabs(speed),4000.0),speed);
    self.flingVelocity=self.flingHorizontal?CGPointMake(speed,0):CGPointMake(0,speed);
    self.flingRemainder=0;self.flingLastTimestamp=CACurrentMediaTime();self.flingActive=YES;
    self.flingLink=[CADisplayLink displayLinkWithTarget:self selector:@selector(flingTick:)];
    self.flingLink.preferredFramesPerSecond=60;
    [self.flingLink addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
    return YES;
}
- (void)flingTick:(CADisplayLink *)link {
    if(!self.flingActive||![self originStillValid]){[self stopFling];self.validOrigin=NO;return;}
    CFTimeInterval dt=link.timestamp-self.flingLastTimestamp;self.flingLastTimestamp=link.timestamp;
    dt=MAX(0.0,MIN(.05,dt));
    CGFloat velocity=self.flingHorizontal?self.flingVelocity.x:self.flingVelocity.y;
    CGFloat step=(self.hitKind&32)?256.0:120.0;
    self.flingRemainder+=velocity*dt*4.0;
    self.flingRemainder=MAX(-8.0*step,MIN(8.0*step,self.flingRemainder));
    NSInteger amount=(NSInteger)(self.flingRemainder/step);amount=MAX(-2,MIN(2,amount));
    if(amount&&s2i_touch_fling((float)(self.pickedPoint.x/self.bounds.size.width),
       (float)(self.pickedPoint.y/self.bounds.size.height),(float)self.bounds.size.width,
       (float)self.bounds.size.height,(int)amount,self.originContext,self.originSize,
       (unsigned)self.originEpoch,self.scrollOwner))self.flingRemainder-=amount*step;
    velocity*=exp(-5.0*dt);
    self.flingVelocity=self.flingHorizontal?CGPointMake(velocity,0):CGPointMake(0,velocity);
    if(fabs(velocity)<50.0){[self stopFling];self.validOrigin=NO;}
}
- (void)fireLongPress {
    self.longPressTask=nil;
    if(!self.validOrigin||![self originStillValid]||self.moved||self.multi||self.longPressed||self.hitKind==0||self.previewActive)return;
    self.longPressed=YES;
    [self endCameraContact];
    if(self.hitKind&S2TouchMoreButton){[self openCheats];return;}
    if(self.originContext==512u&&self.originTool==3u){
        int fill=s2i_touch_fill_kind();
        if((fill==1||fill==2)&&[self originStillValid]){self.fillArmed=YES;UIAccessibilityPostNotification(UIAccessibilityAnnouncementNotification,@"Fill armed. Release to apply.");return;}
    }
    if((self.hitKind&3)==2&&[self buildBuyContext:self.originContext]&&self.originTool==2)return;
    if((self.hitKind&65)==65 && (self.originContext&(S2TouchBuy|S2TouchBuild))!=0){
        (void)s2i_touch_catalog_info((float)(self.pickedPoint.x/self.bounds.size.width),
            (float)(self.pickedPoint.y/self.bounds.size.height),
            (float)self.bounds.size.width,(float)self.bounds.size.height,
            self.originContext,self.originSize,(unsigned)self.originEpoch);
        return;
    }
    s2i_touch_mouse_warp((float)(self.pickedPoint.x/self.bounds.size.width),
        (float)(self.pickedPoint.y/self.bounds.size.height),
        (float)self.bounds.size.width,(float)self.bounds.size.height);
    if(self.hitKind&S2TouchHoldButton){
        s2i_touch_mouse_button(0,1);self.heldPress=YES;self.heldButton=YES;
    } else if((self.hitKind&3)==1){
        s2i_touch_mouse_button(1,1);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),
            dispatch_get_main_queue(),^{s2i_touch_mouse_button(1,0);});
    } else if((self.hitKind&3)==2){
        s2i_touch_mouse_button(0,1);self.heldPress=YES;self.heldButton=NO;
    }
}
- (void)cancelPendingSecondaryPick {
    uint32_t serial=self.pendingSecondaryPickSerial;
    self.pendingSecondaryPickSerial=0;self.pendingSecondaryPickDeadline=0;
    if(serial)s2i_touch_ui_pick_cancel(serial);
}
- (void)cancelPendingPrimaryPick {
    uint32_t serial=self.pendingPickSerial;
    self.pendingPickSerial=0;self.pendingPickDeadline=0;self.pendingPrimaryEnded=NO;self.pendingSecondaryTouch=nil;
    self.deferredSecondaryBaseline=NO;
    if(serial)s2i_touch_ui_pick_cancel(serial);
    [self cancelPendingSecondaryPick];
}
- (void)finishPrimaryPickWithKind:(int)kind point:(CGPoint)point {
    self.hitKind=kind;self.pickedPoint=point;
    if(kind==0||![self originStillValid]){self.validOrigin=NO;return;}
    if((kind&S2TouchPieDismiss)!=0)return;
    self.widgetSwipe=[self uiSwipeControlsEnabled]&&(kind&(S2TouchSwipeHorizontal|S2TouchSwipeVertical))!=0;
    self.swipeHorizontal=(kind&S2TouchSwipeHorizontal)!=0;
    self.timeSpeed=(NSInteger)((kind>>11)&3u);self.timeSpeedVisible=NO;
    self.timeSwipeIndicator.speed=self.timeSpeed;self.timeSwipeIndicator.progress=self.timeSpeed;
    self.timeSwipeIndicator.hidden=YES;self.seenSwipeFeedback=s2i_touch_swipe_feedback();
    self.scrollOwner=s2i_touch_scroll_owner();
    self.catalogDrag=NO;self.catalogPressStarted=NO;
    if((kind&3)==2&&[self buildBuyContext:self.originContext]&&self.originTool==2)[self updatePreviewAtPoint:self.pickedPoint];
    BOOL panBackground=(kind&S2TouchPanBackground)!=0&&
        [self isNavigationContext:self.originContext tool:self.originTool]&&!(self.originContext&S2TouchCAS);
    if((kind&3)==2&&[self isNavigationContext:self.originContext tool:self.originTool]&&
       !(self.originContext&(S2TouchBlockers|S2TouchCAS|S2TouchTextFocus))){
        self.cameraActive=YES;s2i_touch_camera_contact(1);
    }else if(!panBackground){
        s2i_touch_mouse_warp((float)(self.pickedPoint.x/self.bounds.size.width),(float)(self.pickedPoint.y/self.bounds.size.height),
          (float)self.bounds.size.width,(float)self.bounds.size.height);
    }
    __weak typeof(self) weakSelf=self;
    self.longPressTask=dispatch_block_create(0,^{[weakSelf fireLongPress];});
    CFTimeInterval elapsed=MAX(0.0,CACurrentMediaTime()-self.chordStartTimestamp);
    CFTimeInterval delay=MAX(0.0,0.45-elapsed);
    if((self.hitKind&S2TouchPieItem)==0&&!((self.hitKind&3)==2&&[self buildBuyContext:self.originContext]&&self.originTool==2))
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(delay*NSEC_PER_SEC)),dispatch_get_main_queue(),self.longPressTask);
}
- (void)finishSecondaryPickWithKind:(int)secondKind picked:(BOOL)secondPicked {
    if(![self originStillValid]){[self cancelActiveTouches];return;}
    BOOL firstWorld=(self.hitKind&3)==2,secondWorld=secondPicked&&(secondKind&3)==2;
    BOOL contextAllowsCamera=!(self.originContext&S2TouchBlockers)&&
      (!(self.originContext&S2TouchTextFocus)||(self.originContext&S2TouchCAS));
    BOOL cameraAllowed=contextAllowsCamera&&([self isNavigationContext:self.originContext tool:self.originTool]||
      (((self.originContext&(S2TouchBuy|S2TouchBuild))!=0)&&self.originTool>=2));
    BOOL casUiPan=(self.originContext&S2TouchCAS)!=0&&
        (self.hitKind&3)==1&&secondPicked&&(secondKind&3)==1;
    BOOL objectTwist=self.previewActive&&(self.hitKind&3)==2&&self.originTool==2&&
        (self.moved||self.longPressed)&&[self previewStillValid];
    BOOL uiFirst=(self.hitKind&3)==1&&secondWorld;
    BOOL mixed=(self.originContext&(S2TouchCAS|S2TouchTextFocus))==0&&
      (((self.hitKind&3)==1&&secondWorld)||(firstWorld&&secondPicked&&(secondKind&3)==1));
    self.uiPanActive=casUiPan;self.objectTwistActive=objectTwist;
    self.pairGestureActive=!casUiPan&&!objectTwist&&cameraAllowed&&((firstWorld&&secondWorld)||mixed);
    if(self.pairGestureActive&&uiFirst&&[self isNavigationContext:self.originContext tool:self.originTool]){
        CGPoint b=[self.secondary locationInView:self];
        s2i_touch_mouse_move((float)(b.x/self.bounds.size.width),(float)(b.y/self.bounds.size.height),
            (float)self.bounds.size.width,(float)self.bounds.size.height);
    }
    if(self.pairGestureActive&&!self.cameraActive&&
       !(self.originContext&(S2TouchCAS|S2TouchTextFocus|S2TouchBlockers))){
        self.cameraActive=YES;s2i_touch_camera_contact(1);
    }
}
- (void)scheduleSecondaryPickPoll {
    uint32_t serial=self.pendingSecondaryPickSerial;
    if(!serial)return;
    __weak typeof(self) weakSelf=self;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(16*NSEC_PER_MSEC)),dispatch_get_main_queue(),^{
        S2TouchOverlay *strongSelf=weakSelf;
        if(!strongSelf||strongSelf.pendingSecondaryPickSerial!=serial||!strongSelf.secondary)return;
        int kind=0;float px=0,py=0;
        int status=s2i_touch_ui_pick_poll(serial,(float)strongSelf.bounds.size.width,
            (float)strongSelf.bounds.size.height,&kind,&px,&py);
        if(status==0&&CACurrentMediaTime()<strongSelf.pendingSecondaryPickDeadline){
            [strongSelf scheduleSecondaryPickPoll];return;
        }
        strongSelf.pendingSecondaryPickSerial=0;strongSelf.pendingSecondaryPickDeadline=0;
        if(status!=1||![strongSelf originStillValid]){
            strongSelf.secondary=nil;strongSelf.multi=NO;strongSelf.pairGestureActive=NO;
            if(strongSelf.primary)strongSelf.lastPoint=[strongSelf.primary locationInView:strongSelf];
            if(![strongSelf originStillValid]){[strongSelf cancelActiveTouches];return;}
            return;
        }
        [strongSelf finishSecondaryPickWithKind:kind picked:YES];
        if(strongSelf.primary&&strongSelf.secondary){
            [strongSelf touchesMoved:[NSSet setWithObjects:strongSelf.primary,strongSelf.secondary,nil] withEvent:nil];
        }
    });
}
- (void)schedulePrimaryPickPoll {
    uint32_t serial=self.pendingPickSerial;
    if(!serial)return;
    __weak typeof(self) weakSelf=self;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(16*NSEC_PER_MSEC)),dispatch_get_main_queue(),^{
        S2TouchOverlay *strongSelf=weakSelf;
        if(!strongSelf||strongSelf.pendingPickSerial!=serial||!strongSelf.primary)return;
        int kind=0;float px=0,py=0;
        int status=s2i_touch_ui_pick_poll(serial,(float)strongSelf.bounds.size.width,(float)strongSelf.bounds.size.height,&kind,&px,&py);
        if(status==0&&CACurrentMediaTime()<strongSelf.pendingPickDeadline){
            [strongSelf schedulePrimaryPickPoll];return;
        }
        if(status!=1||![strongSelf originStillValid]){
            [strongSelf cancelPendingPrimaryPick];
            strongSelf.validOrigin=NO;strongSelf.primary=nil;strongSelf.secondary=nil;
            return;
        }
        BOOL ended=strongSelf.pendingPrimaryEnded;
        UITouch *secondary=strongSelf.pendingSecondaryTouch;
        strongSelf.pendingPickSerial=0;strongSelf.pendingPickDeadline=0;
        strongSelf.pendingPrimaryEnded=NO;strongSelf.pendingSecondaryTouch=nil;
        [strongSelf finishPrimaryPickWithKind:kind
            point:CGPointMake(px*strongSelf.bounds.size.width,py*strongSelf.bounds.size.height)];
        if(!strongSelf.validOrigin)return;
        if(secondary&&!ended){
            [strongSelf touchesBegan:[NSSet setWithObject:secondary] withEvent:nil];
        }
        BOOL moved=hypot([strongSelf.primary locationInView:strongSelf].x-strongSelf.downPoint.x,
                         [strongSelf.primary locationInView:strongSelf].y-strongSelf.downPoint.y)>8.0;
        if(moved&&strongSelf.primary){
            [strongSelf touchesMoved:[NSSet setWithObject:strongSelf.primary] withEvent:nil];
        }
        if(ended){
            (void)[strongSelf finishTap];[strongSelf endCameraContact];
            strongSelf.primary=nil;strongSelf.secondary=nil;strongSelf.validOrigin=NO;
            strongSelf.multi=strongSelf.pairGestureActive=strongSelf.singleCameraContinuation=NO;
            strongSelf.widgetSwipe=NO;strongSelf.chordPossible=NO;
        }
    });
}
- (void)cancelActiveTouches {
    [self cancelPendingPrimaryPick];
    [self closeCheats];
    if(self.textEditPanel)[self closeNativeTextEditCancel:YES];
    if(self.settingsPanel)[self closeTouchSettings];
    if(self.toolMenuPanel)[self closeToolMenu];
    [self.targetMenu removeFromSuperview];self.targetMenu=nil;
    [self cancelGestureState];self.longPressed=NO;self.catalogPressStarted=NO;
}
- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    if (!self.primary && touches.count) (void)s2i_touch_neighborhood_input("touch");
    (void)event;if(self.cheatPanel||self.toolMenuPanel||self.settingsPanel||self.textEditPanel)return;
    if(!self.primary){
        [self stopFling];self.scrollOwner=0;self.velocityOriginTime=0;self.touchVelocity=CGPointZero;
        self.widgetSwipe=self.chooserPaged=NO;self.swipeRemainder=0;
        UITouch *t=touches.anyObject;if(!t)return;
        /* Android syncToolToken runs before a new pointer becomes active; preserve a Hand pickup
           anchor when the native tool changes from token 1 to Object Preview token 2. */
        [self syncToolToken:s2i_touch_tool_token()];self.primary=t;
        CGPoint p=[t locationInView:self];self.downPoint=self.lastPoint=p;
        self.chordStartTimestamp=t.timestamp;self.chordPossible=YES;self.floorSwipeActive=self.floorSwipeDone=NO;
        self.moved=self.multi=self.longPressed=self.heldPress=NO;self.accumulatedScroll=0;
        self.uiPanActive=self.objectTwistActive=self.sliderCapture=self.heldWorldCapture=NO;
        self.pairScrollRemainder=self.objectTurnRemainder=0;[self cancelLongPress];
        self.originContext=s2i_touch_context();self.originTool=s2i_touch_tool_token();
        self.originSize=s2i_touch_game_size();self.originEpoch=s2i_touch_layout_epoch();
        self.originViewSize=self.bounds.size;
        self.validOrigin=self.originSize!=0;
        int kind=0;float px=0,py=0;uint32_t serial=0;
        CGFloat d=48.0/MAX(self.bounds.size.width,1.0);
        int started=s2i_touch_ui_pick_start((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
            (float)d,(float)self.bounds.size.width,(float)self.bounds.size.height,&serial,&kind,&px,&py);
        if(started==1){
            [self finishPrimaryPickWithKind:kind point:CGPointMake(px*self.bounds.size.width,py*self.bounds.size.height)];
        }else if(started==0&&serial){
            self.pendingPickSerial=serial;self.pendingPickDeadline=CACurrentMediaTime()+2.0;
            self.pendingPrimaryEnded=NO;[self schedulePrimaryPickPoll];
        }else{
            self.hitKind=0;self.validOrigin=NO;
        }
    }else if(!self.secondary&&self.pendingPickSerial){
        self.pendingSecondaryTouch=touches.anyObject;
        if(self.pendingSecondaryTouch){
            self.deferredSecondaryStart=[self.pendingSecondaryTouch locationInView:self];
            self.deferredPrimaryStart=[self.primary locationInView:self];
            self.deferredSecondaryBaseline=YES;
        }
        return;
    }else if(!self.secondary){
        UITouch *t=touches.anyObject;if(!t||![self originStillValid]){[self cancelActiveTouches];return;}
        [self cancelLongPress];if(self.fillArmed){self.fillArmed=NO;self.longPressed=YES;UIAccessibilityPostNotification(UIAccessibilityAnnouncementNotification,@"Fill cancelled.");}if(self.heldPress){
            if(self.heldWorldCapture){
                s2i_touch_key(0x1Bu,1);
                dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{s2i_touch_key(0x1Bu,0);});
            }
            s2i_touch_mouse_button(0,0);self.heldPress=self.heldButton=self.heldWorldCapture=NO;
        }
        self.widgetSwipe=NO;self.swipeRemainder=0;self.secondary=t;self.multi=YES;self.moved=YES;
        CGPoint a,b;
        if(self.deferredSecondaryBaseline){
            a=self.deferredPrimaryStart;b=self.deferredSecondaryStart;self.deferredSecondaryBaseline=NO;
        }else{
            a=[self.primary locationInView:self];b=[t locationInView:self];
        }
        self.secondaryChordStart=b;self.pairCenter=CGPointMake((a.x+b.x)*.5,(a.y+b.y)*.5);
        CGFloat dx=b.x-a.x,dy=b.y-a.y;
        self.pairDistance=MAX(hypot(dx,dy),1.0);self.pairAngle=atan2(dy,dx);
        self.pairScrollRemainder=self.objectTurnRemainder=0;
        int kind=0;float px=0,py=0;uint32_t serial=0;
        CGFloat pickDiameter=48.0/MAX(self.bounds.size.width,1.0);
        int started=s2i_touch_ui_pick_start((float)(b.x/self.bounds.size.width),(float)(b.y/self.bounds.size.height),
            (float)pickDiameter,(float)self.bounds.size.width,(float)self.bounds.size.height,&serial,&kind,&px,&py);
        if(started==1){
            [self finishSecondaryPickWithKind:kind picked:YES];
        }else if(started==0&&serial){
            self.pendingSecondaryPickSerial=serial;self.pendingSecondaryPickDeadline=CACurrentMediaTime()+2.0;
            [self scheduleSecondaryPickPoll];
        }else{
            [self finishSecondaryPickWithKind:0 picked:NO];
        }
    }else if(!self.tertiary){
        UITouch *third=touches.anyObject;
        if([self tryStartFloorSwipeWithTouch:third])return;
        [self cancelActiveTouches];return;
    }else [self cancelActiveTouches];
}
- (void)touchesMoved:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    if(self.pendingPickSerial){if(self.primary&&[touches containsObject:self.primary])[self recordVelocityForTouch:self.primary event:event];return;}
    if(self.pendingSecondaryPickSerial){if(self.primary&&[touches containsObject:self.primary])[self recordVelocityForTouch:self.primary event:event];return;}
    BOOL originOK=[self originStillValid];
    if(!originOK&&self.catalogDrag){
        originOK=self.bounds.size.width>0&&self.bounds.size.height>0&&
          s2i_touch_context()==self.originContext&&s2i_touch_game_size()==self.originSize&&
          s2i_touch_layout_epoch()==self.originEpoch;
        if(originOK&&s2i_touch_tool_token()==2)self.originTool=2;
    }
    if(!originOK){[self cancelActiveTouches];return;}
    if(self.floorSwipeActive){
        if(!self.primary||!self.secondary||!self.tertiary||!originOK){[self cancelActiveTouches];return;}
        if(!self.floorSwipeDone){
            UITouch *touches3[]={self.primary,self.secondary,self.tertiary};
            CGPoint starts[]={self.downPoint,self.secondaryChordStart,self.tertiaryChordStart};
            int direction=0;
            for(unsigned i=0;i<3;i++){
                CGPoint p=[touches3[i] locationInView:self];CGFloat dx=p.x-starts[i].x,dy=p.y-starts[i].y;
                if(fabs(dy)<48.0||fabs(dx)>fabs(dy)*.5) return;
                int next=dy<0?-1:1;if(direction&&direction!=next)return;direction=next;
            }
            [self sendControllerKey:direction<0?0x21u:0x22u];self.floorSwipeDone=YES;
        }
        return;
    }
    [self updateChordEligibility];
    if(self.secondary){
        CGPoint a=[self.primary locationInView:self],b=[self.secondary locationInView:self];
        CGFloat dx=b.x-a.x,dy=b.y-a.y,dist=MAX(hypot(dx,dy),1.0),angle=atan2(dy,dx);
        CGFloat turn=angle-self.pairAngle;if(turn>M_PI)turn-=2*M_PI;if(turn< -M_PI)turn+=2*M_PI;
        CGFloat zoom=self.pairDistance>0?(CGFloat)log(dist/self.pairDistance):0;
        CGPoint center=CGPointMake((a.x+b.x)*.5,(a.y+b.y)*.5);
        if(self.objectTwistActive){
            self.objectTurnRemainder+=turn;
            if(fabs(self.objectTurnRemainder)>M_PI_4&&[self previewStillValid]&&self.pendingCommandSerial==0){
                [self changeObjectRotationDirection:self.objectTurnRemainder>0?1:-1];
                self.objectTurnRemainder=0;
            }
        }else if(self.uiPanActive){
            CGFloat normalized=(center.y-self.pairCenter.y)/MAX(self.bounds.size.height,1.0);
            if(fabs(normalized)>0.0001)s2i_touch_pan_cas((float)MAX(-1.0,MIN(1.0,normalized)));
        }else if(self.pairGestureActive){
            if((self.originContext&S2TouchCAS)!=0){
                CGFloat step=(CGFloat)log(1.15);
                self.pairScrollRemainder+=zoom*3.0;
                self.pairScrollRemainder=MAX(-8.0*step,MIN(8.0*step,self.pairScrollRemainder));
                while(fabs(self.pairScrollRemainder)>=step){
                    s2i_touch_mouse_wheel(self.pairScrollRemainder>0?120:-120);
                    self.pairScrollRemainder+=self.pairScrollRemainder>0?-step:step;
                }
            }else if((self.originContext&(S2TouchCAS|S2TouchTextFocus))==0){
                CGFloat pitch=0.0;
                CGFloat spread=(dist*sin(angle)-self.pairDistance*sin(self.pairAngle))*.5;
                CGFloat vertical=center.y-self.pairCenter.y;
                CGFloat vx=center.x-self.pairCenter.x;
                if((vertical-spread)*(vertical+spread)>0&&fabs(vertical)>fabs(vx))
                    pitch=MAX(-M_PI_2,MIN(M_PI_2,vertical/MAX(self.bounds.size.height,1.0)*M_PI));
                s2i_touch_camera(0,0,(float)turn,(float)MAX(-1.0,MIN(1.0,zoom)),(float)pitch);
            }
        }else return;
        self.pairCenter=center;self.pairDistance=dist;self.pairAngle=angle;return;
    }
    if(!self.primary||![touches containsObject:self.primary])return;
    [self recordVelocityForTouch:self.primary event:event];
    CGPoint p=[self.primary locationInView:self];CGFloat dx=p.x-self.lastPoint.x,dy=p.y-self.lastPoint.y;
    BOOL wasMoved=self.moved;
    if(hypot(p.x-self.downPoint.x,p.y-self.downPoint.y)>8.0){
        self.moved=YES;[self cancelLongPress];
        if(!wasMoved)self.flingHorizontal=fabs(p.x-self.downPoint.x)>fabs(p.y-self.downPoint.y);
        if(!wasMoved&&(self.hitKind&S2TouchPanBackground)!=0&&
           [self isNavigationContext:self.originContext tool:self.originTool]&&!(self.originContext&S2TouchCAS)){
            self.hitKind=(self.hitKind&~3)|2;
            self.cameraActive=YES;s2i_touch_camera_contact(1);
        }
        if(!wasMoved&&!self.widgetSwipe&&(self.hitKind&3)==1&&(self.hitKind&4)!=0){
            CGPoint start=self.downPoint;
            unsigned dragStep=(unsigned)self.hitKind>>18;
            if(dragStep){
                uint32_t gw=(uint32_t)self.originSize,gh=(uint32_t)(self.originSize>>32);
                CGFloat scale=MIN(self.bounds.size.width/MAX((CGFloat)gw,1.0),self.bounds.size.height/MAX((CGFloat)gh,1.0));
                start.x+=dragStep*scale;
            }
            s2i_touch_mouse_move((float)(start.x/self.bounds.size.width),(float)(start.y/self.bounds.size.height),
                (float)self.bounds.size.width,(float)self.bounds.size.height);
            s2i_touch_mouse_button(0,1);self.heldPress=YES;self.sliderCapture=YES;
        }else if(!wasMoved&&!self.widgetSwipe&&
            (((self.originContext&S2TouchCAS)!=0)||((self.originTool>=3&&self.originTool!=6)&&
              ((self.hitKind&3)==2)&&![self townLotGesture]))){
            if(![self originStillValid]){[self cancelActiveTouches];return;}
            CGPoint start=self.downPoint;
            unsigned dragStep=(unsigned)self.hitKind>>18;
            if(dragStep){
                uint32_t gw=(uint32_t)self.originSize,gh=(uint32_t)(self.originSize>>32);
                CGFloat scale=MIN(self.bounds.size.width/MAX((CGFloat)gw,1.0),self.bounds.size.height/MAX((CGFloat)gh,1.0));
                start.x+=dragStep*scale;
            }
            s2i_touch_mouse_move((float)(start.x/self.bounds.size.width),(float)(start.y/self.bounds.size.height),
                (float)self.bounds.size.width,(float)self.bounds.size.height);
            s2i_touch_mouse_button(0,1);self.heldPress=YES;
            self.heldWorldCapture=(self.hitKind&3)==2&&(self.originContext&S2TouchCAS)==0;
        }
    }
    if(!self.moved){self.lastPoint=p;return;}
    BOOL catalogOrigin=(self.hitKind&65)==65&&[self buildBuyContext:self.originContext];
    int nextKind=0;float nx=0,ny=0;BOOL nextPicked=NO;
    if(catalogOrigin&&(self.catalogDrag||p.y>=self.downPoint.y-8.0))
        nextPicked=s2i_touch_ui_pick((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
            (float)(48.0/MAX(self.bounds.size.width,1.0)),(float)self.bounds.size.width,(float)self.bounds.size.height,
            &nextKind,&nx,&ny);
    if(catalogOrigin&&(self.catalogDrag||p.y<self.downPoint.y-8.0||(nextPicked&&(nextKind&3)==2))) {
        if(!nextPicked)nextPicked=s2i_touch_ui_pick((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
            (float)(48.0/MAX(self.bounds.size.width,1.0)),(float)self.bounds.size.width,(float)self.bounds.size.height,
            &nextKind,&nx,&ny);
        if(!self.catalogDrag){[self startCatalogClickAt:self.downPoint];self.catalogDrag=YES;}
        uint64_t currentTool=s2i_touch_tool_token();
        if(nextPicked&&(nextKind&3)==2&&[self buildBuyContext:s2i_touch_context()]&&currentTool==2){
            self.originContext=s2i_touch_context();self.originTool=currentTool;
            self.originSize=s2i_touch_game_size();self.originEpoch=s2i_touch_layout_epoch();
            self.validOrigin=self.originSize!=0;self.hitKind=2;
            [self updatePreviewAtPoint:CGPointMake(nx*self.bounds.size.width,ny*self.bounds.size.height)];
        }
        self.lastPoint=p;return;
    }
    if(self.widgetSwipe){
        CGFloat delta=self.swipeHorizontal?dx:dy;
        CGFloat step=self.swipeHorizontal?64.0:40.0;
        self.swipeRemainder+=delta;
        self.swipeRemainder=MAX(-8.0*step,MIN(8.0*step,self.swipeRemainder));
        NSInteger steps=(NSInteger)copysign((NSInteger)(fabs(self.swipeRemainder)/step+0.5),self.swipeRemainder);
        steps=MAX(-8,MIN(8,steps));
        self.timeSpeedVisible=self.swipeHorizontal&&(self.hitKind&S2TouchSwipeTimeState)!=0;
        self.timeSwipeIndicator.hidden=!self.timeSpeedVisible;
        if(self.timeSpeedVisible){
            self.timeSwipeIndicator.speed=self.timeSpeed;
            self.timeSwipeIndicator.progress=MAX(0.0,MIN(3.0,self.timeSpeed+self.swipeRemainder/64.0));
            [self.timeSwipeIndicator setNeedsDisplay];
        }
        if(steps&&!self.chooserPaged&&[self originStillValid]&&s2i_touch_scroll((float)(self.downPoint.x/self.bounds.size.width),
            (float)(self.downPoint.y/self.bounds.size.height),(float)self.bounds.size.width,
            (float)self.bounds.size.height,(int)steps,self.originContext,self.originSize,(unsigned)self.originEpoch)){
            self.chooserPaged=self.originContext==S2TouchChooser;
            self.swipeRemainder-=steps*step;
            if(self.timeSpeedVisible){self.timeSpeed=MAX(0,MIN(3,self.timeSpeed+(NSInteger)steps));self.timeSwipeIndicator.speed=self.timeSpeed;}
            [self startSwipeFeedbackPolling];
        }
        self.lastPoint=p;return;
    }
    if(self.heldPress){s2i_touch_mouse_move((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height);}
    else if([self buildBuyContext:self.originContext]&&self.originTool==2&&(self.hitKind&3)==2){
        [self updatePreviewAtPoint:p];
    }
    else if([self townLotGesture]&&(self.hitKind&3)==2){
        s2i_touch_mouse_move((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
            (float)self.bounds.size.width,(float)self.bounds.size.height);
    }
    else if(self.originTool==6&&(self.hitKind&3)==2){
        self.validOrigin=NO;self.multi=YES;
    }
    else if(self.singleCameraContinuation||((self.hitKind&3)==2&&[self isNavigationContext:self.originContext tool:self.originTool])){
        s2i_touch_pan((float)(self.lastPoint.x/self.bounds.size.width),(float)(self.lastPoint.y/self.bounds.size.height),
          (float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height));
    }else if((self.hitKind&9)==9){
        CGFloat step=(self.hitKind&32)?256.0:120.0;
        self.accumulatedScroll+=(self.flingHorizontal?dx:dy)*4.0;
        self.accumulatedScroll=MAX(-8.0*step,MIN(8.0*step,self.accumulatedScroll));
        NSInteger steps=(NSInteger)(self.accumulatedScroll/step);steps=MAX(-8,MIN(8,steps));
        if(steps){
            BOOL accepted=NO;
            if(self.hitKind&32)accepted=s2i_touch_scroll((float)(self.pickedPoint.x/self.bounds.size.width),
                (float)(self.pickedPoint.y/self.bounds.size.height),(float)self.bounds.size.width,
                (float)self.bounds.size.height,(int)steps,self.originContext,self.originSize,(unsigned)self.originEpoch);
            else{
                s2i_touch_mouse_move((float)(self.pickedPoint.x/self.bounds.size.width),
                    (float)(self.pickedPoint.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height);
                for(NSInteger n=0;n<labs(steps);n++)s2i_touch_mouse_wheel(steps>0?120:-120);
                accepted=YES;
            }
            if(accepted)self.accumulatedScroll-=steps*step;
        }
    }else{
        s2i_touch_mouse_move((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
          (float)self.bounds.size.width,(float)self.bounds.size.height);
    }
    self.lastPoint=p;
}
- (BOOL)stableOriginForPickup {
    CGSize size=self.bounds.size;
    return !self.hidden&&self.window!=nil&&self.originSize!=0&&
        fabs(size.width-self.originViewSize.width)<0.5&&fabs(size.height-self.originViewSize.height)<0.5&&
        !self.cheatPanel&&!self.toolMenuPanel&&!self.settingsPanel&&!self.textEditPanel&&!self.targetMenu&&
        s2i_touch_context()==self.originContext&&s2i_touch_game_size()==self.originSize&&
        s2i_touch_layout_epoch()==self.originEpoch;
}
- (void)syncToolToken:(uint64_t)value {
    uint32_t oldToken=(uint32_t)self.originTool,newToken=(uint32_t)value;
    BOOL pickup=oldToken==1u&&newToken==2u&&(self.hitKind&3)==2&&
        (self.originContext==S2TouchBuy||self.originContext==S2TouchBuild)&&
        self.pickupAnchorValid&&!self.primary&&!self.secondary&&!self.heldPress&&
        !self.cameraActive&&!self.singleCameraContinuation&&[self stableOriginForPickup];
    if(self.previewActive&&self.previewTool!=value)self.previewActive=NO;
    if(pickup){
        self.originTool=value;
        [self updatePreviewAtPoint:self.pickupAnchorPoint];
    }
    if(oldToken!=newToken)self.pickupAnchorValid=NO;
    self.originTool=value;
}
- (BOOL)worldTapAllowed {
    if((self.hitKind&3)!=2)return NO;
    uint32_t tool=(uint32_t)self.originTool;
    if(self.originContext==S2TouchLive)return tool<=1u;
    return (self.originContext==S2TouchBuy||self.originContext==S2TouchBuild)&&
        (tool==1u||tool==5u);
}
- (void)activateWorldTarget:(S2ITouchWorldTarget)target delayed:(BOOL)delayed {
    if(![self originStillValid]||!s2i_touch_world_confirm(target.x,target.y,target.key)||![self originStillValid])return;
    CGFloat gw=(CGFloat)(uint32_t)self.originSize,gh=(CGFloat)(uint32_t)(self.originSize>>32);
    if(gw<=0||gh<=0)return;
    CGFloat scale=MIN(self.bounds.size.width/gw,self.bounds.size.height/gh);
    CGFloat ox=(self.bounds.size.width-gw*scale)*.5,oy=(self.bounds.size.height-gh*scale)*.5;
    float x=(float)((ox+target.x*scale)/self.bounds.size.width);
    float y=(float)((oy+target.y*scale)/self.bounds.size.height);
    unsigned context=self.originContext,epoch=(unsigned)self.originEpoch;
    uint64_t size=self.originSize,tool=self.originTool;
    BOOL shifted=context==S2TouchLive&&self.testingCheatsEnabled&&s2i_touch_testing_cheats()!=0;
    CGPoint pickupAnchor=CGPointMake(ox+target.x*scale,oy+target.y*scale);
    dispatch_block_t press=^{
        if(s2i_touch_context()!=context||s2i_touch_game_size()!=size||s2i_touch_layout_epoch()!=epoch)return;
        if((context==S2TouchBuy||context==S2TouchBuild)&&(uint32_t)tool==1u){
            self.pickupAnchorPoint=pickupAnchor;self.pickupAnchorValid=YES;
        }
        s2i_touch_mouse_move(x,y,(float)self.bounds.size.width,(float)self.bounds.size.height);
        if(shifted)s2i_touch_key(0xA0u,1);
        s2i_touch_mouse_button(0,1);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
            if(shifted)s2i_touch_key(0xA0u,0);
            s2i_touch_mouse_button(0,0);
        });
    };
    if(delayed)dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.05*NSEC_PER_SEC)),dispatch_get_main_queue(),press);
    else press();
}
- (BOOL)tryWorldTargetTap {
    if(![self worldTapAllowed])return NO;
    S2ITouchWorldTarget *targets=calloc(S2I_WORLD_TARGET_LIMIT,sizeof(*targets));
    if(!targets)return NO;
    int count=s2i_touch_world_targets((float)(self.downPoint.x/self.bounds.size.width),
        (float)(self.downPoint.y/self.bounds.size.height),(int)[self targetRadiusValue],
        (float)self.bounds.size.width,(float)self.bounds.size.height,
        targets,S2I_WORLD_TARGET_LIMIT);
    if(count<=0){free(targets);return NO;}
    if(![self originStillValid]){free(targets);return YES;}
    if(count==1){S2ITouchWorldTarget target=targets[0];free(targets);[self activateWorldTarget:target delayed:YES];return YES;}
    S2WorldTargetMenu *menu=[[S2WorldTargetMenu alloc]initWithFrame:self.bounds targets:targets
        count:(NSUInteger)count gameSize:self.originSize selection:^(S2ITouchWorldTarget target){
            self.targetMenu=nil;
            if([self originStillValid])[self activateWorldTarget:target delayed:NO];
        }];
    menu.cancelled=^{self.targetMenu=nil;self.validOrigin=NO;};
    free(targets);
    if(menu){self.targetMenu=menu;[self addSubview:menu];return YES;}
    return NO;
}
- (void)tapNativeTextFieldAtPoint:(CGPoint)point {
    unsigned context=self.originContext,epoch=self.originEpoch;uint64_t size=self.originSize;
    float x=(float)(point.x/self.bounds.size.width),y=(float)(point.y/self.bounds.size.height);
    CGFloat width=self.bounds.size.width,height=self.bounds.size.height;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.05*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
        if((s2i_touch_context()&~S2TouchTextFocus)!=(context&~S2TouchTextFocus)||
           s2i_touch_game_size()!=size||s2i_touch_layout_epoch()!=epoch)return;
        s2i_touch_mouse_move(x,y,(float)width,(float)height);s2i_touch_mouse_button(0,1);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
            s2i_touch_mouse_button(0,0);
            if((s2i_touch_context()&~S2TouchTextFocus)==(context&~S2TouchTextFocus)&&
               s2i_touch_game_size()==size&&s2i_touch_layout_epoch()==epoch)
                [self startNativeTextEditAtPoint:point];
        });
    });
}
- (BOOL)sloppyButtonAtPoint:(CGPoint)point {
    return (self.hitKind&S2TouchHoldButton)!=0&&
        (self.hitKind&(4u|8u|16u|S2TouchSwipeHorizontal|S2TouchSwipeVertical))==0&&
        hypot(point.x-self.downPoint.x,point.y-self.downPoint.y)<=24.0;
}
- (BOOL)finishTap {
    CGPoint endPoint=self.primary?[self.primary locationInView:self]:self.lastPoint;
    BOOL sloppyButton=[self sloppyButtonAtPoint:endPoint];
    if(!self.validOrigin||![self originStillValid]||(self.moved&&!sloppyButton)||self.multi||self.longPressed||self.hitKind==0)return NO;
    [self endCameraContact];
    if((self.hitKind&16u)!=0){[self tapNativeTextFieldAtPoint:self.pickedPoint];return YES;}
    /* World-target selection owns its delayed mouse-up (Android uses 90 ms).
     * Tell touchesEnded not to release that press synchronously. */
    if([self tryWorldTargetTap])return YES;
    CGPoint point=self.pickedPoint;unsigned context=self.originContext,epoch=(unsigned)self.originEpoch;uint64_t size=self.originSize;
    float x=(float)(point.x/self.bounds.size.width),y=(float)(point.y/self.bounds.size.height);
    CGFloat width=self.bounds.size.width,height=self.bounds.size.height;
    BOOL shifted=[self worldTapAllowed]&&context==S2TouchLive&&
        self.testingCheatsEnabled&&s2i_touch_testing_cheats()!=0;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.05*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
        if(s2i_touch_context()!=context||s2i_touch_game_size()!=size||s2i_touch_layout_epoch()!=epoch)return;
        s2i_touch_mouse_move(x,y,(float)width,(float)height);
        if(shifted)s2i_touch_key(0xA0u,1);
        s2i_touch_mouse_button(0,1);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
            if(shifted)s2i_touch_key(0xA0u,0);
            s2i_touch_mouse_button(0,0);
        });
    });
    return YES;
}
- (void)touchesEnded:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    (void)event;
    if(self.pendingPickSerial&&self.primary&&[touches containsObject:self.primary]){[self recordVelocityForTouch:self.primary event:event];self.pendingPrimaryEnded=YES;return;}
    if(self.pendingPickSerial&&self.pendingSecondaryTouch&&[touches containsObject:self.pendingSecondaryTouch]){
        self.pendingSecondaryTouch=nil;self.deferredSecondaryBaseline=NO;return;
    }
    if(self.pendingSecondaryPickSerial&&self.secondary&&[touches containsObject:self.primary]){
        [self cancelActiveTouches];return;
    }
    if(self.pendingSecondaryPickSerial&&self.secondary&&[touches containsObject:self.secondary]){
        [self cancelPendingSecondaryPick];self.secondary=nil;self.multi=NO;self.pairGestureActive=self.uiPanActive=self.objectTwistActive=NO;
        if(self.primary){self.lastPoint=[self.primary locationInView:self];}
        return;
    }
    if(self.floorSwipeActive&&([touches containsObject:self.primary]||[touches containsObject:self.secondary]||[touches containsObject:self.tertiary])){
        self.primary=nil;self.secondary=nil;self.tertiary=nil;self.floorSwipeActive=NO;self.floorSwipeDone=YES;
        self.validOrigin=NO;self.multi=YES;self.widgetSwipe=NO;self.timeSpeedVisible=NO;self.timeSwipeIndicator.hidden=YES;return;
    }
    BOOL primaryEnded=self.primary&&[touches containsObject:self.primary];
    BOOL secondaryEnded=self.secondary&&[touches containsObject:self.secondary];
    if(primaryEnded&&secondaryEnded){
        self.chordPossible=NO;
        [self cancelLongPress];if(self.catalogDrag&&[self buildBuyContext:s2i_touch_context()]&&s2i_touch_tool_token()==2){self.originContext=s2i_touch_context();self.originTool=s2i_touch_tool_token();self.originSize=s2i_touch_game_size();self.originEpoch=s2i_touch_layout_epoch();self.validOrigin=self.originSize!=0;[self updatePreviewAtPoint:[self.primary locationInView:self]];}BOOL worldTargetTap=[self finishTap];[self endCameraContact];if(self.heldPress&&self.heldButton&&!self.moved)s2i_touch_mouse_warp((float)(self.downPoint.x/self.bounds.size.width),(float)(self.downPoint.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height);if(!worldTargetTap)s2i_touch_mouse_button(0,0);
         self.heldPress=self.heldButton=self.heldWorldCapture=self.sliderCapture=NO;
        self.primary=nil;self.secondary=nil;self.validOrigin=NO;
         self.multi=self.pairGestureActive=self.singleCameraContinuation=self.uiPanActive=self.objectTwistActive=NO;
         self.widgetSwipe=NO;return;
    }
    if(primaryEnded&&self.secondary&&!secondaryEnded){
        self.chordPossible=NO;
        self.singleCameraContinuation=self.pairGestureActive&&!self.uiPanActive&&!self.objectTwistActive;
         self.pairGestureActive=self.uiPanActive=self.objectTwistActive=NO;
        self.primary=self.secondary;self.secondary=nil;
        self.downPoint=self.lastPoint=[self.primary locationInView:self];
        self.moved=YES;self.multi=YES;
        return;
    }
    if(secondaryEnded){
        self.chordPossible=NO;
        self.singleCameraContinuation=self.pairGestureActive&&!self.uiPanActive&&!self.objectTwistActive;
         self.pairGestureActive=self.uiPanActive=self.objectTwistActive=NO;
        self.secondary=nil;
        if(self.primary){self.lastPoint=[self.primary locationInView:self];return;}
    }
    if(primaryEnded){
        [self recordVelocityForTouch:self.primary event:event];
        [self cancelLongPress];
        if(self.fillArmed){
            self.fillArmed=NO;
            if(!self.multi&&[self originStillValid]){
                uint64_t receipt=s2i_touch_fill_room((float)(self.downPoint.x/self.bounds.size.width),
                    (float)(self.downPoint.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height,self.originTool,self.originContext,
                    self.originSize,(unsigned)self.originEpoch);
                [self sendObjectCommand:receipt kind:2];
            }
            self.longPressed=YES;
        }
        BOOL worldTargetTap=[self finishTap];[self endCameraContact];
        BOOL hadHeldPress=self.heldPress;
        if(hadHeldPress&&self.heldButton&&!self.moved)
            s2i_touch_mouse_warp((float)(self.downPoint.x/self.bounds.size.width),(float)(self.downPoint.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height);
        if(!worldTargetTap)s2i_touch_mouse_button(0,0);self.heldPress=self.heldButton=NO;
        BOOL startedFling=NO;
        if(self.moved&&!self.multi&&!hadHeldPress&&!self.widgetSwipe&&(self.hitKind&9)==9&&(self.hitKind&(4|64))==0)
            startedFling=[self startFling];
        self.primary=nil;if(!self.targetMenu&&!startedFling)self.validOrigin=NO;self.multi=self.pairGestureActive=self.singleCameraContinuation=NO;self.widgetSwipe=NO;self.chordPossible=NO;self.timeSpeedVisible=NO;self.timeSwipeIndicator.hidden=YES;self.catalogDrag=self.catalogPressStarted=NO;self.pickupAnchorValid=NO;[self refreshObjectControls];[self scheduleObjectControlRefresh:4];
    }
}
- (void)touchesCancelled:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {(void)touches;(void)event;[self cancelActiveTouches];}
- (void)drawRect:(CGRect)rect {
    [super drawRect:rect];
    if(self.targetRadiusSlider.hidden||self.hidden)return;
    uint64_t gameSize=s2i_touch_game_size();
    CGFloat gameWidth=(CGFloat)(uint32_t)gameSize;
    CGFloat gameHeight=(CGFloat)(uint32_t)(gameSize>>32);
    if(gameWidth<=0||gameHeight<=0||self.bounds.size.width<=0||self.bounds.size.height<=0)return;
    CGFloat scale=MIN(self.bounds.size.width/gameWidth,self.bounds.size.height/gameHeight);
    CGFloat radius=[self targetRadiusValue]*scale;
    if(radius<=0)return;
    CGContextRef ctx=UIGraphicsGetCurrentContext();if(!ctx)return;
    CGPoint center=CGPointMake(CGRectGetMidX(self.bounds),CGRectGetMidY(self.bounds));
    CGContextSaveGState(ctx);
    CGFloat stroke=MIN(4.0,radius*.85);
    CGContextSetLineWidth(ctx,stroke);
    CGContextSetStrokeColorWithColor(ctx,[UIColor colorWithWhite:0.08 alpha:.9].CGColor);
    CGContextStrokeEllipseInRect(ctx,CGRectMake(center.x-radius,center.y-radius,radius*2,radius*2));
    CGContextSetLineWidth(ctx,stroke*.5);
    CGContextSetStrokeColorWithColor(ctx,[UIColor colorWithRed:.90 green:.95 blue:1 alpha:.95].CGColor);
    CGContextStrokeEllipseInRect(ctx,CGRectMake(center.x-radius,center.y-radius,radius*2,radius*2));
    CGContextRestoreGState(ctx);
}
- (void)layoutSubviews {
    [super layoutSubviews];[self layoutAPKControls];
    if(self.cheatPanel)self.cheatPanel.frame=self.bounds;
    if(self.toolMenuPanel)self.toolMenuPanel.frame=self.bounds;
    if(self.settingsPanel)self.settingsPanel.frame=self.bounds;
    if(self.textEditPanel)self.textEditPanel.frame=self.bounds;
    [self refreshObjectControls];[self refreshAPKControls];
    if(self.primary&&![self originStillValid]&&!self.catalogDrag)[self cancelActiveTouches];
}
@end
