FROM ghcr.io/games-on-whales/base-app:fedora

ARG BAMBU_VERSION=02.09.02.62
ARG BAMBU_URL=https://github.com/bambulab/BambuStudio/releases/download/v${BAMBU_VERSION}/BambuStudio_ubu24-v${BAMBU_VERSION}-20261124164959.AppImage

# Bambu Lab publishes Linux builds only as AppImages. Extract at build time
# (like the FreeCAD image) so no FUSE is needed at runtime and startup is fast.
RUN set -eux; \
    curl -L --fail --retry 3 -o /tmp/BambuStudio.AppImage "${BAMBU_URL}"; \
    chmod +x /tmp/BambuStudio.AppImage; \
    cd /opt; \
    /tmp/BambuStudio.AppImage --appimage-extract; \
    mv squashfs-root bambu; \
    rm -f /tmp/BambuStudio.AppImage; \
    test -x /opt/bambu/AppRun

# The Ubuntu AppImage does not bundle WebKitGTK (used for the login/cloud and
# "Prepare" web views), so pull it from the Fedora repos.
# glibc-langpack-en provides en_GB.UTF-8, which Bambu Studio needs even for its
# English UI (it falls back to en_GB and refuses to start without the locale);
# glibc-langpack-pl is for switching the UI to Polish.
RUN set -eux; \
    dnf install -y webkit2gtk4.1 glibc-langpack-en glibc-langpack-pl; \
    dnf clean all; \
    rm -rf /var/cache/dnf

# "Login with Google/Apple/Facebook" hands the OAuth URL to xdg-open; there is
# no browser in the base image, so install Firefox. The callback goes to
# http://localhost:13618 inside this container (host networking), so the login
# completes without leaving the session.
RUN set -eux; \
    dnf install -y firefox; \
    dnf clean all; \
    rm -rf /var/cache/dnf

# AppImage extraction leaves the tree 700 root:root; the app runs as uid 1000.
RUN chmod -R a+rX /opt/bambu

# Without this Bambu shows a "system SSL certificate" confirmation dialog on
# every start inside the container. The Fedora CA bundle is the same file the
# message suggests.
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

# xdg-open uses $BROWSER first when Bambu opens the OAuth login URL.
ENV BROWSER=/usr/bin/firefox

COPY startup-app.sh /opt/gow/startup-app.sh
RUN chmod +x /opt/gow/startup-app.sh
