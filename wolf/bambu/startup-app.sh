#!/bin/bash
set -e

source /opt/gow/bash-lib/utils.sh
source /opt/gow/launch-comp.sh

gow_log "Starting Bambu Studio"
# The AppImage's wxGTK build crashes on the native GTK Wayland backend
# (GLib-GObject critical, exits 255 without a window). XWayland works, so
# force the X11 backend; Sway runs an Xwayland server for exactly this.
export GDK_BACKEND=x11
# The Setup Wizard and the Home page are WebKitGTK views. WebKit's DMA-BUF
# renderer cannot create GBM buffers here (NVIDIA + Xwayland), which leaves the
# wizard/home page blank; the old shared-memory renderer works.
export WEBKIT_DISABLE_DMABUF_RENDERER=1
# Sway launches us a fraction of a second after it starts Xwayland; give
# Xwayland a moment so Bambu's GLX/EGL init does not fail. Output is kept in
# /tmp/bambu-studio.log because a native crash prints nothing to the console.
launcher sh -c 'sleep 3; exec /opt/bambu/AppRun >>/tmp/bambu-studio.log 2>&1'
