#!/usr/bin/env bash
#
# Fresh-host install of the two-Wolf Moonlight stack.
#
# Run this after cloning the repo to /home/p/git/gow on a freshly installed host.
# It is idempotent: safe to re-run, and it never deletes client app state.
#
#   ./bootstrap.sh                 # full install + start
#   ./bootstrap.sh --skip-images   # host images already built (fast path)
#   ./bootstrap.sh --no-start      # prepare everything, do not start Wolf
#
# What it does:
#   1. preflight checks (docker, NVIDIA driver, /dev/dri, host paths)
#   2. creates the external nvidia-driver-vol from the running driver
#   3. builds the local app images (gow/vlc, gow/freecad, gow/bambustudio)
#   4. installs /etc/wolf (config + icons) and /etc/wolf2 (config)
#   5. docker compose up -d
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

COMPOSE_FILE="$HERE/docker-compose.yaml"
SKIP_IMAGES=0
DO_START=1

for arg in "$@"; do
  case "$arg" in
    --skip-images) SKIP_IMAGES=1 ;;
    --no-start)    DO_START=0 ;;
    -h|--help)     awk 'NR==1{next} /^#/{started=1; sub(/^# ?/,""); print; next} started{exit}' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

log()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33mwarning:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[31merror:\033[0m %s\n' "$*" >&2; exit 1; }

# The Wolf image is used as a throwaway root container to write into /etc/wolf
# and /etc/wolf2, so the host never needs sudo. It must match the image that
# docker-compose.yaml runs.
WOLF_IMAGE="$(awk '/^  wolf:/{found=1; next} found && /^    image:/{print $2; exit}' "$COMPOSE_FILE")"
[ -n "$WOLF_IMAGE" ] || die "could not read the wolf image from $COMPOSE_FILE"

LOCAL_IMAGES=(
  "gow/vlc:3.0.24|wolf/vlc"
  "gow/freecad:26.3|wolf/freecad"
  "gow/bambustudio:2.9.2|wolf/bambu"
)

# ---------------------------------------------------------------------------
log "Preflight"
# ---------------------------------------------------------------------------
command -v docker >/dev/null || die "docker is not installed"
docker info >/dev/null 2>&1 || die "cannot talk to the docker daemon (is the user in the 'docker' group?)"
command -v python3 >/dev/null || die "python3 is not installed"
python3 -c 'import tomllib' 2>/dev/null || die "python3 >= 3.11 is required (tomllib)"
python3 -c 'import re, uuid, pathlib' 2>/dev/null || die "python3 is incomplete"

[ -c /dev/dri/card0 ] || warn "/dev/dri/card0 not found - no GPU device nodes?"
command -v nvidia-smi >/dev/null || die "nvidia-smi not found (NVIDIA driver not installed)"
nvidia-smi >/dev/null 2>&1 || die "nvidia-smi failed - check the NVIDIA driver"
[ -r /sys/module/nvidia/version ] || die "cannot read the NVIDIA driver version"
NV_VERSION="$(cat /sys/module/nvidia/version)"
echo "NVIDIA driver: $NV_VERSION"

# Host paths the apps mount. Missing ones only mean the matching app starts
# with an empty folder, so they are warnings, not errors.
for p in /home/p/git /home/p/remote /home/p/.local/share/Steam; do
  [ -e "$p" ] || warn "host path $p does not exist (mounts will be empty)"
done
[ -f /home/p/.local/share/Steam/steamapps/libraryfolders.vdf ] || \
  warn "no Steam library on the host - the Steam app will ask to log in"

# ---------------------------------------------------------------------------
log "NVIDIA driver volume (nvidia-driver-vol)"
# ---------------------------------------------------------------------------
if docker volume inspect nvidia-driver-vol >/dev/null 2>&1; then
  echo "volume already exists, leaving it alone"
  have="$(docker run --rm -v nvidia-driver-vol:/usr/nvidia --entrypoint sh \
    "$WOLF_IMAGE" -c 'ls /usr/nvidia/lib/libcuda.so.1* 2>/dev/null | head -1' || true)"
  echo "  contents: ${have:-<empty>}"
  echo "  host driver: $NV_VERSION"
  case "$have" in
    *"$NV_VERSION"*) ;;
    *) warn "volume does not contain libcuda.so.$NV_VERSION; if Wolf falls back to the" \
            "x264 encoder, rebuild the volume (see wolf/README.md, 'NVIDIA driver volume')" ;;
  esac
