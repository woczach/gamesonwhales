# Wolf config, managed

`/etc/wolf/cfg/config.toml` used to be one big hand-edited file. Now it is
generated from two small files:

| File          | Edit it? | Contains                                                        |
|---------------|----------|-----------------------------------------------------------------|
| `apps.toml`   | yes      | the apps shown in Moonlight (one short `[[app]]` block each)     |
| `base.toml`   | rarely   | hostname/uuid, paired clients, GStreamer pipelines              |
| `build.py`    | rarely   | merges the two, validates, installs, restarts                    |
| `config.toml` | no       | generated output (this is what gets installed)                  |

The old file is kept in `backups/config.toml.original`.

## Everyday use

Add, remove or change an app in `apps.toml`, then:

```bash
cd /home/p/gow/wolf
./build.py --install --restart
```

`build.py` will:

1. merge `base.toml` + `apps.toml`,
2. parse the result with a TOML parser and check the Moonlight profile/app count,
3. save a timestamped copy of the installed config in `backups/`,
4. write the new file to `/etc/wolf/cfg/config.toml` (via a short-lived root
   container, so no sudo is needed — docker group access is enough),
5. restart the `wolf` compose service.

Useful variants:

```bash
./build.py                 # only generate ./config.toml and validate it
./build.py --print         # dump the generated config to the terminal
./build.py --install       # install but do not restart
```

## How apps are defined

```toml
[[app]]
title = "Firefox"                 # Moonlight tile name; also the app's home folder name
name  = "WolfFirefox"             # docker container name prefix
image = "ghcr.io/games-on-whales/firefox:fedora"
icon  = "https://.../icon.png"
caps  = "minimal"                 # minimal | elevated | unconfined
```

Optional keys: `nofile`, `env_extra`, `mounts`, `network`, `note`.

`caps` presets (see `build.py`):

- `minimal`    – `NET_RAW, MKNOD, NET_ADMIN`
- `elevated`   – `minimal` + `SYS_ADMIN, SYS_NICE`
- `unconfined` – `elevated` + `SYS_PTRACE`, seccomp/apparmor unconfined

`[defaults].env` is prepended to every app; add `RUN_GAMESCOPE=1` to an app's
`env_extra` to use gamescope instead of Sway.

`[defaults].startup_delay` (seconds, default 2) makes the container wait before
starting Sway. Wolf starts an app ~0.2 s after creating its virtual display,
which makes Sway abort with `legacy_drm_handle_device ... Assertion
'wl->drm_render_name == NULL' failed`. The delay lets the display finish
initialising. Per-app override: `startup_delay = 0`.

## Why apps now show up in Moonlight directly

Wolf only sends the profile with `id = "moonlight-profile-id"` to Moonlight.
The old `user` profile was visible only inside Wolf UI, which is why the
Moonlight main menu showed just "Wolf UI" and "Test ball". All apps now live in
the Moonlight profile. The Wolf UI entry, the `user` profile and the diagnostic
`Test ball` are gone; the menu contains only Steam, Firefox, VLC, FreeCAD
and Bambu Studio.

Local app icons live in `icons/` (600x800 or 256x256 PNG) and are also copied to
`/etc/wolf/icons/`, because Wolf resolves relative `icon_png_path` values under
`/etc/wolf`. Update both copies when changing an icon.

The old per-app data (Steam library, Firefox profile) was created by Wolf UI
under `profile-data/user/...`. It has been moved to the location Wolf uses for
direct launches (`/etc/wolf/<client-id>/<app title>`) so the apps keep their
data.

## Shared host Steam library

The Steam app mounts the host Steam installation read-write:

```
/home/p/.local/share/Steam  ->  /home/retro/.local/share/Steam
```

`steam-libraryfolders.vdf` is mounted over the container's
`steamapps/libraryfolders.vdf` (and `config/libraryfolders.vdf`) so the library
path is the container path instead of the host path. Games, Proton prefixes and
account settings are the same files as on the host.

**Close Steam on the host before launching the Steam app in Moonlight.** Both
would use the same Steam prefix/account, which is not supported and can cause
conflicts or logouts. If Steam in the container says it is already running,
make sure no host `steam` process is left and remove a stale
`/home/p/.local/share/Steam/steam.pid`.

To undo, remove the `mounts = [...]` block from the Steam app in `apps.toml`,
then run `./build.py --install --restart`. The container's previous Steam home
(under `/etc/wolf/6732433061335788351/Steam`) is only hidden, not deleted.

