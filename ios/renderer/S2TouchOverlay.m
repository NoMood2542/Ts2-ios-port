#import "S2TouchOverlay.h"
#import <math.h>
#import <stdlib.h>
#import "S2NativeTouchBridge.h"
#import "S2WorldTargetMenu.h"

static const unsigned S2TouchOptions=2u, S2TouchCAS=4u, S2TouchLoading=16u,
 S2TouchLotInfo=32u, S2TouchTown=64u, S2TouchLive=128u, S2TouchBuy=256u, S2TouchBuild=512u, S2TouchTextFocus=1024u;
static const unsigned S2TouchBlockers=1u|S2TouchOptions|8u|S2TouchLoading|S2TouchLotInfo;
static const unsigned S2TouchMoreButton=128u, S2TouchPieItem=32768u, S2TouchHoldButton=65536u;

@interface S2TouchOverlay ()
@property (nonatomic,strong) UITouch *primary;
@property (nonatomic,strong) UITouch *secondary;
@property (nonatomic,assign) CGPoint downPoint,lastPoint,pickedPoint,pairCenter;
@property (nonatomic,assign) CGFloat pairDistance,pairAngle,accumulatedScroll;
@property (nonatomic,assign) NSInteger hitKind;
@property (nonatomic,assign) unsigned originContext;
@property (nonatomic,assign) uint64_t originTool,originSize,originEpoch;
@property (nonatomic,assign) BOOL moved,multi,cameraActive,validOrigin,pairGestureActive,singleCameraContinuation;
@property (nonatomic,strong) S2WorldTargetMenu *targetMenu;
@property (nonatomic,strong) dispatch_block_t longPressTask;
@property (nonatomic,assign) BOOL longPressed,heldPress;
@end

