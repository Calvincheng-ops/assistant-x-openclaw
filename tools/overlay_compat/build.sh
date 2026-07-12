#!/bin/bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
clang -fobjc-arc -fblocks -dynamiclib -framework Cocoa \
  -o "$SCRIPT_DIR/libFlutterAppDelegateLaunchCompat.dylib" \
  "$SCRIPT_DIR/FlutterAppDelegateLaunchCompat.m"
