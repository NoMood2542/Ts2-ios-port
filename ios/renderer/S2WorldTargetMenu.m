#import "S2WorldTargetMenu.h"
#import <string.h>
#import <stdlib.h>

static int S2CompareTargets(const void *lhs,const void *rhs) {
    const S2ITouchWorldTarget *a=lhs,*b=rhs;
    if(a->key==UINT64_MAX&&b->key!=UINT64_MAX)return 1;
    if(b->key==UINT64_MAX&&a->key!=UINT64_MAX)return -1;
    if(a->anchor_y!=b->anchor_y)return a->anchor_y<b->anchor_y?-1:1;
    if(a->anchor_x!=b->anchor_x)return a->anchor_x<b->anchor_x?-1:1;
    return 0;
}

@interface S2WorldTargetMenu ()
@property(nonatomic,strong) UIScrollView *list;
@property(nonatomic,strong) NSArray<UIButton *> *rows;
@property(nonatomic,strong) NSMutableData *anchorData;
@property(nonatomic,strong) NSData *targetData;
@property(nonatomic,assign) NSUInteger count;
@property(nonatomic,assign) BOOL listOnRight;
@property(nonatomic,copy) S2WorldTargetSelection selection;
@end

@implementation S2WorldTargetMenu
- (instancetype)initWithFrame:(CGRect)frame targets:(const S2ITouchWorldTarget *)targets
                        count:(NSUInteger)count gameSize:(uint64_t)gameSize
                    selection:(S2WorldTargetSelection)selection {
    self=[super initWithFrame:frame];
    if(!self)return nil;
    if(!targets||count<2||count>S2I_WORLD_TARGET_LIMIT||!gameSize)return nil;
    int gw=(int)(uint32_t)gameSize,gh=(int)(uint32_t)(gameSize>>32);
    if(gw<=0||gh<=0)return nil;
    _count=count;_selection=[selection copy];
    NSMutableData *targetCopy=[NSMutableData dataWithLength:count*sizeof(*targets)];
    memcpy(targetCopy.mutableBytes,targets,count*sizeof(*targets));;
    qsort(targetCopy.mutableBytes,count,sizeof(*targets),S2CompareTargets);_targetData=targetCopy;
    _anchorData=[NSMutableData dataWithLength:count*sizeof(CGPoint)];
    self.backgroundColor=[UIColor colorWithWhite:0 alpha:.12];
    self.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    UIControl *dismiss=[[UIControl alloc]initWithFrame:self.bounds];
    dismiss.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    [dismiss addTarget:self action:@selector(dismissTapped) forControlEvents:UIControlEventTouchUpInside];
    [self addSubview:dismiss];
    CGFloat scale=MIN(frame.size.width/gw,frame.size.height/gh);
    CGFloat ox=(frame.size.width-gw*scale)*.5,oy=(frame.size.height-gh*scale)*.5;
    CGFloat leftmost=frame.size.width,rightmost=0,topmost=frame.size.height,bottommost=0;
    NSMutableArray<UIButton *> *buttons=[NSMutableArray arrayWithCapacity:count];
    for(NSUInteger i=0;i<count;i++){
        S2ITouchWorldTarget t=((const S2ITouchWorldTarget *)_targetData.bytes)[i];
        CGPoint a=CGPointMake(ox+t.anchor_x*scale,oy+t.anchor_y*scale);
        ((CGPoint *)_anchorData.mutableBytes)[i]=a;
        leftmost=MIN(leftmost,a.x);rightmost=MAX(rightmost,a.x);
        topmost=MIN(topmost,a.y);bottommost=MAX(bottommost,a.y);
        UIButton *b=[UIButton buttonWithType:UIButtonTypeSystem];
        NSString *label=t.key==UINT64_MAX?@"Ground":
          [[NSString alloc]initWithBytes:t.name length:strnlen(t.name,sizeof(t.name)) encoding:NSUTF8StringEncoding];
        if(!label.length)label=[NSString stringWithFormat:@"Object %lu",(unsigned long)i+1];
        [b setTitle:label forState:UIControlStateNormal];
        b.titleLabel.font=[UIFont systemFontOfSize:14 weight:UIFontWeightSemibold];
        b.titleLabel.numberOfLines=2;b.titleLabel.lineBreakMode=NSLineBreakByTruncatingTail;
        b.titleLabel.textAlignment=NSTextAlignmentCenter;
        [b setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
        b.backgroundColor=[UIColor colorWithRed:.22 green:.22 blue:.48 alpha:.98];
        b.layer.cornerRadius=12;b.layer.borderWidth=1;
        b.layer.borderColor=[UIColor colorWithWhite:.72 alpha:.8].CGColor;
        b.tag=(NSInteger)i;
        [b addTarget:self action:@selector(selectRow:) forControlEvents:UIControlEventTouchUpInside];
        [buttons addObject:b];
    }
    _rows=buttons;
    CGFloat safeLeft=MAX(48,self.safeAreaInsets.left+12);
    CGFloat safeRight=frame.size.width-MAX(48,self.safeAreaInsets.right+12);
    CGFloat leftSpace=leftmost-safeLeft,rightSpace=safeRight-rightmost;
    _listOnRight=rightSpace>=leftSpace;
    CGFloat listWidth=MIN(270,MIN(frame.size.width-24,MAX(150,MAX(leftSpace,rightSpace)-52)));
    CGFloat listHeight=MIN(frame.size.height-MAX(24,self.safeAreaInsets.top+12)-MAX(24,self.safeAreaInsets.bottom+12)-32,
                           MAX(48,frame.size.height*.72));
    CGFloat x=_listOnRight?rightmost+16:leftmost-listWidth-16;
    x=MAX(safeLeft,MIN(safeRight-listWidth,x));
    CGFloat y=MAX(self.safeAreaInsets.top+8,MIN(frame.size.height-self.safeAreaInsets.bottom-listHeight-8,
                                                (topmost+bottommost-listHeight)*.5));
    _list=[[UIScrollView alloc]initWithFrame:CGRectMake(x,y,listWidth,listHeight)];
    _list.backgroundColor=[UIColor colorWithRed:.10 green:.10 blue:.28 alpha:.97];
    _list.layer.cornerRadius=14;_list.layer.borderWidth=1;
    _list.layer.borderColor=[UIColor colorWithWhite:.72 alpha:.8].CGColor;
    _list.showsVerticalScrollIndicator=(count*48.0>listHeight);
    _list.contentSize=CGSizeMake(listWidth,count*48.0);
    [self addSubview:_list];
    _list.delegate=(id<UIScrollViewDelegate>)self;
    for(NSUInteger i=0;i<count;i++)buttons[i].frame=CGRectMake(6,i*48.0,listWidth-12,44);
    for(UIButton *button in buttons)[_list addSubview:button];
    return self;
}
- (void)dismissTapped { [self removeFromSuperview]; if(self.cancelled)self.cancelled(); }
- (void)selectRow:(UIButton *)sender {
    NSUInteger i=(NSUInteger)sender.tag;if(i>=self.count)return;
    S2ITouchWorldTarget target=((const S2ITouchWorldTarget *)self.targetData.bytes)[i];
    S2WorldTargetSelection callback=self.selection;
    [self removeFromSuperview];if(callback)callback(target);
}
- (void)scrollViewDidScroll:(UIScrollView *)scrollView {(void)scrollView;[self setNeedsDisplay];}
- (void)drawRect:(CGRect)rect {
    (void)rect;CGContextRef c=UIGraphicsGetCurrentContext();if(!c)return;
    for(NSUInteger i=0;i<self.count;i++){
        UIButton *b=self.rows[i];
        CGFloat rowY=CGRectGetMinY(self.list.frame)+CGRectGetMidY(b.frame)-self.list.contentOffset.y;
        if(rowY<CGRectGetMinY(self.list.frame)||rowY>CGRectGetMaxY(self.list.frame))continue;
        CGPoint a=((const CGPoint *)self.anchorData.bytes)[i];
        CGFloat edge=self.listOnRight?CGRectGetMinX(self.list.frame):CGRectGetMaxX(self.list.frame);
        CGContextMoveToPoint(c,edge,rowY);
        CGContextAddLineToPoint(c,edge+(a.x-edge)*.25,rowY);
        CGContextAddLineToPoint(c,a.x,a.y);
        CGContextSetLineWidth(c,2);
        CGContextSetStrokeColorWithColor(c,[UIColor colorWithRed:.68 green:.72 blue:1 alpha:.9].CGColor);
        CGContextStrokePath(c);
        CGContextSetFillColorWithColor(c,UIColor.whiteColor.CGColor);
        CGContextFillEllipseInRect(c,CGRectMake(a.x-2.5,a.y-2.5,5,5));
    }
}
@end
