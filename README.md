# gamesonwhales

Deployment for this Wolf host: one compose stack with three Wolf instances
(one Moonlight host each), shared config generators, and the custom app images.

## Layout

| Path | Purpose |
|---|---|
| `docker-compose.yaml` | three Wolf instances + volume helper services |
| `wolf/apps.toml` | "gry" apps: Wolf UI + Steam |
| `wolf2/apps.toml` | "media" apps: Wolf UI + VLC, YouTube, Firefox |
| `wolf3/apps.toml` | "utilities" apps: Wolf UI + FreeCAD, Bambu Studio |
| `wolf/build.py` | shared generator (validates, installs, restarts) — used by all three |
| `wolf2/build.py`, `wolf3/build.py` | thin wrappers passing `--instance` |
| `wolf/base.toml` | wolf1 host settings seed (GStreamer pipelines) |
| `wolf/config.toml`, `wolf2/config.toml`, `wolf3/config.toml` | generated outputs (what gets installed) |
| `wolf/icons/` | app icons, resolved under each instance's state folder |
| `wolf/{vlc,freecad,bambu,steam,wolf-ui}/` | custom images: `Dockerfile` + extras |

## Instances

| Dir | Service | Moonlight host | Ports (HTTP/HTTPS/Control/RTSP/Video/Audio) | Apps |
|---|---|---|---|---|
| `wolf/` | `wolf` | **gry** | 47989/47984/47999/48010/48100/48200 | Steam |
| `wolf2/` | `wolf2` | **media** | 47990/47985/48000/48011/48120/48220 | VLC, YouTube, Firefox |
| `wolf3/` | `wolf3` | **utilities** | 47991/47986/48001/48012/48121/48222 | FreeCAD, Bambu Studio |

Each instance serves exactly one Moonlight host because one Wolf cannot stream
two sessions from the same client IP (Wolf falls back to matching clients by
IP, so two streams from one IP collide with "EVP_DecryptFinal_ex failed").
Pair each host separately in Moonlight against
`http://<host-ip>:<HTTP-port>/pin/#...`; hosts keep their pairings because
regeneration preserves each instance's uuid.

## Ports

| Port | gry (wolf) | media (wolf2) | utilities (wolf3) | Role |
|---|---|---|---|---|
| HTTP | 47989 | 47990 | 47991 | pairing PIN / REST |
| HTTPS | 47984 | 47985 | 47986 | Moonlight (host discovery, app list) |
| Control | 47999 | 48000 | 48001 | control channel (ENet, UDP) |
| RTSP | 48010 | 48011 | 48012 | stream negotiation (TCP) |
| Video | 48100 | 48120 | 48121 | video RTP (UDP) |
| Audio | 48200 | 48220 | 48222 | audio RTP (UDP) |

Moonlight only needs the **HTTPS** port (and **HTTP** for pairing):

- gry → host `192.168.0.216:47984`, pair at `http://192.168.0.216:47989/pin`
- media → host `192.168.0.216:47985`, pair at `http://192.168.0.216:47990/pin`
- utilities → host `192.168.0.216:47986`, pair at `http://192.168.0.216:47991/pin`

Control/RTSP/Video/Audio are used automatically during a session — they only
matter for external access (VPN/WAN port forwarding). All instances run with
`network_mode: host`, so no Docker port mapping is needed.

## Generate and install

```bash
# once per host (and after a driver update): fill the shared driver volume
NV_VERSION=$(cat /sys/module/nvidia/version) \
  docker compose --profile init run --rm --build nvidia-driver

# start the stack (creates wolf3 and the steam volumes)
docker compose up -d

# build/install/restart each instance as needed
cd wolf  && ./build.py --install --restart            # gry
cd wolf2 && ./build.py --install --restart            # media
cd wolf3 && ./build.py --install --restart            # utilities
```

`./build.py` alone just writes `<instance>/config.toml`; `--print` dumps it.
The generator reads the **installed** config of the instance as its base, so
pairings and the host uuid survive regeneration. New instances seed from
wolf1's config and get a fresh uuid (a Moonlight pairing for the new host is
then required).

## Custom images

Apps reference locally built images; build them once (and after changing a
Dockerfile):

