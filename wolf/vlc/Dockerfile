FROM ghcr.io/games-on-whales/base-app:fedora

# Fedora's plain "vlc" package does not ship VLC's FFmpeg decoder plugin, and
# Fedora's ffmpeg-free build leaves out the H.264/H.265 decoders. Pull in the
# plugin plus RPM Fusion's full libavcodec so H.264/HEVC playback works.
RUN set -eux; \
    dnf install -y \
        https://download1.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm -E %fedora).noarch.rpm; \
    dnf install -y --allowerasing \
        vlc \
        vlc-plugin-ffmpeg \
        libavcodec-freeworld; \
    dnf clean all; \
    rm -rf /var/cache/dnf

COPY startup-app.sh /opt/gow/startup-app.sh
RUN chmod +x /opt/gow/startup-app.sh