@implementation S2TouchOverlay
- (instancetype)initWithFrame:(CGRect)frame {
    self=[super initWithFrame:frame];
    if(self){self.multipleTouchEnabled=YES;self.backgroundColor=UIColor.clearColor;self.opaque=NO;self.userInteractionEnabled=YES;self.accessibilityElementsHidden=YES;}
    return self;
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
- (void)fireLongPress {
    self.longPressTask=nil;
    if(!self.validOrigin||![self originStillValid]||self.moved||self.multi||self.longPressed||self.hitKind==0)return;
    self.longPressed=YES;
    [self endCameraContact];
    if(self.hitKind&S2TouchMoreButton)return;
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
- (void)cancelActiveTouches {
    [self cancelLongPress];[self.targetMenu removeFromSuperview];self.targetMenu=nil;
    [self endCameraContact];s2i_touch_mouse_button(0,0);s2i_touch_stop_fling();
    self.primary=nil;self.secondary=nil;self.validOrigin=NO;self.targetMenu=nil;self.moved=self.multi=self.pairGestureActive=self.singleCameraContinuation=self.longPressed=self.heldPress=self.heldButton=NO;self.accumulatedScroll=0;
}
- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    (void)event;
    if(!self.primary){
        UITouch *t=touches.anyObject;if(!t)return;self.primary=t;
        CGPoint p=[t locationInView:self];self.downPoint=self.lastPoint=p;
        self.moved=self.multi=self.longPressed=self.heldPress=NO;self.accumulatedScroll=0;[self cancelLongPress];
        self.originContext=s2i_touch_context();self.originTool=s2i_touch_tool_token();
        self.originSize=s2i_touch_game_size();self.originEpoch=s2i_touch_layout_epoch();
        self.validOrigin=self.originSize!=0;
        int kind=0;float px=0,py=0;
        CGFloat d=48.0/MAX(self.bounds.size.width,1.0);
        BOOL ok=s2i_touch_ui_pick((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
          (float)d,(float)self.bounds.size.width,(float)self.bounds.size.height,&kind,&px,&py);
        self.hitKind=ok?kind:0;self.pickedPoint=CGPointMake(px*self.bounds.size.width,py*self.bounds.size.height);
        if(!ok||kind==0||![self originStillValid]){self.validOrigin=NO;return;}
        if((kind&3)==2&&[self isNavigationContext:self.originContext tool:self.originTool]){
            self.cameraActive=YES;s2i_touch_camera_contact(1);
        }else{
            s2i_touch_mouse_warp((float)(self.pickedPoint.x/self.bounds.size.width),(float)(self.pickedPoint.y/self.bounds.size.height),
              (float)self.bounds.size.width,(float)self.bounds.size.height);
        }
        __weak typeof(self) weakSelf=self;
        self.longPressTask=dispatch_block_create(0,^{[weakSelf fireLongPress];});
        if((self.hitKind&S2TouchPieItem)==0)dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(450*NSEC_PER_MSEC)),dispatch_get_main_queue(),self.longPressTask);
    }else if(!self.secondary){
        UITouch *t=touches.anyObject;if(!t||![self originStillValid]){[self cancelActiveTouches];return;}
        [self cancelLongPress];if(self.heldPress){s2i_touch_mouse_button(0,0);self.heldPress=self.heldButton=NO;}self.secondary=t;self.multi=YES;self.moved=YES;
        CGPoint a=[self.primary locationInView:self],b=[t locationInView:self];
        int secondKind=0;float secondX=0,secondY=0;
        CGFloat pickDiameter=48.0/MAX(self.bounds.size.width,1.0);
        BOOL secondPicked=s2i_touch_ui_pick((float)(b.x/self.bounds.size.width),(float)(b.y/self.bounds.size.height),
          (float)pickDiameter,(float)self.bounds.size.width,(float)self.bounds.size.height,
          &secondKind,&secondX,&secondY);
        BOOL firstWorld=(self.hitKind&3)==2,secondWorld=secondPicked&&(secondKind&3)==2;
        BOOL contextAllowsCamera=!(self.originContext&S2TouchBlockers)&&
          (!(self.originContext&S2TouchTextFocus)||(self.originContext&S2TouchCAS));
        BOOL cameraAllowed=contextAllowsCamera&&([self isNavigationContext:self.originContext tool:self.originTool]||
          (((self.originContext&(S2TouchBuy|S2TouchBuild))!=0)&&self.originTool>=2));
        BOOL mixed=(self.originContext&(S2TouchCAS|S2TouchTextFocus))==0&&
          (((self.hitKind&3)==1&&secondWorld)||(firstWorld&&secondPicked&&(secondKind&3)==1));
        self.pairGestureActive=cameraAllowed&&((firstWorld&&secondWorld)||mixed);
        CGFloat dx=b.x-a.x,dy=b.y-a.y;self.pairCenter=CGPointMake((a.x+b.x)*.5,(a.y+b.y)*.5);
        self.pairDistance=MAX(hypot(dx,dy),1.0);self.pairAngle=atan2(dy,dx);
        if(self.pairGestureActive&&!self.cameraActive){self.cameraActive=YES;s2i_touch_camera_contact(1);}
    }else [self cancelActiveTouches];
}
- (void)touchesMoved:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    (void)event;if(![self originStillValid]){[self cancelActiveTouches];return;}
    if(self.secondary){
        if(!self.pairGestureActive)return;
        CGPoint a=[self.primary locationInView:self],b=[self.secondary locationInView:self];
        CGFloat dx=b.x-a.x,dy=b.y-a.y,dist=MAX(hypot(dx,dy),1.0),angle=atan2(dy,dx);
        CGFloat turn=angle-self.pairAngle;if(turn>M_PI)turn-=2*M_PI;if(turn< -M_PI)turn+=2*M_PI;
        CGFloat zoom=log(dist/self.pairDistance);CGPoint center=CGPointMake((a.x+b.x)*.5,(a.y+b.y)*.5);
        CGFloat pitch=0;
        if(!(self.originContext&(S2TouchCAS|S2TouchTextFocus))){
            CGFloat vy=(center.y-self.pairCenter.y)/MAX(self.bounds.size.height,1.0)*M_PI;
            CGFloat vx=(center.x-self.pairCenter.x)/MAX(self.bounds.size.width,1.0)*M_PI;
            if(fabs(vy)>fabs(vx))pitch=MAX(-M_PI_2,MIN(M_PI_2,vy));
            s2i_touch_camera(0,0,(float)turn,(float)MAX(-1.0,MIN(1.0,zoom)),(float)pitch);
        }else if((self.originContext&S2TouchCAS)&&fabs(zoom)>.08){
            s2i_touch_mouse_wheel(zoom>0?120:-120);
        }
        self.pairCenter=center;self.pairDistance=dist;self.pairAngle=angle;return;
    }
    if(!self.primary||![touches containsObject:self.primary])return;
    CGPoint p=[self.primary locationInView:self];CGFloat dx=p.x-self.lastPoint.x,dy=p.y-self.lastPoint.y;
    if(hypot(p.x-self.downPoint.x,p.y-self.downPoint.y)>8.0){self.moved=YES;[self cancelLongPress];}
    if(!self.moved){self.lastPoint=p;return;}
    if(self.heldPress){s2i_touch_mouse_move((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height);}
    else if(self.singleCameraContinuation||((self.hitKind&3)==2&&[self isNavigationContext:self.originContext tool:self.originTool])){
        s2i_touch_pan((float)(self.lastPoint.x/self.bounds.size.width),(float)(self.lastPoint.y/self.bounds.size.height),
          (float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height));
    }else if((self.hitKind&3)==1&&(self.hitKind&(S2TouchLotInfo|64))){
        self.accumulatedScroll+=fabs(dx)>fabs(dy)?dx:dy;NSInteger steps=(NSInteger)(self.accumulatedScroll/36.0);
        if(steps&&s2i_touch_scroll((float)(self.pickedPoint.x/self.bounds.size.width),(float)(self.pickedPoint.y/self.bounds.size.height),
          (float)self.bounds.size.width,(float)self.bounds.size.height,(int)steps,self.originContext,self.originSize,(unsigned)self.originEpoch))
          self.accumulatedScroll-=steps*36.0;
    }else{
        s2i_touch_mouse_move((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
          (float)self.bounds.size.width,(float)self.bounds.size.height);
    }
    self.lastPoint=p;
}
- (void)activateWorldTarget:(S2ITouchWorldTarget)target {
    if(![self originStillValid]||!s2i_touch_world_confirm(target.x,target.y,target.key)||![self originStillValid])return;
    CGFloat gw=(CGFloat)(uint32_t)self.originSize,gh=(CGFloat)(uint32_t)(self.originSize>>32);
    if(gw<=0||gh<=0)return;
    CGFloat scale=MIN(self.bounds.size.width/gw,self.bounds.size.height/gh);
    CGFloat ox=(self.bounds.size.width-gw*scale)*.5,oy=(self.bounds.size.height-gh*scale)*.5;
    float x=(float)((ox+target.x*scale)/self.bounds.size.width);
    float y=(float)((oy+target.y*scale)/self.bounds.size.height);
    s2i_touch_mouse_warp(x,y,(float)self.bounds.size.width,(float)self.bounds.size.height);
    s2i_touch_mouse_button(0,1);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.09*NSEC_PER_SEC)),dispatch_get_main_queue(),^{
        s2i_touch_mouse_button(0,0);
    });
}
- (BOOL)tryWorldTargetTap {
    if((self.hitKind&3)!=2 || self.originContext!=S2TouchLive ||
       (self.originTool&0xffffffffu)>1u)return NO;
    S2ITouchWorldTarget *targets=calloc(S2I_WORLD_TARGET_LIMIT,sizeof(*targets));
    if(!targets)return YES;
    int count=s2i_touch_world_targets((float)(self.downPoint.x/self.bounds.size.width),
        (float)(self.downPoint.y/self.bounds.size.height),S2I_WORLD_TARGET_DEFAULT_RADIUS,
        (float)self.bounds.size.width,(float)self.bounds.size.height,
        targets,S2I_WORLD_TARGET_LIMIT);
    if(count<=0||![self originStillValid]){free(targets);return YES;}
    if(count==1){S2ITouchWorldTarget target=targets[0];free(targets);[self activateWorldTarget:target];return YES;}
    S2WorldTargetMenu *menu=[[S2WorldTargetMenu alloc]initWithFrame:self.bounds targets:targets
        count:(NSUInteger)count gameSize:self.originSize selection:^(S2ITouchWorldTarget target){
            self.targetMenu=nil;
            if([self originStillValid])[self activateWorldTarget:target];
        }];
    menu.cancelled=^{self.targetMenu=nil;self.validOrigin=NO;};
    free(targets);
    if(menu){self.targetMenu=menu;[self addSubview:menu];}
    return YES;
}
- (void)finishTap {
    if(!self.validOrigin||![self originStillValid]||self.moved||self.multi||self.longPressed||self.hitKind==0)return;
    [self endCameraContact];
    if([self tryWorldTargetTap])return;
    s2i_touch_mouse_warp((float)(self.pickedPoint.x/self.bounds.size.width),(float)(self.pickedPoint.y/self.bounds.size.height),
      (float)self.bounds.size.width,(float)self.bounds.size.height);
    s2i_touch_mouse_button(0,1);s2i_touch_mouse_button(0,0);
}
- (void)touchesEnded:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    (void)event;
    BOOL primaryEnded=self.primary&&[touches containsObject:self.primary];
    BOOL secondaryEnded=self.secondary&&[touches containsObject:self.secondary];
    if(primaryEnded&&secondaryEnded){
        [self cancelLongPress];[self finishTap];[self endCameraContact];if(self.heldPress&&self.heldButton&&!self.moved)s2i_touch_mouse_warp((float)(self.downPoint.x/self.bounds.size.width),(float)(self.downPoint.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height);s2i_touch_mouse_button(0,0);self.heldPress=self.heldButton=NO;
        self.primary=nil;self.secondary=nil;self.validOrigin=NO;self.multi=self.pairGestureActive=self.singleCameraContinuation=NO;return;
    }
    if(primaryEnded&&self.secondary&&!secondaryEnded){
        self.singleCameraContinuation=self.pairGestureActive;self.pairGestureActive=NO;
        self.primary=self.secondary;self.secondary=nil;
        self.downPoint=self.lastPoint=[self.primary locationInView:self];
        self.moved=YES;self.multi=YES;
        return;
    }
    if(secondaryEnded){
        self.singleCameraContinuation=self.pairGestureActive;self.pairGestureActive=NO;
        self.secondary=nil;
        if(self.primary){self.lastPoint=[self.primary locationInView:self];return;}
    }
    if(primaryEnded){
        [self cancelLongPress];[self finishTap];[self endCameraContact];
        if(self.heldPress&&self.heldButton&&!self.moved)
            s2i_touch_mouse_warp((float)(self.downPoint.x/self.bounds.size.width),(float)(self.downPoint.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height);
        s2i_touch_mouse_button(0,0);self.heldPress=self.heldButton=NO;
        self.primary=nil;if(!self.targetMenu)self.validOrigin=NO;self.multi=self.pairGestureActive=self.singleCameraContinuation=NO;
    }
}
- (void)touchesCancelled:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {(void)touches;(void)event;[self cancelActiveTouches];}
- (void)layoutSubviews {[super layoutSubviews];if(self.primary&&![self originStillValid])[self cancelActiveTouches];}
@end
