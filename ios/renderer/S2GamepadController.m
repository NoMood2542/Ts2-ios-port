#import "S2GamepadController.h"
#import <GameController/GameController.h>
#import <QuartzCore/QuartzCore.h>
#import <math.h>
#import "S2NativeTouchBridge.h"

@interface S2GamepadPointerView : UIView
@property(nonatomic,assign) CGPoint normalizedPoint;
@end

@implementation S2GamepadPointerView
- (instancetype)initWithFrame:(CGRect)frame
{
    self=[super initWithFrame:frame];
    if(self){ self.backgroundColor=UIColor.clearColor; self.opaque=NO; self.userInteractionEnabled=NO; self.accessibilityElementsHidden=YES; }
    return self;
}
- (void)drawRect:(CGRect)rect
{
    (void)rect;
    if(self.hidden||self.bounds.size.width<=0||self.bounds.size.height<=0)return;
    CGPoint p=CGPointMake(self.normalizedPoint.x*self.bounds.size.width,
                          self.normalizedPoint.y*self.bounds.size.height);
    CGFloat radius=9.0;
    CGContextRef c=UIGraphicsGetCurrentContext();
    if(!c)return;
    CGContextSetLineWidth(c,5.0);
    CGContextSetStrokeColorWithColor(c,UIColor.blackColor.CGColor);
    CGContextStrokeEllipseInRect(c,CGRectMake(p.x-radius,p.y-radius,radius*2,radius*2));
    CGContextSetLineWidth(c,2.0);
    CGContextSetStrokeColorWithColor(c,UIColor.whiteColor.CGColor);
    CGContextStrokeEllipseInRect(c,CGRectMake(p.x-radius,p.y-radius,radius*2,radius*2));
    CGContextMoveToPoint(c,p.x-radius*.5,p.y);CGContextAddLineToPoint(c,p.x+radius*.5,p.y);
    CGContextMoveToPoint(c,p.x,p.y-radius*.5);CGContextAddLineToPoint(c,p.x,p.y+radius*.5);
    CGContextStrokePath(c);
}
@end

static float S2GamepadAxis(float value)
{
    if(!isfinite(value))return 0.0f;
    float magnitude=fabsf(value);
    if(magnitude<=0.16f)return 0.0f;
    float normalized=fminf(1.0f,(magnitude-0.16f)/0.84f);
    return copysignf(normalized*normalized,value);
}

@interface S2GamepadController ()
@property(nonatomic,weak) UIView *overlay;
@property(nonatomic,strong) S2GamepadPointerView *pointerView;
@property(nonatomic,strong) GCController *controller;
@property(nonatomic,strong) CADisplayLink *displayLink;
@property(nonatomic,assign) BOOL running,suspended,slow,tilt,leftShoulder,rightShoulder;
@property(nonatomic,assign) float leftX,leftY,rightX,rightY,leftTrigger,rightTrigger;
@property(nonatomic,assign) float pointerX,pointerY;
@property(nonatomic,assign) CFTimeInterval lastTimestamp,lastScroll;
@property(nonatomic,assign) int hatX,hatY;
@end

