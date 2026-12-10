# Rollback instructions — two-Wolf setup (2026-12-08)

## Backups taken

| Backup | Restores |
|---|---|
| `docker-compose.yaml.20261208-174249` | compose file before the `wolf2` service was added |
| `gow-project.20261208-174249.tar.gz` | entire `/home/p/git/gow` project dir (configs, images, build.py) as of before the change |
| `etc-wolf-cfg-icons.20261208-174249.tar.gz` | `/etc/wolf/cfg` (config.toml, key.pem, cert.pem) + `/etc/wolf/icons` |
| `etc-wolf-state.20261208-174249/` | full copy of `/etc/wolf` including all client app-state folders (5.7 GB) |

## Full rollback (back to single Wolf)

```bash
# 1. stop both
cd /home/p/git/gow
docker compose down

# 2. restore the original compose file
cp backups/docker-compose.yaml.20261208-174249 docker-compose.yaml

# 3. (optional) restore Wolf config + state from backup:
sudo rm -rf /etc/wolf
sudo cp -a backups/etc-wolf-state.20261208-174249 /etc/wolf
#   or, via a helper container if you don't want sudo:
#   docker run --rm -v /etc/wolf:/wolf -v /home/p/git/gow/backups:/bk:ro \
#     alpine sh -c "rm -rf /wolf/* && cp -a /bk/etc-wolf-state.20261208-174249/. /wolf/"

# 4. leave the wolf2 state dir in place or delete it
sudo rm -rf /etc/wolf2

# 5. start the original stack
docker compose up -d
```

## Just disable wolf2 (keep everything installed)

```bash
cd /home/p/git/gow && docker compose stop wolf2
docker compose rm -f wolf2
# remove the wolf2: block from docker-compose.yaml to make it permanent
```

## Re-pair clients if you restored /etc/wolf/cfg

If you restored the state copy, the installed config reverts to the one from
17:42 — pairings made after that time must be re-done from Moonlight.