else
  echo "building gow/nvidia-driver:latest from driver $NV_VERSION"
  curl -fsSL https://raw.githubusercontent.com/games-on-whales/gow/master/images/nvidia-driver/Dockerfile \
    | docker build -t gow/nvidia-driver:latest -f - --build-arg NV_VERSION="$NV_VERSION" .
  docker volume create nvidia-driver-vol >/dev/null
  cid="$(docker create --mount source=nvidia-driver-vol,destination=/usr/nvidia gow/nvidia-driver:latest sh)"
  docker rm "$cid" >/dev/null
  echo "volume populated"
fi

# ---------------------------------------------------------------------------
log "App images"
# ---------------------------------------------------------------------------
if [ "$SKIP_IMAGES" = 1 ]; then
  echo "skipped (--skip-images)"
else
  for entry in "${LOCAL_IMAGES[@]}"; do
    tag="${entry%%|*}"
    dir="${entry##*|}"
    if docker image inspect "$tag" >/dev/null 2>&1; then
      echo "have    $tag"
    else
      echo "building $tag from $dir"
      docker build -t "$tag" "$dir"
    fi
  done
fi

docker image inspect "$WOLF_IMAGE" >/dev/null 2>&1 || docker pull "$WOLF_IMAGE"

# ---------------------------------------------------------------------------
log "Wolf config (/etc/wolf)"
# ---------------------------------------------------------------------------
docker run --rm --entrypoint sh -v /etc/wolf:/wolf "$WOLF_IMAGE" \
  -c 'mkdir -p /wolf/cfg /wolf/icons'

# build.py reads the installed config when it exists (so pairings survive) and
# falls back to wolf/base.toml on a fresh host.
"$HERE/wolf/build.py" --install

docker run --rm --entrypoint sh \
  -v /etc/wolf:/wolf -v "$HERE/wolf/icons:/src-icons:ro" "$WOLF_IMAGE" \
  -c 'cp /src-icons/*.png /wolf/icons/'
echo "installed icons -> /etc/wolf/icons"

# ---------------------------------------------------------------------------
log "Wolf2 config (/etc/wolf2)"
# ---------------------------------------------------------------------------
docker run --rm --entrypoint sh -v /etc/wolf2:/wolf2 "$WOLF_IMAGE" \
  -c 'mkdir -p /wolf2/cfg'
"$HERE/wolf2/generate_config.py" --install

# ---------------------------------------------------------------------------
log "Start"
# ---------------------------------------------------------------------------
if [ "$DO_START" = 1 ]; then
  docker compose -f "$COMPOSE_FILE" up -d
  docker compose -f "$COMPOSE_FILE" ps
else
  echo "skipped (--no-start); start with: docker compose up -d"
fi

cat <<'EOF'

Next steps (one-time, from the Windows PC running Moonlight):

  1. Steam window  -> add host 192.168.0.216 (default ports 47989/47984)
  2. VLC window    -> add host 192.168.0.216:47990
  3. Pair each host: open http://<host>:<http-port>/pin/#<PIN> in a browser
     (the PIN is printed in `docker logs gow-wolf-1` / `gow-wolf2-1`)

Note: this host's Wolf identity (/etc/wolf/cfg/key.pem, cert.pem) is NOT in
the repo, so a fresh install requires pairing once. Restoring those two files
from a backup keeps the existing pairings.

EOF
