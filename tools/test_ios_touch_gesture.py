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

    implementation = source.index("@implementation S2TouchOverlay")
    began = source.index("- (void)touchesBegan:", implementation)
    moved = source.index("- (void)touchesMoved:", implementation)
    ended = source.index("- (void)touchesEnded:", implementation)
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

    secondary_start = source.index("}else if(!self.secondary){", began)
    secondary_end = source.index("}else if(!self.tertiary){", secondary_start)
    secondary_body = source[secondary_start:secondary_end]
    if "s2i_touch_ui_pick(" in secondary_body:
        raise AssertionError("Second-finger hit-testing must not block UIKit")
    for token in ("s2i_touch_ui_pick_start(", "self.pendingSecondaryPickSerial=serial",
                  "self.pendingSecondaryPickDeadline=CACurrentMediaTime()+2.0",
                  "s2i_touch_ui_pick_poll(serial", "[self cancelPendingSecondaryPick]"):
        if token not in secondary_body + source:
            raise AssertionError("Missing asynchronous secondary-pick lifecycle: " + token)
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


def check_apk_touch_port(overlay: str, bridge: str, header: str) -> None:
    """Guard the newly ported APK touch contracts, not just scroll/fling."""
    overlay_required = {
        "APK pie-dismiss hit flag": "S2TouchPieDismiss=16384u",
        "APK pie-item hit flag": "S2TouchPieItem=32768u",
        "APK HUD-background pan flag": "S2TouchPanBackground=8192u",
        "APK held-button hit flag": "S2TouchHoldButton=65536u",
        "APK drag-step coordinate offset": "unsigned dragStep=(unsigned)self.hitKind>>18;",
        "CAS two-finger pan native path": "s2i_touch_pan_cas(",
        "object twist gesture state": "self.uiPanActive=casUiPan;self.objectTwistActive=objectTwist;",
        "object twist quarter-turn threshold": "fabs(self.objectTurnRemainder)>M_PI_4",
        "object rotation direction native call": "s2i_touch_rotate_object(",
        "APK long-press remaining duration after async hit-test": "0.45-elapsed",
        "nonblocking primary UI-pick request": "s2i_touch_ui_pick_start(",
        "nonblocking primary UI-pick poll": "s2i_touch_ui_pick_poll(",
        "cancel async pick on gesture reset": "s2i_touch_ui_pick_cancel(serial)",
        "bounded async hit-test wait": "pendingPickDeadline=CACurrentMediaTime()+2.0",
        "APK text-field delayed focus": "startNativeTextEditAtPoint:",
        "APK text read": "s2i_touch_text_read(",
        "APK text replace": "s2i_touch_text_replace(",
        "APK text status polling": "s2i_touch_text_status(",
        "APK text cancellation": "s2i_touch_text_cancel()",
        "APK click press cadence": "0.05*NSEC_PER_SEC",
        "APK click release cadence": "0.09*NSEC_PER_SEC",
        "APK target radius default": "value=16;",
        "APK target radius bounds": "MAX(4,MIN(48,value))",
        "APK vertical target radius slider": "CGAffineTransformMakeRotation(-M_PI_2)",
        "APK target radius ring": "CGContextStrokeEllipseInRect(ctx,CGRectMake(center.x-radius",
        "APK target radius persisted hint": 'forKey:@"world_target_radius_hint_shown"',
        "APK UI swipe preference": 'forKey:@"ui_swipe_controls"',
        "APK object-height preference": 'forKey:@"object_height_buttons"',
        "APK game-tools preference": 'forKey:@"show_game_tools"',
        "APK time hint persistence": 'forKey:@"time_swipe_hint_shown"',
        "APK floor hint persistence": 'forKey:@"floor_swipe_hint_shown"',
        "APK photo mode gate": "s2i_touch_photo()",
        "APK photo capture key": "0x43u",
        "APK photo exit key": "0x1Bu",
        "APK nine-item radial order": '@[@"Hand",@"Eyedropper",@"Design",@"Sledgehammer",@"Day / Night",@"45°",@"Top-down",@"Undo",@"Redo"]',
        "APK tool menu long-press": "toolLongPress.minimumPressDuration=.45;",
        "APK tool menu periodic validation": "0.25*NSEC_PER_SEC",
        "APK tool menu layout epoch validation": "s2i_touch_layout_epoch()==self.toolMenuEpoch",
        "APK HUD pan drag promotion": "self.hitKind=(self.hitKind&~3)|2;",
        "held world capture cancellation key": "if(self.heldWorldCapture){",
        "APK height control immediate action": "[self changeObjectHeight:self.heightRepeatDirection];",
        "APK height repeat initial delay 400ms": "[self scheduleHeightRepeat:0.4];",
        "APK height repeat interval 150ms": "[self scheduleHeightRepeat:0.15];",
        "APK height repeat validates gesture snapshot": "self.previewContext==self.heightRepeatContext&&self.previewTool==self.heightRepeatTool&&",
        "APK height repeat requires visible/enabled preview": "button.isHighlighted&&self.previewActive&&[self previewStillValid]",
        "APK object height setting default on": '[self prefBool:@"object_height_buttons" fallback:YES]',
        "APK game tools setting default off": '[self prefBool:@"show_game_tools" fallback:NO]',
        "APK swipe controls setting default on": '[self prefBool:@"ui_swipe_controls" fallback:YES]',
        "APK target radius controls shown only in options": "self.targetRadiusSlider.hidden=blocked||!inLot;",
        "APK target radius value persisted": 'forKey:@"world_target_radius"',
        "APK world target tap uses selected radius": "(int)[self targetRadiusValue]",
        "APK photo control mode visibility": "BOOL photo=mode==S2TouchLive&&s2i_touch_photo();",
        "Android sloppy-button hold flag": "S2TouchHoldButton=65536u",
        "Android sloppy-button gesture threshold": "hypot(point.x-self.downPoint.x,point.y-self.downPoint.y)<=24.0",
        "Android sloppy-button excludes drag/scroll/text flags": "(self.hitKind&(4u|8u|16u|S2TouchSwipeHorizontal|S2TouchSwipeVertical))==0",
        "Android town-lot controls use native town context and tool 7": "return context==S2TouchTown&&(uint32_t)s2i_touch_tool_token()==7u;",
        "Android town-lot ready state": "!self.pendingPickSerial&&!self.pendingSecondaryPickSerial&&!self.pendingCommandSerial&&",
        "Android town-lot rotate key": "if([self townLotReady])[self sendCurrentStateKey:0xBCu];",
        "Android catalog pickup anchor coordinates": "self.pickupAnchorPoint=p;self.pickupAnchorValid=YES;",
        "Android catalog pickup anchor replay": "if(self.pickupAnchorValid){",
        "Android syncToolToken Hand-to-Object transition": "oldToken==1u&&newToken==2u",
        "Android pickup requires stable origin context": "s2i_touch_context()==self.originContext&&s2i_touch_game_size()==self.originSize&&",
        "Android pickup replays stored aim point": "[self updatePreviewAtPoint:self.pickupAnchorPoint];",
        "Android touch origin captures view size": "self.originViewSize=self.bounds.size;",
        "Android town-lot UI button state": "BOOL townLotVisible=[self townLotControlsVisible]",
        "Android worldTap permits live tool 0/1": "if(self.originContext==S2TouchLive)return tool<=1u;",
        "Android worldTap permits Buy/Build tool 1/5": "(tool==1u||tool==5u);",
        "Android Build/Buy world target pickup anchor": "self.pickupAnchorPoint=pickupAnchor;self.pickupAnchorValid=YES;",
        "Android world target Shift only in Live": "BOOL shifted=context==S2TouchLive&&self.testingCheatsEnabled&&s2i_touch_testing_cheats()!=0;",
        "Android raw world click Shift only in Live": "BOOL shifted=[self worldTapAllowed]&&context==S2TouchLive&&",
        "Android no-target fallback preserves ordinary click": "if(count<=0){free(targets);return NO;}",
        "Android testing-cheats checkbox only when native flag enabled": "BOOL showTestingCheats=mode==S2TouchLive&&developerCheats;",
        "Android testing-cheats checkbox toggles local state": "self.testingCheatsEnabled=!self.testingCheatsEnabled;",
        "Android testing-cheats button title": "☑ testingcheats",
        "APK height controls hidden when object controls not active": "if(!visible){[self stopHeightRepeat];self.previewActive=NO;",
    }
    missing = [label for label, token in overlay_required.items() if token not in overlay]
    if missing:
        raise AssertionError("Missing APK touch/UI parity elements: " + ", ".join(missing))

    bridge_required = {
        "rewards native adapter": "int s2i_touch_rewards(void) { return s2_touch_rewards(); }",
        "photo native adapter": "int s2i_touch_photo(void) { return s2_touch_photo(); }",
        "floor-control native adapter": "int s2i_touch_floor_button_used(void) { return s2_touch_floor_button_used(); }",
        "UI scale native adapter": "int s2i_touch_ui_scale(void) { return s2_ui_scale(); }",
        "UI scale command adapter": "s2_touch_ui_command(S2_UI_SCALE, (uint32_t)percent)",
        "CAS pan command adapter": "s2_touch_ui_command(S2_UI_CAS_PAN, value)",
        "native tool-menu action adapter": "return s2_touch_tool_menu(action, context, game_size, epoch);",
        "native text read adapter": "return s2_touch_text_read(gx, gy, value, length);",
        "native text replace adapter": "return s2_touch_text_replace(value, length);",
        "native text status adapter": "return s2_touch_text_status(serial);",
        "native text cancel adapter": "s2_touch_cancel_text();",
        "native testing-cheats getter": "int s2i_touch_testing_cheats(void) { return s2_cheats_testing_enabled_native(); }",
        "launcher-only testing-cheats getter stub": "int s2i_touch_testing_cheats(void) { return 0; }",
    }
    missing = [label for label, token in bridge_required.items() if token not in bridge]
    if missing:
        raise AssertionError("Missing Android native touch adapters: " + ", ".join(missing))

    header_required = (
        "int s2i_touch_rewards(void);",
        "int s2i_touch_photo(void);",
        "int s2i_touch_floor_button_used(void);",
        "int s2i_touch_set_ui_scale(int percent);",
        "int s2i_touch_pan_cas(float normalized_dy);",
        "int s2i_touch_tool_menu(int action, unsigned context, uint64_t game_size, unsigned epoch);",
        "int s2i_touch_text_read(",
        "uint64_t s2i_touch_text_replace(",
        "uint64_t s2i_touch_text_status(unsigned serial);",
        "void s2i_touch_text_cancel(void);",
        "int s2i_touch_testing_cheats(void);",
    )
    missing = [token for token in header_required if token not in header]
    if missing:
        raise AssertionError("Missing APK native touch declarations: " + ", ".join(missing))
    place_start = overlay.index("- (void)placeTownLot")
    place_end = overlay.index("- (void)cancelTownLot", place_start)
    place_body = overlay[place_start:place_end]
    if "s2i_touch_mouse_button(0,1);" not in place_body or "s2i_touch_mouse_warp(" in place_body:
        raise AssertionError("town-lot placement must click at the cursor left by the drag, without warping")
    cancel_start = overlay.index("- (void)cancelTownLot")
    cancel_end = overlay.index("- (void)rotateObject", cancel_start)
    cancel_body = overlay[cancel_start:cancel_end]
    if "[self cancelGestureState];" not in cancel_body or "[self sendCurrentStateKey:0x1Bu];" not in cancel_body:
        raise AssertionError("town-lot cancel must release active input and send Escape")
    world_start = overlay.index("- (BOOL)worldTapAllowed")
    world_end = overlay.index("- (void)activateWorldTarget", world_start)
    world_body = overlay[world_start:world_end]
    if "tool<=1u" not in world_body or "(tool==1u||tool==5u)" not in world_body:
        raise AssertionError("world-target selection must include Android LIVE and BUY/BUILD tool tokens")
    activate_start = overlay.index("- (void)activateWorldTarget")
    activate_end = overlay.index("- (BOOL)tryWorldTargetTap", activate_start)
    activate_body = overlay[activate_start:activate_end]
    if "self.pickupAnchorPoint=pickupAnchor;self.pickupAnchorValid=YES;" not in activate_body:
        raise AssertionError("Build/Buy world-target click must preserve Android pickupAnchor aim coordinates")
    if "if(shifted)s2i_touch_key(0xA0u,1);" not in activate_body:
        raise AssertionError("world-target click must apply the Android Shift modifier when testing cheats are enabled")
    if "if(shifted)s2i_touch_key(0xA0u,0);" not in activate_body:
        raise AssertionError("world-target click must release the Android Shift modifier")
    if "if(count<=0){free(targets);return NO;}" not in overlay:
        raise AssertionError("empty world-target query must fall back to the ordinary mouse click")
    if "BOOL showTestingCheats=mode==S2TouchLive&&developerCheats;" not in overlay:
        raise AssertionError("testing-cheats toggle must only appear in Live when the native cheat flag is active")
    if "BOOL shifted=[self worldTapAllowed]&&context==S2TouchLive&&" not in overlay:
        raise AssertionError("raw world click must apply Shift only in Live mode")
    sync_start = overlay.index("- (void)syncToolToken:")
    sync_end = overlay.index("- (BOOL)worldTapAllowed", sync_start)
    sync_body = overlay[sync_start:sync_end]
    if "oldToken==1u&&newToken==2u" not in sync_body or "[self updatePreviewAtPoint:self.pickupAnchorPoint];" not in sync_body:
        raise AssertionError("Hand-to-Object tool transition must restore the original pickup aim point")
    down_start = overlay.index("- (void)touchesBegan:")
    down_end = overlay.index("- (void)touchesMoved:", down_start)
    down_body = overlay[down_start:down_end]
    if down_body.index("[self syncToolToken:s2i_touch_tool_token()];") > down_body.index("self.primary=t;"):
        raise AssertionError("tool token synchronization must happen before the new touch stream begins")
    print("PASS: Android APK pie, drag, CAS, object-twist and pointer-capture semantics are represented")
    print("PASS: Android APK settings, radius UI, photo controls, radial tools and text editor are bridged")
    print("PASS: full-engine native APIs and launcher stubs expose matching iOS touch contracts")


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
        check_apk_touch_port(args.overlay.read_text(encoding="utf-8"),
                             args.bridge.read_text(encoding="utf-8"),
                             args.bridge_header.read_text(encoding="utf-8"))
    except (OSError, AssertionError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