Steam starts in **desktop mode**, not Big Picture. This is controlled by
`STEAM_STARTUP_FLAGS= ` (a single space) in the Steam app's `env_extra`: the
image falls back to `-bigpicture` when the variable is empty or unset. To get
Big Picture back, change it to `STEAM_STARTUP_FLAGS=-bigpicture` in
`apps.toml` and run `./build.py --install --restart`.

## FreeCAD app

`freecad/` contains a small custom image built from `base-app:fedora` plus the
official FreeCAD 26.3 AppImage (extracted at build time, so FUSE is not needed
at runtime). Rebuild it with:

```bash
cd /home/p/gow/wolf/freecad
docker build -t gow/freecad:26.3 .
```

The FreeCAD app mounts the host `~/git` at `/home/retro/git`. Its settings live
in the app's persistent home (`/etc/wolf/<client-id>/FreeCAD`), not in the
host's FreeCAD config. The icon is `icons/freecad.png` (also copied to
`/etc/wolf/icons/freecad.png`).

The AppImage's `AppRun` forces `QT_QPA_PLATFORMTHEME=xdgdesktopportal`; that
GTK portal crashes inside this container (glycin/bwrap), so File → Open showed
no usable dialog. The Dockerfile removes that line from `AppRun`, making Qt use
its own **Open Document** dialog instead.

## Bambu Studio app

`bambu/` builds a small image from `base-app:fedora` plus the official Bambu
Studio Linux AppImage (the Ubuntu 24.04 build, extracted at build time so FUSE
is not needed). WebKitGTK is installed from the Fedora repos because the
AppImage does not bundle it (Bambu Studio uses it for the login/cloud views).
Rebuild it with:

```bash
cd /home/p/gow/wolf/bambu
docker build -t gow/bambustudio:2.9.2 .
```

The app mounts the host `~/git` read-write at `/home/retro/git`, so models and
projects can be opened and saved directly. Its settings live in the app's
persistent home (`/etc/wolf/<client-id>/Bambu Studio`), not in the host's
Bambu Studio config.

The image installs `glibc-langpack-en` and `glibc-langpack-pl`. Bambu Studio
refuses to start ("Switching language failed ... missing locale") unless the
locale for its UI language exists — it falls back to English (UK), so
`en_GB.UTF-8` is mandatory, and the Polish langpack makes switching the UI to
Polish work. `SSL_CERT_FILE` points at the Fedora CA bundle so the app does not
open its "system SSL certificate" confirmation dialog on every start.

The Setup Wizard and Home page are WebKitGTK views; the image sets
`WEBKIT_DISABLE_DMABUF_RENDERER=1` because WebKit's DMA-BUF renderer cannot
allocate GBM buffers under NVIDIA + Xwayland and the web views stay blank
otherwise. `GDK_BACKEND=x11` is set for the same reason (the native Wayland
backend crashes wxGTK before the window appears).

Third-party sign-in ("Login with Google/Apple/Facebook") is an OAuth flow that
Bambu hands to `xdg-open`, so the image installs Firefox and sets `BROWSER`.
The browser opens in the same Sway session and the callback to
`http://localhost:13618` completes inside the container (host networking).

The app uses `caps = "unconfined"`: GTK loads some icons through glycin, which
runs the decoder in a bwrap sandbox. Docker's default seccomp profile blocks
the namespaces bwrap needs, and GTK then aborts with a `gtkiconhelper`
assertion, so the app needs the same preset Steam uses.

The app uses `network = "host"`: Bambu Studio finds printers via SSDP/mDNS
broadcast, which does not cross Docker's default bridge network. Printing to a
printer configured by IP address works either way, but host networking is
needed for automatic discovery.

## VLC app

`vlc/` builds a small image from `base-app:fedora` with VLC from the Fedora
repositories, plus `vlc-plugin-ffmpeg` and RPM Fusion's `libavcodec-freeworld`.
Both are required: Fedora's plain `vlc` package does not install the FFmpeg
decoder plugin, and Fedora's `ffmpeg-free` omits the H.264/H.265 decoders, which
makes VLC fail with `VLC could not decode the format "h264"`.
Rebuild it with:

```bash
cd /home/p/gow/wolf/vlc
docker build -t gow/vlc:3.0.24 .
```

The app mounts the host `~/remote` **read-only** at `/home/retro/remote`, so
media can be played straight from the server without giving the container write
access. The icon is `icons/vlc.png` (also copied to `/etc/wolf/icons/vlc.png`).

## NVIDIA driver volume after a driver update