```bash
docker build -t gow/steam:fedora         wolf/steam
docker build -t gow/wolf-ui:main         wolf/wolf-ui
docker build -t gow/vlc:3.0.24          wolf/vlc
docker build -t gow/freecad:26.3        wolf/freecad
docker build -t gow/bambustudio:2.9.2   wolf/bambu
```

- `gow/steam` adds one cont-init hook on top of `games-on-whales/steam:fedora`:
  the `steam-library` volume mounted over `~/.local/share/Steam/steamapps`
  makes Docker create the parent dirs as root in the state folder, and the
  upstream entrypoint only chowns `$HOME` itself — Steam then dies on startup
  with "mkdir: cannot create directory '~/.local/share/Steam/ubuntu12_32':
  Permission denied". The hook chowns the Steam tree (including the mounted
  volume) when needed.
- `gow/wolf-ui` is upstream Wolf UI with one patch: the per-lobby "Add Pin to
  Lobby?" question is removed, so Coop starts the shared lobby in one click.
  It clones upstream at build time, so rebuilding picks up new releases.

## Apps

| Instance | App | Image | Mounts |
|---|---|---|---|
| gry | Wolf UI | `gow/wolf-ui:main` | wolf API socket |
| gry | Steam | `gow/steam:fedora` | volume `steam-home` (whole home), volume `steam-library` over `steamapps` (games) |
| media | Wolf UI | `gow/wolf-ui:main` | wolf API socket |
| media | VLC | `gow/vlc:3.0.24` | `~/remote` read-only |
| media | YouTube | `games-on-whales/youtube:fedora` (FreeTube) | none |
| media | Firefox | `games-on-whales/firefox:fedora` | none |
| utilities | Wolf UI | `gow/wolf-ui:main` | wolf API socket |
| utilities | FreeCAD | `gow/freecad:26.3` | `~/git` read-write |
| utilities | Bambu Studio | `gow/bambustudio:2.9.2` | `~/git` read-write, host network |

## Volumes

| Volume | Contents | Created by |
|---|---|---|
| `nvidia-driver-vol` | NVIDIA userspace for the running driver | `nvidia-driver` service (`--profile init`) |
| `steam-library` | games, `appmanifest_*.acf`, Proton prefixes of the Steam app | `steam-library` helper service on `up` |
| `steam-home` | Steam's whole home: login, config, native game saves | `steam-library` helper service on `up` |

`/etc/wolf/profile-data/user/WolfSteam` is a symlink to `steam-home`'s data
dir, so the shared Steam lobby home lives entirely in a Docker volume; the
`steam-library` volume is mounted over `steamapps` inside it.

Backups:

```bash
docker volume inspect steam-library          # where it is on disk
docker run --rm -v steam-library:/lib:ro -v /tmp:/bk alpine \
  tar czf /bk/steam-library.tgz -C /lib .     # backup games
docker run --rm -v steam-home:/lib:ro -v /tmp:/bk alpine \
  tar czf /bk/steam-home.tgz -C /lib .        # backup Steam home
```

## Shared sessions (lobbies)

Any client can connect to the same running app instead of starting its own
copy. The flow goes through Wolf UI (the only Moonlight tile on each host):

1. Connect with Moonlight and open **Wolf UI**.
2. Pick the **Shared** profile and start an app with **Coop**
   (or **Start** for a private, single-client session).
3. The app keeps running as a *lobby* after you disconnect. Any other client
   (phone, laptop, …) opens Wolf UI on the same host and presses **Join** on
   the lobby — it streams the same running instance.

Notes:

- Lobbies stay up until someone stops them (Stop button in Wolf UI).
- `Ctrl+Alt+Shift+W` (or START+UP+RB on a pad) returns from the app to Wolf UI.
- A lobby runs at the resolution of the client that created it; joining
  clients are scaled per-client by the encode pipeline.
- Lobby app state lives under `/etc/wolf<n>/profile-data/<profile>/<app name>`
  (e.g. `/etc/wolf/profile-data/user/WolfSteam`), shared by all clients — for
  Steam that means one login, with the whole home in the `steam-home` volume.

## State

Installed configs: `/etc/wolf/cfg/config.toml`, `/etc/wolf2/cfg/config.toml`,
`/etc/wolf3/cfg/config.toml`. Per-app home folders:
`/etc/wolf<n>/<client-id>/<app title>`. Neither is in git; only the generators
and their inputs are.
