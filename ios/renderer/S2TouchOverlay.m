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
@property (nonatomic,assign) BOOL previewActive,catalogDrag,catalogPressStarted,fillArmed;
@property (nonatomic,assign) CGPoint previewPoint;
@property (nonatomic,assign) unsigned previewContext;
@property (nonatomic,assign) uint64_t previewTool,previewSize,previewEpoch;
@property (nonatomic,assign) unsigned pendingCommandSerial;
@property (nonatomic,strong) UIButton *rotateButton,*placeButton,*cancelButton,*raiseButton,*lowerButton;
@property (nonatomic,strong) UILabel *objectCostLabel;
@property (nonatomic,strong) dispatch_block_t heightRepeatTask;
@property (nonatomic,assign) int heightRepeatDirection;
@property (nonatomic,assign) unsigned heightRepeatContext;
@property (nonatomic,assign) uint64_t heightRepeatTool,heightRepeatSize,heightRepeatEpoch;
@end

@implementation S2TouchOverlay
- (instancetype)initWithFrame:(CGRect)frame {
    self=[super initWithFrame:frame];
    if(self){
        self.multipleTouchEnabled=YES;self.backgroundColor=UIColor.clearColor;self.opaque=NO;
        self.userInteractionEnabled=YES;self.accessibilityElementsHidden=YES;
        [self buildObjectControls];
    }
    return self;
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
- (BOOL)previewStillValid {
    return self.previewActive&&[self buildBuyContext:s2i_touch_context()]&&
      s2i_touch_context()==self.previewContext&&s2i_touch_tool_token()==self.previewTool&&
      s2i_touch_game_size()==self.previewSize&&s2i_touch_layout_epoch()==self.previewEpoch&&
      self.bounds.size.width>0&&self.bounds.size.height>0;
}
- (void)refreshObjectControls {
    BOOL visible=[self buildBuyContext:s2i_touch_context()]&&s2i_touch_tool_token()==2&&
      !self.targetMenu&&self.bounds.size.width>0&&self.bounds.size.height>0;
    self.objectCostLabel.hidden=!visible;
    for(UIView *v in @[self.rotateButton,self.placeButton,self.cancelButton,self.raiseButton,self.lowerButton])v.hidden=!visible;
    if(!visible){[self stopHeightRepeat];self.previewActive=NO;self.pendingCommandSerial=0;return;}
    int cost=s2i_touch_object_cost();
    self.objectCostLabel.text=cost>=0?[NSString stringWithFormat:@"§ %d",cost]:@"";
    self.rotateButton.enabled=self.previewActive&&[self previewStillValid]&&self.pendingCommandSerial==0;
    self.placeButton.enabled=self.rotateButton.enabled;
    BOOL heightVisible=s2i_touch_object_height_capable(s2i_touch_tool_token());
    BOOL heightReady=self.previewActive&&[self previewStillValid]&&heightVisible&&self.pendingCommandSerial==0;
    self.raiseButton.hidden=!heightVisible;self.lowerButton.hidden=!heightVisible;
    self.raiseButton.enabled=heightReady;
    self.lowerButton.enabled=self.raiseButton.enabled;
    self.cancelButton.enabled=self.pendingCommandSerial==0;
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
- (void)rotateObject {
    if(![self previewStillValid]||self.pendingCommandSerial)return;
    CGPoint p=self.previewPoint;
    uint64_t r=s2i_touch_rotate_object((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
        (float)self.bounds.size.width,(float)self.bounds.size.height,self.previewTool,self.previewContext,self.previewSize,(unsigned)self.previewEpoch,-1);
    [self sendObjectCommand:r kind:1];
}
- (void)placeObject { [self sendPlacementClick]; }
- (void)cancelObject {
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
    s2i_touch_mouse_warp((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
                         (float)self.bounds.size.width,(float)self.bounds.size.height);
    s2i_touch_mouse_button(0,1);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(0.05*NSEC_PER_SEC)),dispatch_get_main_queue(),^{s2i_touch_mouse_button(0,0);});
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
    if(!self.validOrigin||![self originStillValid]||self.moved||self.multi||self.longPressed||self.hitKind==0||self.previewActive)return;
    self.longPressed=YES;
    [self endCameraContact];
    if(self.hitKind&S2TouchMoreButton)return;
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
- (void)cancelActiveTouches {
    [self cancelLongPress];[self stopHeightRepeat];[self.targetMenu removeFromSuperview];self.targetMenu=nil;
    [self endCameraContact];s2i_touch_mouse_button(0,0);s2i_touch_stop_fling();
    self.primary=nil;self.secondary=nil;self.validOrigin=NO;self.targetMenu=nil;self.moved=self.multi=self.pairGestureActive=self.singleCameraContinuation=self.longPressed=self.heldPress=self.heldButton=self.fillArmed=self.previewActive=self.catalogDrag=self.catalogPressStarted=NO;self.accumulatedScroll=0;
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
        self.catalogDrag=NO;self.catalogPressStarted=NO;
        if((kind&3)==2&&[self buildBuyContext:self.originContext]&&self.originTool==2)[self updatePreviewAtPoint:self.pickedPoint];
        if((kind&3)==2&&[self isNavigationContext:self.originContext tool:self.originTool]){
            self.cameraActive=YES;s2i_touch_camera_contact(1);
        }else{
            s2i_touch_mouse_warp((float)(self.pickedPoint.x/self.bounds.size.width),(float)(self.pickedPoint.y/self.bounds.size.height),
              (float)self.bounds.size.width,(float)self.bounds.size.height);
        }
        __weak typeof(self) weakSelf=self;
        self.longPressTask=dispatch_block_create(0,^{[weakSelf fireLongPress];});
        if((self.hitKind&S2TouchPieItem)==0&&!((self.hitKind&3)==2&&[self buildBuyContext:self.originContext]&&self.originTool==2))dispatch_after(dispatch_time(DISPATCH_TIME_NOW,(int64_t)(450*NSEC_PER_MSEC)),dispatch_get_main_queue(),self.longPressTask);
    }else if(!self.secondary){
        UITouch *t=touches.anyObject;if(!t||![self originStillValid]){[self cancelActiveTouches];return;}
        [self cancelLongPress];if(self.fillArmed){self.fillArmed=NO;self.longPressed=YES;UIAccessibilityPostNotification(UIAccessibilityAnnouncementNotification,@"Fill cancelled.");}if(self.heldPress){s2i_touch_mouse_button(0,0);self.heldPress=self.heldButton=NO;}self.secondary=t;self.multi=YES;self.moved=YES;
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
    (void)event;
    BOOL originOK=[self originStillValid];
    if(!originOK&&self.catalogDrag){
        originOK=self.bounds.size.width>0&&self.bounds.size.height>0&&
          s2i_touch_context()==self.originContext&&s2i_touch_game_size()==self.originSize&&
          s2i_touch_layout_epoch()==self.originEpoch;
        if(originOK&&s2i_touch_tool_token()==2)self.originTool=2;
    }
    if(!originOK){[self cancelActiveTouches];return;}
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
    int nextKind=0;float nx=0,ny=0;
    BOOL nextPicked=s2i_touch_ui_pick((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),
        (float)(48.0/MAX(self.bounds.size.width,1.0)),(float)self.bounds.size.width,(float)self.bounds.size.height,
        &nextKind,&nx,&ny);
    if((self.hitKind&65)==65&&[self buildBuyContext:self.originContext]&&
       (self.catalogDrag||p.y<self.downPoint.y-8.0||(nextPicked&&(nextKind&3)==2))) {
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
    if(self.heldPress){s2i_touch_mouse_move((float)(p.x/self.bounds.size.width),(float)(p.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height);}
    else if([self buildBuyContext:self.originContext]&&self.originTool==2&&(self.hitKind&3)==2){
        [self updatePreviewAtPoint:p];
    }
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
        [self cancelLongPress];if(self.catalogDrag&&[self buildBuyContext:s2i_touch_context()]&&s2i_touch_tool_token()==2){self.originContext=s2i_touch_context();self.originTool=s2i_touch_tool_token();self.originSize=s2i_touch_game_size();self.originEpoch=s2i_touch_layout_epoch();self.validOrigin=self.originSize!=0;[self updatePreviewAtPoint:[self.primary locationInView:self]];}[self finishTap];[self endCameraContact];if(self.heldPress&&self.heldButton&&!self.moved)s2i_touch_mouse_warp((float)(self.downPoint.x/self.bounds.size.width),(float)(self.downPoint.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height);s2i_touch_mouse_button(0,0);self.heldPress=self.heldButton=NO;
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
        [self finishTap];[self endCameraContact];
        if(self.heldPress&&self.heldButton&&!self.moved)
            s2i_touch_mouse_warp((float)(self.downPoint.x/self.bounds.size.width),(float)(self.downPoint.y/self.bounds.size.height),(float)self.bounds.size.width,(float)self.bounds.size.height);
        s2i_touch_mouse_button(0,0);self.heldPress=self.heldButton=NO;
        self.primary=nil;if(!self.targetMenu)self.validOrigin=NO;self.multi=self.pairGestureActive=self.singleCameraContinuation=NO;self.catalogDrag=self.catalogPressStarted=NO;[self refreshObjectControls];[self scheduleObjectControlRefresh:4];
    }
}
- (void)touchesCancelled:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {(void)touches;(void)event;[self cancelActiveTouches];}
- (void)layoutSubviews {[super layoutSubviews];[self layoutObjectControls];[self refreshObjectControls];if(self.primary&&![self originStillValid]&&!self.catalogDrag)[self cancelActiveTouches];}
@end