Wolf uses the external `nvidia-driver-vol` (manual NVIDIA setup). The volume is
a snapshot of the driver userspace libraries; it does **not** update itself when
the host driver changes. If the two get out of sync, Wolf logs

```
nvcodec plugin.c: Failed to init cuda, cuInit ret: 0x323: CUDA_ERROR_SYSTEM_DRIVER_MISMATCH
Using h264 encoder: x264
```

and falls back to software encoding. Rebuild the volume from the current driver:

```bash
NV_VERSION=$(cat /sys/module/nvidia/version)
curl -fsSL https://raw.githubusercontent.com/games-on-whales/gow/master/images/nvidia-driver/Dockerfile \
  | docker build -t gow/nvidia-driver:latest -f - --build-arg NV_VERSION="$NV_VERSION" .

cd /home/p/gow
docker compose -f docker-compose.yaml down
docker volume rm nvidia-driver-vol
docker volume create nvidia-driver-vol
cid=$(docker create --mount source=nvidia-driver-vol,destination=/usr/nvidia gow/nvidia-driver:latest sh)
docker rm "$cid"
docker compose -f docker-compose.yaml up -d
```

`docker create` populates the volume from the image; the temporary container is
not started and can be removed immediately. Verify with:

```bash
docker run --rm -v nvidia-driver-vol:/usr/nvidia --entrypoint sh \
  ghcr.io/games-on-whales/wolf:sha-f545ac9 -c 'ls -l /usr/nvidia/lib/libcuda.so.1'
docker logs gow-wolf-1 2>&1 | grep 'Using h26'
```

The last command should say `Using h264 encoder: nvcodec`.

## Second Wolf instance (two Moonlight windows on one PC)

`docker-compose.yaml` also runs `wolf2` — a second Wolf on custom ports
(HTTP 47990, HTTPS 47985, RTSP 48011) with its own state in `/etc/wolf2`,
dedicated to the VLC window. It exists because one Wolf cannot stream two
sessions from the same client IP: Wolf matches control connections by client
IP as a fallback (it advertises GfeVersion 3.23, so Moonlight clients ignore
the per-session ENET secret that would disambiguate), and two Moonlight
windows on one Windows PC then collide with `EVP_DecryptFinal_ex failed`
spam and dead input on the second session.

Rules: the Steam window connects to wolf1 (default ports), the VLC window to
`192.168.0.216:47990`. Never run two apps from one window (wolf1 still lists
VLC). Details, ports table and rollback: `../wolf2/README.md` and
`../backups/ROLLBACK.md`.

## If something goes wrong

- Restore the previous config: copy a file from `backups/` to
  `/etc/wolf/cfg/config.toml` (or `cp` it in with a helper container) and
  `docker compose -f /home/p/gow/docker-compose.yaml restart wolf`.
- `backtrace.*.dump` files in `/etc/wolf/cfg` are crash dumps, safe to delete.
- `bind: Address already in use` in the Wolf logs means a second Wolf instance
  is running (or a stale one holds ports 47984/47989/48010/47999). Stop it
  before starting this stack; otherwise Wolf crash-loops.
- `sway: ... legacy_drm_handle_device: Assertion 'wl->drm_render_name == NULL'
  failed` is upstream bug gst-wayland-display#77 (the compositor advertises two
  `wl_drm` globals and Sway 1.11+ aborts on the second). `docker-compose.yaml`
  therefore pins the `wolf:sha-f545ac9` test build (games-on-whales/wolf#567),
  which contains the fix. Move back to `wolf:stable` when it is fixed there.
  `[defaults].startup_delay` is a leftover knob from debugging this; it is 0
  and not needed with the fixed image.
- `config_version` is now **8**: the pinned image migrated the file and
  prepended its new `vulkanh264enc`/`vulkanh265enc`/`vulkanav1enc` encoders.
  Those crash inside `libgstvulkan` (especially with concurrent sessions), so
  `base.toml` keeps the v8 defaults but drops the Vulkan encoders. Wolf then
  logs `Using h264 encoder: nvcodec` / `h265 encoder: nvcodec`.
  If you update the Wolf image and see `Using h264 encoder: vulkan` again,
  re-check `base.toml` for re-added `plugin_name = 'vulkan'` entries.
- Crash dumps produced during debugging were moved to `backups/crash-dumps/`.

## Note

`config_version = 7` must stay in `base.toml`; do not let Wolf rewrite the file
while you are editing `apps.toml`. Wolf itself only writes `paired_clients` when
a new client pairs.
