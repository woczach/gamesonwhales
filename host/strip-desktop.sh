#!/usr/bin/env bash
#
# Strip this machine down to a headless Wolf host.
#
# Removes everything that Wolf now provides inside containers: the KDE Plasma
# desktop, GUI apps, the host gaming/streaming stack (Steam, Sunshine,
# Heroic, Lutris, Wine/Proton, mangohud), CAD/media apps, the host audio stack
# and the flatpak runtime.
#
# It does NOT touch:
#   - /etc/wolf, /etc/wolf2, the Wolf compose stack, images, containers,
#     volumes (nvidia-driver-vol) or the 5.7 GB state in /etc/wolf
#   - Docker, NVIDIA driver/toolkit, boot stack (kernel, limine, plymouth,
#     snapper, btrfs), networking (NetworkManager, iwd, avahi, ufw, sshd)
#   - user data: ~/.local/share/Steam (328 GB!), ~/.var/app/... flatpak data
#
# Usage:
#   ./host/strip-desktop.sh --dry-run     # show what pacman would remove
#   sudo ./host/strip-desktop.sh          # interactive confirmation
#   sudo ./host/strip-desktop.sh --yes    # no questions
#
set -euo pipefail

DRY_RUN=0
ASSUME_YES=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --yes|-y)  ASSUME_YES=1 ;;
    -h|--help) awk 'NR==1{next} /^#/{sub(/^# ?/,""); print; next} /^[[:space:]]*$/{exit}' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

log()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33mwarning:\033[0m %s\n' "$*" >&2; }

# --- desktop -----------------------------------------------------------------
DESKTOP=(
  plasma-desktop plasma-workspace plasma-login-manager plasma-integration
  plasma-browser-integration plasma-firewall plasma-nm plasma-pa
  plasma-systemmonitor plasma-thunderbolt kdeplasma-addons kwin
  kde-gtk-config kscreen kinfocenter powerdevil bluedevil
  plymouth-kcm xsettingsd accountsservice breeze-gtk
  # KDE applications
  ark dolphin gwenview haruna kate kcalc kdeconnect kdialog kio-admin
  konsole kwalletmanager kwallet-pam spectacle filelight ffmpegthumbs
  kdegraphics-thumbnailers partitionmanager btrfs-assistant
  # CachyOS desktop bits
  cachyos-hello cachyos-packageinstaller cachyos-wallpapers cachyos-kde-settings
  cachyos-nord-kde-theme-git cachyos-iridescent-kde cachyos-emerald-kde-theme-git
)

# --- host applications -------------------------------------------------------
APPS=(
  firefox firefox-i18n-pl chromium
  freecad kicad kicad-library kicad-library-3d openscad sweethome3d
  steam steam-devices heroic-games-launcher gamescope cachyos-gaming-meta
  cachyos-gaming-applications sunshine waydroid
  vlc-plugins-all libvlc phonon-qt6-vlc jre-openjdk tesseract-data-eng
  flatpak shelly shelly-flatpak-backend libmalcontent
)

# --- host audio stack (Wolf streams its own PulseAudio) ----------------------
AUDIO=(
  pipewire-alsa pipewire-pulse wireplumber gst-plugin-pipewire
  pavucontrol alsa-utils alsa-plugins alsa-firmware sof-firmware
  lib32-alsa-plugins
)

# --- leftovers that only desktop deps pulled in ------------------------------
MISC=(
  bind netctl modemmanager usb_modeswitch xl2tpd xorg-server-xephyr
)

ALL=( "${DESKTOP[@]}" "${APPS[@]}" "${AUDIO[@]}" "${MISC[@]}" )

log "Packages to remove"
echo "  ${#ALL[@]} explicit packages (KDE desktop, GUI apps, host gaming/streaming, audio)"

# Only pass packages that are actually installed, so re-running is harmless.
installed=()
for p in "${ALL[@]}"; do
  pacman -Qq "$p" >/dev/null 2>&1 && installed+=( "$p" )
done

log "Transaction preview (pacman -Rs)"
pacman -Rs --print "${installed[@]}" | sed 's/^/  /'
echo
echo "  note: systemd-resolvconf (DNS) is marked explicit before the real run,"
echo "        so it is kept even though netctl is going away."

if [ "$DRY_RUN" = 1 ]; then
  echo
  echo "dry run: nothing changed"
  exit 0
fi

[ "$(id -u)" = 0 ] || { echo "run it with sudo (or --dry-run)" >&2; exit 1; }

if [ "$ASSUME_YES" = 0 ]; then
  echo
  read -r -p "Remove these packages? [y/N] " answer
  [ "${answer,,}" = y ] || { echo "aborted"; exit 1; }
fi

log "Flatpak apps and runtimes"
if command -v flatpak >/dev/null; then
  flatpak uninstall --all --noninteractive -y || warn "flatpak uninstall reported an error"
fi

# /etc/resolv.conf is provided by systemd-resolvconf (pulled in only by
# netctl). Mark it explicit so 'pacman -Rs' cannot take DNS with it.
if pacman -Qq systemd-resolvconf >/dev/null 2>&1; then
  log "Protecting systemd-resolvconf"
  pacman -D --asexplicit systemd-resolvconf
fi

log "Removing packages"
pacman -Rns --noconfirm "${installed[@]}"

log "Remaining orphans"
count="$(pacman -Qdtq | wc -l)"
echo "  $count orphaned dependency packages left (not needed by anything)"
if [ "$count" -gt 0 ]; then
  echo "  review:  pacman -Qdtq"
  echo "  remove:  sudo pacman -Rns \$(pacman -Qdtq)"
fi

cat <<'EOF'

Leftover data (pacman never touches these):

  ~/.local/share/Steam                328 GB  old host Steam library
  ~/.steam                            44 KB   Steam symlinks
  ~/.var/app/com.bambulab.BambuStudio 594 MB  flatpak Bambu settings
  /etc/wolf                           5.7 GB  Wolf app state (KEEP)

Delete the old Steam data only if Wolf's Steam should start from scratch:

  rm -rf ~/.local/share/Steam ~/.steam
  rm -rf ~/.var/app/com.bambulab.BambuStudio

Then reboot (or at least `systemctl set-default multi-user.target` is already
set) and verify: docker ps, resolvectl status, ssh to the machine.
EOF