@implementation S2GamepadController
- (instancetype)initWithOverlay:(UIView *)overlay
{
    self=[super init];
    if(!self)return nil;
    _overlay=overlay;
    _pointerX=0.5f;_pointerY=0.5f;
    _pointerView=[[S2GamepadPointerView alloc]initWithFrame:overlay.bounds];
    _pointerView.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    _pointerView.hidden=YES;
    [overlay addSubview:_pointerView];
    NSNotificationCenter *center=NSNotificationCenter.defaultCenter;
    [center addObserver:self selector:@selector(controllerConnected:) name:GCControllerDidConnectNotification object:nil];
    [center addObserver:self selector:@selector(controllerDisconnected:) name:GCControllerDidDisconnectNotification object:nil];
    [center addObserver:self selector:@selector(willResignActive:) name:UIApplicationWillResignActiveNotification object:nil];
    [center addObserver:self selector:@selector(didBecomeActive:) name:UIApplicationDidBecomeActiveNotification object:nil];
    return self;
}
- (void)dealloc
{
    [NSNotificationCenter.defaultCenter removeObserver:self];
    [self.displayLink invalidate];
}
- (void)start
{
    self.running=YES;
    self.suspended=NO;
    [self attachController:GCController.controllers.firstObject];
}
- (void)stop
{
    self.running=NO;
    [self.displayLink invalidate];self.displayLink=nil;
    [self clearAxes];
    self.pointerView.hidden=YES;
}
- (void)willResignActive:(NSNotification *)note
{
    (void)note;self.suspended=YES;[self clearAxes];self.displayLink.paused=YES;
}
- (void)didBecomeActive:(NSNotification *)note
{
    (void)note;self.suspended=NO;
    if(self.running){[self attachController:GCController.controllers.firstObject];}
}
- (void)controllerConnected:(NSNotification *)note
{
    GCController *controller=note.object;
    dispatch_async(dispatch_get_main_queue(),^{if(self.running&&!self.suspended&&!self.controller)[self attachController:controller];});
}
- (void)controllerDisconnected:(NSNotification *)note
{
    GCController *disconnected=note.object;
    dispatch_async(dispatch_get_main_queue(),^{
        if(disconnected==self.controller){
            self.controller=nil;[self clearAxes];
            self.pointerView.hidden=YES;
        }
        if(self.running&&!self.suspended&&!self.controller)[self attachController:GCController.controllers.firstObject];
    });
}
- (void)attachController:(GCController *)controller
{
    if(!self.running||self.suspended||!controller)return;
    if(!controller.extendedGamepad&&!controller.microGamepad)return;
    self.controller=controller;
    self.pointerX=0.5f;self.pointerY=0.5f;
    self.pointerView.normalizedPoint=CGPointMake(self.pointerX,self.pointerY);
    self.pointerView.hidden=NO;[self.pointerView setNeedsDisplay];
    __weak typeof(self) weakSelf=self;
    GCExtendedGamepad *pad=controller.extendedGamepad;
    if(pad){
        pad.leftThumbstick.valueChangedHandler=^(GCControllerDirectionPad *stick,float x,float y){
            (void)stick;
            __strong typeof(weakSelf) self=weakSelf;if(!self)return;
            dispatch_async(dispatch_get_main_queue(),^{if(!self.running||self.suspended)return;
                self.leftX=S2GamepadAxis(x);self.leftY=S2GamepadAxis(y);[self wakeDisplayLink];});
        };
        pad.rightThumbstick.valueChangedHandler=^(GCControllerDirectionPad *stick,float x,float y){
            (void)stick;
            __strong typeof(weakSelf) self=weakSelf;if(!self)return;
            dispatch_async(dispatch_get_main_queue(),^{if(!self.running||self.suspended)return;
                self.rightX=S2GamepadAxis(x);self.rightY=S2GamepadAxis(y);[self wakeDisplayLink];});
        };
        pad.leftTrigger.valueChangedHandler=^(GCControllerButtonInput *button,float value,BOOL pressed){
            (void)button;(void)pressed;
            __strong typeof(weakSelf) self=weakSelf;if(!self)return;
            dispatch_async(dispatch_get_main_queue(),^{if(!self.running||self.suspended)return;
                self.leftTrigger=fmaxf(0.0f,fminf(1.0f,value));[self wakeDisplayLink];});
        };
        pad.rightTrigger.valueChangedHandler=^(GCControllerButtonInput *button,float value,BOOL pressed){
            (void)button;(void)pressed;
            __strong typeof(weakSelf) self=weakSelf;if(!self)return;
            dispatch_async(dispatch_get_main_queue(),^{if(!self.running||self.suspended)return;
                self.rightTrigger=fmaxf(0.0f,fminf(1.0f,value));[self wakeDisplayLink];});
        };
        pad.leftShoulder.pressedChangedHandler=^(GCControllerButtonInput *b,float v,BOOL down){(void)b;(void)v;__strong typeof(weakSelf) self=weakSelf;if(self)dispatch_async(dispatch_get_main_queue(),^{if(self.running&&!self.suspended)[self shoulderChanged:down direction:-1];});};
        pad.rightShoulder.pressedChangedHandler=^(GCControllerButtonInput *b,float v,BOOL down){(void)b;(void)v;__strong typeof(weakSelf) self=weakSelf;if(self)dispatch_async(dispatch_get_main_queue(),^{if(self.running&&!self.suspended)[self shoulderChanged:down direction:1];});};
        pad.leftThumbstickButton.pressedChangedHandler=^(GCControllerButtonInput *b,float v,BOOL down){(void)b;(void)v;__strong typeof(weakSelf) self=weakSelf;if(self){self.slow=down;[self wakeDisplayLink];}};
        pad.rightThumbstickButton.pressedChangedHandler=^(GCControllerButtonInput *b,float v,BOOL down){(void)b;(void)v;__strong typeof(weakSelf) self=weakSelf;if(self){self.tilt=down;[self wakeDisplayLink];}};
        [self bindButton:pad.buttonA key:0 rightMouse:NO];
        [self bindButton:pad.buttonX key:0 rightMouse:YES];
        [self bindButton:pad.buttonB key:0x1B rightMouse:NO];
        [self bindButton:pad.buttonY key:0x50 rightMouse:NO];
        [self bindDPad:pad.dpad];
        if(pad.buttonMenu) [self bindButton:pad.buttonMenu key:0x1B rightMouse:NO];
    }else if(controller.microGamepad){
        GCMicroGamepad *micro=controller.microGamepad;
        [self bindButton:micro.buttonA key:0 rightMouse:NO];
        [self bindButton:micro.buttonX key:0 rightMouse:YES];
        [self bindButton:micro.buttonB key:0x1B rightMouse:NO];
        [self bindDPad:micro.dpad];
    }
    controller.controllerPausedHandler=^(GCController *paused){
        (void)paused;
        __strong typeof(weakSelf) self=weakSelf;if(self&&self.running)[self sendKey:0x1B];
    };
}
- (void)shoulderChanged:(BOOL)pressed direction:(int)direction
{
    if(!self.running||self.suspended)return;
    if(direction<0)self.leftShoulder=pressed;else self.rightShoulder=pressed;
    if(pressed){
        unsigned context=s2i_touch_context();
        uint64_t tool=s2i_touch_tool_token();
        if((context==256u||context==512u)&&tool==2u){
            UIView *view=self.overlay;
            if(view.bounds.size.width>0&&view.bounds.size.height>0){
                (void)s2i_touch_rotate_object(self.pointerX,self.pointerY,
                    (float)view.bounds.size.width,(float)view.bounds.size.height,
                    tool,context,s2i_touch_game_size(),s2i_touch_layout_epoch(),direction);
            }
            if(direction<0)self.leftShoulder=NO;else self.rightShoulder=NO;
            return;
        }
    }
    [self wakeDisplayLink];
}
- (void)bindButton:(GCControllerButtonInput *)button key:(uint32_t)key rightMouse:(BOOL)rightMouse
{
    __weak typeof(self) weakSelf=self;
    button.pressedChangedHandler=^(GCControllerButtonInput *input,float value,BOOL pressed){
        (void)input;(void)value;
        __strong typeof(weakSelf) self=weakSelf;
        if(!self||!self.running||!pressed)return;
        dispatch_async(dispatch_get_main_queue(), ^{
            if(!self.running||self.suspended)return;
            [self warpPointer];
            if(key){[self sendKey:key];}
            else{
                int buttonIndex=rightMouse?1:0;
                s2i_touch_mouse_button(buttonIndex,1);
                dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.055*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
                    s2i_touch_mouse_button(buttonIndex,0);
                });
            }
        });
    };
}
- (void)bindDPad:(GCControllerDirectionPad *)dpad
{
    __weak typeof(self) weakSelf=self;
    dpad.valueChangedHandler=^(GCControllerDirectionPad *pad,float x,float y){
        (void)pad;
        __strong typeof(weakSelf) self=weakSelf;if(!self)return;
        dispatch_async(dispatch_get_main_queue(),^{if(!self.running||self.suspended)return;
            int hx=(int)lrintf(x),hy=(int)lrintf(y);
            if(hx!=self.hatX&&hx!=0)[self scroll:-hx];
            if(hy!=self.hatY&&hy!=0)[self scroll:-hy];
            self.hatX=hx;self.hatY=hy;});
    };
}
- (void)sendKey:(uint32_t)key
{
    if(!key)return;
    dispatch_async(dispatch_get_main_queue(), ^{
        if(!self.running||self.suspended)return;
        s2i_touch_key(key,1);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.045*NSEC_PER_SEC)),dispatch_get_main_queue(),^{s2i_touch_key(key,0);});
    });
}
- (void)scroll:(int)amount
{
    CFTimeInterval now=CACurrentMediaTime();
    if(now-self.lastScroll<0.15)return;
    self.lastScroll=now;
    dispatch_async(dispatch_get_main_queue(), ^{
        if(self.running&&!self.suspended)s2i_touch_mouse_wheel(amount>0?120:-120);
    });
}
- (void)clearAxes
{
    self.leftX=self.leftY=self.rightX=self.rightY=0;
    self.leftTrigger=self.rightTrigger=0;
    self.leftShoulder=self.rightShoulder=self.slow=self.tilt=NO;
    self.hatX=self.hatY=0;
}
- (void)wakeDisplayLink
{
    if(!NSThread.isMainThread){dispatch_async(dispatch_get_main_queue(),^{[self wakeDisplayLink];});return;}
    if(!self.running||self.suspended)return;
    if(!self.displayLink){
        self.lastTimestamp=CACurrentMediaTime();
        self.displayLink=[CADisplayLink displayLinkWithTarget:self selector:@selector(tick:)];
        self.displayLink.preferredFramesPerSecond=60;
        [self.displayLink addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
    }
    self.displayLink.paused=NO;
}
- (void)warpPointer
{
    UIView *view=self.overlay;
    if(!view||view.bounds.size.width<=0||view.bounds.size.height<=0)return;
    s2i_touch_mouse_warp(self.pointerX,self.pointerY,(float)view.bounds.size.width,(float)view.bounds.size.height);
}
- (void)tick:(CADisplayLink *)link
{
    if(!self.running||self.suspended||!self.controller){link.paused=YES;return;}
    CFTimeInterval now=link.timestamp;
    float dt=(float)fmin(0.05,fmax(0.0,now-self.lastTimestamp));
    self.lastTimestamp=now;
    float speed=self.slow?0.12f:0.55f;
    float oldX=self.pointerX,oldY=self.pointerY;
    self.pointerX=fmaxf(0.002f,fminf(0.998f,self.pointerX+self.leftX*speed*dt));
    self.pointerY=fmaxf(0.002f,fminf(0.998f,self.pointerY-self.leftY*speed*dt));
    float turn=((self.rightShoulder?1.0f:0.0f)-(self.leftShoulder?1.0f:0.0f))*0.9f*dt;
    float zoom=(self.rightTrigger-self.leftTrigger)*1.2f*dt;
    float cameraX=self.tilt?0.0f:-self.rightX*0.45f*dt;
    float cameraY=self.tilt?0.0f:-self.rightY*0.45f*dt;
    float pitch=self.tilt?self.rightY*dt:0.0f;
    BOOL pointerMoved=fabsf(self.pointerX-oldX)>0.0001f||fabsf(self.pointerY-oldY)>0.0001f;
    BOOL cameraMoved=fabsf(cameraX)+fabsf(cameraY)+fabsf(turn)+fabsf(zoom)+fabsf(pitch)>0.0001f;
    if(pointerMoved){
        [self warpPointer];
        self.pointerView.normalizedPoint=CGPointMake(self.pointerX,self.pointerY);
        [self.pointerView setNeedsDisplay];
    }
    if(cameraMoved)s2i_touch_camera(cameraX,cameraY,turn,zoom,pitch);
    if(!pointerMoved&&!cameraMoved)link.paused=YES;
}
@end
