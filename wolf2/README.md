# Wolf2 — second Wolf instance (dedicated to the VLC window)

## Why this exists

One Wolf instance cannot stream two sessions from the same client IP.
Mechanism (confirmed in source, both sides):

1. Wolf advertises `GfeVersion = 3.23.0.74` in `/serverinfo`.
2. Moonlight clients only read Wolf's per-session ENET secret
   (`X-SS-Connect-Data`) when the server reports GFE **>= 5**, so they always
   send ENET connect data `0`.
3. Wolf's control handler therefore always falls back to matching the
   connection **by client IP**.
4. Two Moonlight windows on one Windows PC = same source IP = the second
   session's control channel gets mapped to the first session → its packets
   are decrypted with the wrong AES key → `[ENET] Unable to decrypt incoming
   packet: EVP_DecryptFinal_ex failed` spam → no working input.

One Wolf per Moonlight window sidesteps the fallback: each Wolf sees exactly
one client per IP. This is the same reason two clients from different IPs
already work on wolf1.

Upstream bug worth reporting: Wolf should either advertise GFE >= 5 or match
sessions without the IP fallback (games-on-whales/wolf).

## Layout

| File              | Purpose                                              |
|-------------------|------------------------------------------------------|
| `generate_config.py` | builds `config.toml` (like `../wolf/build.py`)    |
| `config.toml`     | generated output (this is what gets installed)       |
| `../docker-compose.yaml` | the `wolf2` service (custom ports)             |

`generate_config.py` seeds itself from wolf1's `config.toml` on the first
build (fresh hostname `Wolf2`, fresh uuid, no pairings). After that it reads
the **installed** `/etc/wolf2/cfg/config.toml` head so pairings and the uuid
survive regeneration — re-running it is safe.

## Ports

| wolf1 (Steam window) | wolf2 (VLC window) |
|----------------------|--------------------|
| HTTP   47989         | HTTP   47990       |
| HTTPS  47984         | HTTPS  47985       |
| Control UDP 47999    | Control UDP 48000  |
| RTSP   48010         | RTSP   48011       |
| Video base 48100     | Video base 48120   |
| Audio base 48200     | Audio base 48220   |

## Rebuilding / installing

```bash
cd /home/p/git/gow/wolf2
./generate_config.py --install
cd /home/p/git/gow && docker compose restart wolf2
```

## Windows client side (one-time)

In the **VLC Moonlight instance**:

1. Add host `192.168.0.216:47990` (moonlight-qt accepts `ip:port`).
2. Pair: open `http://192.168.0.216:47990/pin/#<PIN>` from the Wolf log and
   enter the PIN shown by Moonlight.
3. Launch VLC. The Steam instance stays on the default ports (wolf1).

## Rules to keep it working

- **Steam window → wolf1 only. VLC window → wolf2 only.** Never run two apps
  from the same Moonlight window, and don't launch VLC from the Steam window
  (wolf1 still lists VLC): a second same-IP session on one Wolf breaks again.
- Set the VLC window's codec to HEVC or H264 (AV1 encodes on CPU — software
  `aom` — same as wolf1).
- Both Wolfs share the GPU and NVENC; Steam + VLC together is fine.

## Rollback

See `/home/p/git/gow/backups/ROLLBACK.md`. Short version:

```bash
cd /home/p/git/gow && docker compose stop wolf2
```

or remove the `wolf2` service from `docker-compose.yaml` (restore the backup
copy) and `docker compose up -d`.
