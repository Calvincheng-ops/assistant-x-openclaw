#import <Cocoa/Cocoa.h>
#import <objc/runtime.h>

static void noopApplicationDidFinishLaunching(id self, SEL _cmd, NSNotification *notification) {
    (void)self;
    (void)_cmd;
    (void)notification;
}

static void keepOverlayRunning(id self, SEL _cmd, id sender) {
    (void)self;
    (void)_cmd;
    (void)sender;
    // The overlay is a background TCP service. scripts/start.sh owns its
    // lifecycle, so engine-initiated AppKit termination must not stop it.
}

static void prepareFlutterDelegate(void) {
    SEL selector = @selector(applicationDidFinishLaunching:);
    Class flutterAppDelegate = NSClassFromString(@"FlutterAppDelegate");
    if (flutterAppDelegate != Nil &&
        class_getInstanceMethod(flutterAppDelegate, selector) == NULL) {
        class_addMethod(flutterAppDelegate, selector,
                       (IMP)noopApplicationDidFinishLaunching, "v@:@");
    }
}

static NSScreen *primaryScreen(void) {
    return NSScreen.screens.firstObject;
}

static void setOverlayFrameOnPrimaryDisplay(id self, SEL _cmd, NSRect ignoredFrame, BOOL display) {
    (void)ignoredFrame;
    NSScreen *screen = primaryScreen();
    if (screen == nil) {
        return;
    }

    // Call NSWindow's implementation directly. The installed app overrides
    // setFrame:display: and redirects the window to NSScreen.main, which can
    // be the external display for an accessory application.
    Method baseMethod = class_getInstanceMethod(NSWindow.class, _cmd);
    IMP baseImplementation = method_getImplementation(baseMethod);
    ((void (*)(id, SEL, NSRect, BOOL))baseImplementation)(
        self, _cmd, screen.frame, display);
}

static void patchMainFlutterWindow(void) {
    Class windowClass = NSClassFromString(@"_TtC17assistant_overlay17MainFlutterWindow");
    SEL selector = @selector(setFrame:display:);
    Method method = windowClass == Nil ? NULL : class_getInstanceMethod(windowClass, selector);
    if (method != NULL) {
        method_setImplementation(method, (IMP)setOverlayFrameOnPrimaryDisplay);
    }
}

static void placeOverlayOnPrimaryDisplay(void) {
    NSScreen *screen = primaryScreen();
    if (screen == nil) {
        return;
    }

    patchMainFlutterWindow();
    for (NSWindow *window in NSApp.windows) {
        window.releasedWhenClosed = NO;
        [window setFrame:screen.frame display:YES];
        window.level = NSFloatingWindowLevel;
        window.collectionBehavior = NSWindowCollectionBehaviorCanJoinAllSpaces |
                                    NSWindowCollectionBehaviorStationary;
        window.ignoresMouseEvents = YES;
        [window orderFrontRegardless];
    }
}

__attribute__((constructor))
static void installFlutterAppDelegateLaunchCompat(void) {
    prepareFlutterDelegate();

    Method terminateMethod = class_getInstanceMethod(
        NSApplication.class, @selector(terminate:));
    if (terminateMethod != NULL) {
        method_setImplementation(terminateMethod, (IMP)keepOverlayRunning);
    }

    [[NSProcessInfo processInfo]
        disableAutomaticTermination:@"JARVIS overlay TCP service"];
    [[NSProcessInfo processInfo] disableSuddenTermination];

    [[NSNotificationCenter defaultCenter]
        addObserverForName:NSApplicationWillFinishLaunchingNotification
                    object:nil
                     queue:nil
                usingBlock:^(NSNotification *notification) {
                    (void)notification;
                    prepareFlutterDelegate();
                }];

    [[NSNotificationCenter defaultCenter]
        addObserverForName:NSApplicationDidFinishLaunchingNotification
                    object:nil
                     queue:nil
                usingBlock:^(NSNotification *notification) {
                    (void)notification;
                    dispatch_async(dispatch_get_main_queue(), ^{
                        placeOverlayOnPrimaryDisplay();
                    });
                }];
}
