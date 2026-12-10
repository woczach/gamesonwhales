FROM ghcr.io/games-on-whales/base-app:fedora

ARG FREECAD_VERSION=26.3
ARG FREECAD_URL=https://github.com/FreeCAD/FreeCAD/releases/download/${FREECAD_VERSION}/FreeCAD_${FREECAD_VERSION}-Linux-x86_64.AppImage

# The Fedora 45 repos don't ship FreeCAD, so use the official AppImage.
# Extract it at build time: it avoids needing FUSE at runtime and starts faster.
RUN set -eux; \
    curl -L --fail --retry 3 -o /tmp/FreeCAD.AppImage "${FREECAD_URL}"; \
    chmod +x /tmp/FreeCAD.AppImage; \
    cd /opt; \
    /tmp/FreeCAD.AppImage --appimage-extract; \
    mv squashfs-root freecad; \
    rm -f /tmp/FreeCAD.AppImage; \
    test -x /opt/freecad/AppRun

# The extracted image has /opt/freecad as 700 root:root; the app runs as
# uid 1000 (retro), so make the tree traversable/readable.
RUN chmod -R a+rX /opt/freecad

# AppRun forces QT_QPA_PLATFORMTHEME=xdgdesktopportal. The GTK portal crashes
# in this container (glycin/bwrap), which breaks File -> Open. Removing the
# override lets Qt use its own file dialog.
RUN sed -i '/^export QT_QPA_PLATFORMTHEME=/d' /opt/freecad/AppRun

COPY startup-app.sh /opt/gow/startup-app.sh
RUN chmod +x /opt/gow/startup-app.sh
