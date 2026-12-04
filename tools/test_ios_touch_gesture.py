#!/usr/bin/env python3
"""Static regression checks for Android-equivalent iOS touch scrolling."""
from pathlib import Path
import argparse
import sys


def check(source: str) -> None:
    required = {
        "coalesced UIKit velocity samples": "coalescedTouchesForTouch:touch",
        "native scroll owner snapshot": "self.scrollOwner=s2i_touch_scroll_owner();",
        "native fling submission": "s2i_touch_fling(",
        "native fling cancellation": "if(cancel)s2i_touch_stop_fling();",
        "fling owner validation": "if(self.widgetSwipe||!self.scrollOwner||![self originStillValid]",
        "Android-equivalent maximum fling speed": "copysign(MIN(fabs(speed),4000.0),speed)",
        "bounded rejected-command fling remainder": "MAX(-8.0*step,MIN(8.0*step,self.flingRemainder))",
        "scrollable UI gesture gate": "(self.hitKind&9)==9",
        "Android scroll step sizes": "(self.hitKind&32)?256.0:120.0",
        "bounded accumulated scroll": "MAX(-8.0*step,MIN(8.0*step,self.accumulatedScroll))",
        "LotInfo uses native catalog scroll": "if(self.hitKind&32)accepted=s2i_touch_scroll(",
        "other scrollable widgets use mouse-wheel events": "s2i_touch_mouse_wheel(steps>0?120:-120)",
        "fling game size": "self.originContext,self.originSize,",
        "fling epoch and owner": "(unsigned)self.originEpoch,self.scrollOwner",
        "fling view width": "(float)self.bounds.size.width,",
        "fling view height and amount": "(float)self.bounds.size.height,(int)amount",
        "Android widget swipe flags": "self.widgetSwipe=[self uiSwipeControlsEnabled]&&(kind&(S2TouchSwipeHorizontal|S2TouchSwipeVertical))!=0;",
        "swipe setting defaults to enabled": "return saved ? [saved boolValue] : YES;",
        "horizontal and vertical swipe step sizes": "CGFloat step=self.swipeHorizontal?64.0:40.0;",
        "swipe maps through native scroll": "s2i_touch_scroll((float)(self.downPoint.x/self.bounds.size.width),",
        "chooser one-page rule": "self.chooserPaged=self.originContext==S2TouchChooser;",
        "time-speed state from native hit flags": "self.timeSpeed=(NSInteger)((kind>>11)&3u);",
        "time-speed indicator visibility": "self.timeSpeedVisible=self.swipeHorizontal&&(self.hitKind&S2TouchSwipeTimeState)!=0;",
        "time-speed levels update on accepted swipe": "self.timeSpeed=MAX(0,MIN(3,self.timeSpeed+(NSInteger)steps));",
        "native swipe receipt polling": "uint64_t receipt=s2i_touch_swipe_feedback();",
        "receipt label and position feedback": "swipeLabelForReceipt:(uint64_t)receipt",
        "native CAS feedback label decoding": "else index=(NSInteger)(id&0xFFFFu);",
        "feedback banner generation guard": "if(self.swipeFeedbackGeneration==generation)self.swipeFeedbackLabel.hidden=YES;",
        "cancel chord after second finger lifts": "if(secondaryEnded){",
        "cancel chord when second finger lifts": "self.chordPossible=NO;",
        "short-lived swipe feedback polling": "self.swipeFeedbackLink.preferredFramesPerSecond=30;",
        "time-speed indicator hides on release": "self.timeSpeedVisible=NO;self.timeSwipeIndicator.hidden=YES;",
        "three-finger pointer capture": "@property (nonatomic,strong) UITouch *tertiary;",
        "three-finger chord time window": "third.timestamp-self.chordStartTimestamp>.25",
        "three-finger world-only hit tests": "s2i_touch_hit_kind(x,y,(float)self.bounds.size.width,(float)self.bounds.size.height)&3)!=2",
        "three-finger floor-swipe activation": "self.floorSwipeActive=YES;self.floorSwipeDone=NO;",
        "Android floor-swipe travel threshold": "fabs(dy)<48.0||fabs(dx)>fabs(dy)*.5",
        "floor direction selects page key": "direction<0?0x21u:0x22u",
        "floor swipe emits one key only": "self.floorSwipeDone=YES;",
        "floor swipe consumes pointer release": "if(self.floorSwipeActive&&([touches containsObject:self.primary]",
        "widget swipe does not start fling": "!self.widgetSwipe&&(self.hitKind&9)==9",
        "bounded widget swipe remainder": "MAX(-8.0*step,MIN(8.0*step,self.swipeRemainder))",
        "multi-touch cancels widget swipe": "self.widgetSwipe=NO;self.swipeRemainder=0;self.secondary=t;self.multi=YES;",
    }
    missing = [label for label, token in required.items() if token not in source]
    if missing:
        raise AssertionError("Missing iOS touch-scroll parity elements: " + ", ".join(missing))

    began = source.index("- (void)touchesBegan:")
    moved = source.index("- (void)touchesMoved:")
    ended = source.index("- (void)touchesEnded:")
    move_body = source[moved:ended]
    catalog_gate = move_body.index("BOOL catalogOrigin=")
    pick_calls = [i for i in range(len(move_body)) if move_body.startswith("s2i_touch_ui_pick(", i)]
    if not pick_calls or any(i < catalog_gate for i in pick_calls):
        raise AssertionError("touchesMoved must only call native UI hit-test after the catalog-origin gate")
    if "else if((self.hitKind&9)==9)" not in move_body:
        raise AssertionError("scrollable UI drag path does not accept Android's hitKind&9 scrollable targets")
    wrong_scroll_split = (
        "if(self.hitKind&32)accepted=s2i_touch_scroll(" not in move_body
        or "s2i_touch_mouse_wheel(steps>0?120:-120)" not in move_body
    )
    if wrong_scroll_split:
        raise AssertionError("direct scroll must preserve Android's native LotInfo vs mouse-wheel split")
    swipe_branch = move_body.index("if(self.widgetSwipe){")
    held_branch = move_body.index("if(self.heldPress){", swipe_branch)
    if swipe_branch > held_branch:
        raise AssertionError("context-aware widget swipes must be handled before generic mouse/camera movement")
    if "if(self.floorSwipeActive){" not in move_body or "if(self.secondary){" not in move_body:
        raise AssertionError("three-finger floor swipe must run before pair/camera processing")
    if move_body.index("if(self.floorSwipeActive){") > move_body.index("if(self.secondary){"):
        raise AssertionError("floor swipe handling must preempt normal two-finger camera processing")

    end_body = source[ended:source.index("- (void)touchesCancelled:", ended)]
    for token in ("BOOL hadHeldPress=self.heldPress;", "if(self.moved&&!self.multi&&!hadHeldPress",
                  "startedFling=[self startFling]", "if(!self.targetMenu&&!startedFling)self.validOrigin=NO;"):
        if token not in end_body:
            raise AssertionError("touchesEnded is missing fling lifecycle guard: " + token)

    if began > moved or moved > ended:
        raise AssertionError("Touch lifecycle methods are out of order")
    print("PASS: iOS captures Android scroll owner, coalesced velocity, and submits/cancels native fling")
    print("PASS: iOS scrollable flags, step sizes, bounded accumulator, and held/multi-touch guards match Android")
    print("PASS: world-navigation moves avoid redundant UI hit-tests; catalog drags retain target hit-tests")


