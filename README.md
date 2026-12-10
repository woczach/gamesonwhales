# gamesonwhales

Deployment for this Wolf host: one compose stack with two Wolf instances, the
Wolf configs and the builders that generate them, and the custom app images.

## Layout

| Path | Purpose |
|---|---|
| `docker-compose.yaml` | `wolf` (default ports) and `wolf2` (VLC window, ports 47990/47985/48011) |
| `wolf/base.toml` | wolf1 host settings, GStreamer pipelines, paired clients |
| `wolf/apps.toml` | the Moonlight tiles (one `[[app]]` block each) |
| `wolf/build.py` | merges the two, validates, installs, restarts |
| `wolf/config.toml` | generated output (what gets installed) |
| `wolf/icons/` | app icons, resolved under `/etc/wolf` |
| `wolf/{vlc,freecad,bambu}/` | custom image: `Dockerfile` + `startup-app.sh` |
| `wolf2/generate_config.py` | builds wolf2's config (VLC only) from wolf1's head |
| `wolf2/config.toml` | generated output for wolf2 |

## Generate and install

```bash
# once per host (and after a driver update): fill the shared driver volume
NV_VERSION=$(cat /sys/module/nvidia/version) \
  docker compose --profile init run --rm --build nvidia-driver

# start the stack
docker compose up -d

# wolf1: merge base.toml + apps.toml, validate, install, restart
cd wolf && ./build.py --install --restart

# wolf2: rebuild its config, install, restart
cd wolf2 && ./generate_config.py --install
cd .. && docker compose restart wolf2
```

`./build.py` alone just writes `wolf/config.toml`; `--print` dumps it. Both
builders read the **installed** config as their base, so pairings and the host
uuid survive regeneration.

## Custom images

Apps in `apps.toml` reference locally built images; build them once (and after
changing a Dockerfile):

```bash
docker build -t gow/vlc:3.0.24          wolf/vlc
docker build -t gow/freecad:26.3        wolf/freecad
docker build -t gow/bambustudio:2.9.2   wolf/bambu
```

## Apps

| Tile | Image | Mounts |
|---|---|---|
| Steam | `games-on-whales/steam:fedora` | volume `steam-library` over `steamapps` (games shared by all clients; login/config stay per client under `/etc/wolf/<client-id>/Steam`) |
| Firefox | `games-on-whales/firefox:fedora` | none |
| VLC | `gow/vlc:3.0.24` | `~/remote` read-only |
| FreeCAD | `gow/freecad:26.3` | `~/git` read-write |
| Bambu Studio | `gow/bambustudio:2.9.2` | `~/git` read-write, host network |

## Volumes

| Volume | Contents | Created by |
|---|---|---|
| `nvidia-driver-vol` | NVIDIA userspace for the running driver | `nvidia-driver` service (`--profile init`) |
| `steam-library` | games, `appmanifest_*.acf`, Proton prefixes of the Steam app | `steam-library` helper service on `up` |

Games live in the Docker volume, not in the container home:

```bash
docker volume inspect steam-library          # where it is on disk
docker run --rm -v steam-library:/lib:ro -v /tmp:/bk alpine \
  tar czf /bk/steam-library.tgz -C /lib .     # backup
```

## Wolf2

A second Wolf exists because one instance cannot serve two Moonlight windows
from the same client IP (Wolf falls back to matching clients by IP, so the
second control channel decrypts with the wrong key). Wolf2 is dedicated to the
VLC window and shares the GPU/NVENC with wolf1.

| | wolf1 (default) | wolf2 |
|---|---|---|
| HTTP | 47989 | 47990 |
| HTTPS | 47984 | 47985 |
| Control | 47999 | 48000 |
| RTSP | 48010 | 48011 |
| Video | 48100 | 48120 |
| Audio | 48200 | 48220 |

## State

Installed configs: `/etc/wolf/cfg/config.toml`, `/etc/wolf2/cfg/config.toml`.
Per-app home folders: `/etc/wolf/<client-id>/<app title>`. Neither is in git;
only the generators and their inputs are.
