# Games on Whales — this host's Wolf deployment

Everything needed to bring this machine back to a working **two-Wolf Moonlight
streaming host** after a reinstall: compose file, Wolf configs, custom app
images, icons and the install script.

```
Windows PC, Moonlight window "Steam"  --->  wolf1  (ports 47989/47984)  ---> Steam, Firefox, FreeCAD, Bambu
Windows PC, Moonlight window "VLC"    --->  wolf2  (ports 47990/47985)  ---> VLC
```

Two instances exist because a single Wolf cannot serve two sessions from the
same client IP (detail and the exact mechanism: [`wolf2/README.md`](wolf2/README.md)).

## Layout

| Path | What it is |
|---|---|
| `docker-compose.yaml` | the `wolf` + `wolf2` services (pinned Wolf image, devices, ports) |
| `bootstrap.sh` | fresh-host install: driver volume, images, configs, `compose up` |
| `wolf/` | wolf1 config source: `apps.toml`, `base.toml`, `build.py`, icons, custom images |
| `wolf2/` | wolf2 config generator (`generate_config.py`) and its README |
| `stop-ui-commands.txt` | how to run the host headless (stop KDE, keep Wolf) |
| `host/strip-desktop.sh` | remove the host desktop/GUI/host-gaming stack (headless server) |
| `backups/` | rollback material, **not tracked**: only `ROLLBACK.md` is in git |

Sub-documents: [`wolf/README.md`](wolf/README.md) (config model, per-app notes,
encoder/driver troubleshooting), [`wolf2/README.md`](wolf2/README.md) (ports,
why the second instance exists), [`backups/ROLLBACK.md`](backups/ROLLBACK.md)
(how to go back to a single Wolf).

## Fresh host, from zero

Prerequisites:

- CachyOS/Arch with the NVIDIA driver installed (`nvidia-smi` works) and the
  `nvidia-utils` userspace matching it
- Docker with the user in the `docker` group, `systemctl enable --now docker`
- Python ≥ 3.11 (`tomllib`), `curl`
- the host user/paths the apps expect: `/home/p`, `/home/p/git`,
  `/home/p/remote`, `/home/p/.local/share/Steam`

```bash
git clone git@github.com:woczach/gamesonwhales.git /home/p/git/gow
cd /home/p/git/gow
./bootstrap.sh                 # ~15 min on a cold cache (AppImage images)
```

`bootstrap.sh` creates the external `nvidia-driver-vol` from the running driver,
builds `gow/vlc`, `gow/freecad`, `gow/bambustudio`, installs `/etc/wolf` and
`/etc/wolf2`, then starts the stack. It is idempotent and never deletes client
app state; `--skip-images` and `--no-start` short-circuit slow steps.

After that, pair once from Moonlight (the hosts need a fresh pairing because
the host TLS identity is not in the repo, see below):

1. Steam window → host `192.168.0.216`, default ports.
2. VLC window → host `192.168.0.216:47990`.
3. For each: open `http://<host>:47989/pin/#<PIN>` (wolf1) or
   `http://<host>:47990/pin/#<PIN>` (wolf2) and enter the PIN Moonlight shows.

To make the host boot headless (no KDE on the GPU), follow
[`stop-ui-commands.txt`](stop-ui-commands.txt).

## Everyday changes

The generated `config.toml` files are committed as a record of the working
state, but you never edit them by hand.

```bash
# add/remove/change an app in Moonlight:
$EDITOR wolf/apps.toml
cd wolf && ./build.py --install --restart

# wolf2 (VLC window):
cd wolf2 && ./generate_config.py --install
cd .. && docker compose restart wolf2

# custom app image changed (Dockerfile / startup-app.sh):
cd wolf/vlc && docker build -t gow/vlc:3.0.24 .
```

`wolf/build.py` merges `base.toml` + `apps.toml`, validates the result, backs
up the installed config and writes it through a throwaway root container
(docker group access is enough, no sudo). Both generators prefer the
**installed** config as their base, so pairings and the host uuid survive
regeneration.

## What is not in the repo

| Missing | Consequence |
|---|---|
| `/etc/wolf/cfg/key.pem`, `cert.pem` (wolf1/wolf2 host identity) | clients must pair again after a reinstall |
| `/etc/wolf/<client-id>/*`, `/etc/wolf2/<client-id>/*` | per-app home folders (Steam prefix, Firefox profile, FreeCAD/Bambu settings) start empty |
| `/home/p/.local/share/Steam`, `/home/p/remote`, `/home/p/git` | host data, mounted into the apps |
| `backups/` (5.7 GB of `/etc/wolf` snapshots) | rollback snapshots, host-specific |

Restoring `key.pem`/`cert.pem` from a backup before starting Wolf keeps the
existing pairings; otherwise re-pairing is a two-minute job.

Client **certificates** in the configs are the Moonlight clients' public certs
(`client_cert`), not secrets. No private key is committed.

## Gotchas that keep this working

- **Pinned Wolf image** `ghcr.io/games-on-whales/wolf:sha-f545ac9`: the test
  build for games-on-whales/wolf#567 (duplicate `wl_drm` global → Sway abort on
  NVIDIA). Move back to `:stable` once the fix lands there. `build.py` reads the
  tag from `docker-compose.yaml`, so change it in one place.
- **`nvidia-driver-vol` is a snapshot** of the driver userspace. After a driver
  update Wolf silently falls back to the `x264` encoder; rebuild the volume
  (recipe in `wolf/README.md`). `bootstrap.sh` warns when the versions differ.
- **Vulkan encoders are stripped** by `build.py` (`libgstvulkan` crashes);
  Wolf must log `Using h264 encoder: nvcodec`.
- **Steam is isolated**: the app has no host mounts, so it never shares a
  prefix with a host Steam. Games live in the container home under
  `/etc/wolf/<client-id>/Steam`. Never launch two apps from one Moonlight
  window.
- **Wolf rewrites `config.toml`** (formatting only) when it starts; re-running
  `build.py` normalises it again. That is expected, not a conflict.