def check_bridge(bridge_source: str, header_source: str) -> None:
    required_header = "uint64_t s2i_touch_swipe_feedback(void);"
    required_stub = "uint64_t s2i_touch_swipe_feedback(void) { return 0; }"
    required_native = "uint64_t s2i_touch_swipe_feedback(void) { return s2_touch_swipe_feedback(); }"
    for label, source, token in (
        ("public swipe receipt declaration", header_source, required_header),
        ("launcher-only swipe receipt stub", bridge_source, required_stub),
        ("real native swipe receipt adapter", bridge_source, required_native),
    ):
        if token not in source:
            raise AssertionError("Missing native swipe-feedback bridge: " + label)
    print("PASS: native swipe-feedback receipt is declared and implemented for launcher and full-engine builds")


def check_launcher(source: str) -> None:
    required = {
        "launcher toggle title": 'swipeSettingLabel.text = @"UI swipe controls";',
        "persisted setting read": 'objectForKey:@"ui_swipe_controls"',
        "default-on Android parity": "savedSwipeSetting ? [savedSwipeSetting boolValue] : YES",
        "UISwitch change handler": "uiSwipeControlsChanged:",
        "persisted setting write": 'setBool:sender.isOn forKey:@"ui_swipe_controls"',
    }
    missing = [label for label, token in required.items() if token not in source]
    if missing:
        raise AssertionError("Missing launcher swipe preference control: " + ", ".join(missing))
    print("PASS: launcher exposes a persisted UI swipe toggle enabled by default")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--overlay", type=Path,
                        default=Path("ios/renderer/S2TouchOverlay.m"))
    parser.add_argument("--bridge", type=Path,
                        default=Path("ios/renderer/S2NativeTouchBridge.m"))
    parser.add_argument("--bridge-header", type=Path,
                        default=Path("ios/renderer/S2NativeTouchBridge.h"))
    parser.add_argument("--launcher", type=Path,
                        default=Path("ios/App/RootViewController.m"))
    args = parser.parse_args()
    try:
        check(args.overlay.read_text(encoding="utf-8"))
        check_bridge(args.bridge.read_text(encoding="utf-8"),
                     args.bridge_header.read_text(encoding="utf-8"))
        check_launcher(args.launcher.read_text(encoding="utf-8"))
    except (OSError, AssertionError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
