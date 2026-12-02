#import "S2WorldTargetMenu.h"
#import <math.h>
#import <string.h>

@interface S2WorldTargetMenu ()
@property(nonatomic,strong) UIControl *dismissSurface;
@property(nonatomic,strong) UIView *list;
@property(nonatomic,strong) NSArray<UIButton *> *rows;
@property(nonatomic,strong) NSData *anchorData;
@property(nonatomic,assign) CGPoint listOrigin;
@property(nonatomic,assign) CGFloat rowHeight;
@property(nonatomic,assign) BOOL listOnRight;
@property(nonatomic,assign) NSUInteger count;
@property(nonatomic,strong) NSData *targetData;
@property(nonatomic,copy) S2WorldTargetSelection selection;
@end

@implementation S2WorldTargetMenu
- (instancetype)initWithFrame:(CGRect)frame targets:(const S2ITouchWorldTarget *)targets
                        count:(NSUInteger)count gameSize:(uint64_t)gameSize
                    selection:(S2WorldTargetSelection)selection {
    self=[super initWithFrame:frame];
    if(!self)return nil;
    if(!targets||count<2||count>S2I_WORLD_TARGET_LIMIT||!gameSize)return nil;
    _count=count;_selection=[selection copy];_rowHeight=48.0;
    NSMutableData *targetCopy=[NSMutableData dataWithLength:count*sizeof(*targets)];\n    memcpy(targetCopy.mutableBytes,targets,count*sizeof(*targets));_targetData=targetCopy;\n    NSMutableData *anchorCopy=[NSMutableData dataWithLength:count*sizeof(CGPoint)];_anchorData=anchorCopy;
    self.backgroundColor=UIColor.clearColor;
    self.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    _dismissSurface=[[UIControl alloc]initWithFrame:self.bounds];
    _dismissSurface.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    _dismissSurface.backgroundColor=[UIColor colorWithWhite:0 alpha:0.12];
    [_dismissSurface addTarget:self action:@selector(dismissTapped) forControlEvents:UIControlEventTouchUpInside];
    [self addSubview:_dismissSurface];
    int gw=(int)(uint32_t)gameSize,gh=(int)(uint32_t)(gameSize>>32);
    if(gw<=0||gh<=0)return nil;
    CGFloat scale=MIN(frame.size.width/gw,frame.size.height/gh);
    CGFloat ox=(frame.size.width-gw*scale)*.5,oy=(frame.size.height-gh*scale)*.5;
    CGFloat leftmost=frame.size.width,rightmost=0,topmost=frame.size.height,bottommost=0;
    NSMutableArray<UIButton *> *buttons=[NSMutableArray arrayWithCapacity:count];
    for(NSUInteger i=0;i<count;i++){
        S2ITouchWorldTarget t=((const S2ITouchWorldTarget *)_targetData.bytes)[i];
        CGPoint a=CGPointMake(ox+t.anchor_x*scale,oy+t.anchor_y*scale);
        ((CGPoint *)_anchorData.mutableBytes)[i]=a;leftmost=MIN(leftmost,a.x);rightmost=MAX(rightmost,a.x);
        topmost=MIN(topmost,a.y);bottommost=MAX(bottommost,a.y);
        UIButton *b=[UIButton buttonWithType:UIButtonTypeSystem];
        NSString *label=nil;
        if(t.key==UINT64_MAX)label=@"Ground";
        else label=[[NSString alloc]initWithBytes:t.name length:strnlen(t.name,sizeof(t.name)) encoding:NSUTF8StringEncoding];
        if(!label.length)label=[NSString stringWithFormat:@"Object %lu",(unsigned long)i+1];
        [b setTitle:label forState:UIControlStateNormal];
        b.titleLabel.font=[UIFont systemFontOfSize:14 weight:UIFontWeightSemibold];
        b.titleLabel.numberOfLines=2;b.titleLabel.lineBreakMode=NSLineBreakByTruncatingTail;
        b.titleLabel.textAlignment=NSTextAlignmentCenter;
        [b setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
        b.backgroundColor=[UIColor colorWithRed:0.22 green:0.22 blue:0.48 alpha:0.97];
        b.layer.cornerRadius=12;b.layer.borderWidth=1;b.layer.borderColor=[UIColor colorWithWhite:.72 alpha:.8].CGColor;
        b.tag=(NSInteger)i;
        [b addTarget:self action:@selector(selectRow:) forControlEvents:UIControlEventTouchUpInside];
        [self addSubview:b];[buttons addObject:b];
    }
    _rows=buttons;
    CGFloat safeLeft=self.safeAreaInsets.left+12,safeRight=frame.size.width-self.safeAreaInsets.right-12;
    CGFloat leftSpace=leftmost-safeLeft,rightSpace=safeRight-rightmost;
    _listOnRight=rightSpace>=leftSpace;
    CGFloat maxHeight=MAX(48,frame.size.height-self.safeAreaInsets.top-self.safeAreaInsets.bottom-32);
    CGFloat listHeight=MIN(maxHeight,count*_rowHeight);
    CGFloat listWidth=MIN(270,MAX(150,MAX(leftSpace,rightSpace)-52));
    listWidth=MIN(listWidth,frame.size.width-24);
    CGFloat x=_listOnRight?rightmost+16:leftmost-listWidth-16;
    x=MAX(safeLeft,MIN(safeRight-listWidth,x));
    CGFloat y=MAX(self.safeAreaInsets.top+8,MIN(frame.size.height-self.safeAreaInsets.bottom-listHeight-8,(topmost+bottommost-listHeight)*.5));
    _listOrigin=CGPointMake(x,y);
    for(NSUInteger i=0;i<count;i++){
        UIButton *b=buttons[i];
        CGFloat rowY=y+i*_rowHeight;
        b.frame=CGRectMake(x,rowY,listWidth,_rowHeight-4);
        if(rowY>=y+listHeight)b.hidden=YES;
    }
    return self;
}
- (void)dismissTapped {[self removeFromSuperview];}
- (void)selectRow:(UIButton *)sender {
    NSUInteger i=(NSUInteger)sender.tag;
    if(i>=self.count)return;
    S2ITouchWorldTarget target=((const S2ITouchWorldTarget *)self.targetData.bytes)[i];
    S2WorldTargetSelection callback=self.selection;
    [self removeFromSuperview];
    if(callback)callback(target);
}
- (void)drawRect:(CGRect)rect {
    (void)rect;
    CGContextRef c=UIGraphicsGetCurrentContext();if(!c)return;
    for(NSUInteger i=0;i<self.count;i++){
        UIButton *b=self.rows[i];if(b.hidden)continue;
        CGPoint a=((const CGPoint *)self.anchorData.bytes)[i];
        CGPoint edge=CGPointMake(self.listOnRight?CGRectGetMinX(b.frame):CGRectGetMaxX(b.frame),CGRectGetMidY(b.frame));
        CGContextMoveToPoint(c,edge.x,edge.y);
        CGContextAddLineToPoint(c,edge.x+(a.x-edge.x)*.25,edge.y);
        CGContextAddLineToPoint(c,a.x,a.y);
        CGContextSetLineWidth(c,2.0);CGContextSetStrokeColorWithColor(c,[UIColor colorWithRed:.68 green:.72 blue:1 alpha:.9].CGColor);CGContextStrokePath(c);
        CGContextSetFillColorWithColor(c,UIColor.whiteColor.CGColor);CGContextFillEllipseInRect(c,CGRectMake(a.x-2.5,a.y-2.5,5,5));
    }
}
@end
