#!/usr/bin/env python3
"""
Generate wolf2's config.toml (the second Wolf instance, dedicated to the VLC
window on the Windows PC).

One Wolf instance cannot stream two sessions from the same client IP: Wolf
matches control connections by a per-session secret, falling back to client IP.
Wolf advertises GfeVersion 3.23, which makes the Moonlight client ignore the
secret (it only reads it for GFE >= 5), so every control connection falls back
to IP matching and two windows on one PC collide (EVP_DecryptFinal_ex failed).
Running one Wolf per Moonlight window sidesteps this.

Usage:
    ./generate_config.py            # write ./config.toml and validate it
    ./generate_config.py --install  # ...and copy it to /etc/wolf2/cfg/
"""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys
import tomllib
import uuid

HERE = pathlib.Path(__file__).resolve().parent
WOLF1_CFG = HERE.parent / "wolf" / "config.toml"
OUT = HERE / "config.toml"
WOLF2_CFG_DIR = "/etc/wolf2/cfg"
WOLF2_CFG = f"{WOLF2_CFG_DIR}/config.toml"
WOLF_IMAGE = "ghcr.io/games-on-whales/wolf:sha-f545ac9"

PAIRED_CLIENTS = re.compile(r"^\[\[paired_clients\]\]$", re.MULTILINE)
PROFILES_HEADER = re.compile(r"^\[\[profiles\]\]$", re.MULTILINE)

# The only app wolf2 serves. Same block as wolf1's VLC, but a distinct
# container-name prefix so both Wolfs (which share the docker socket) never
# generate colliding container names.
VLC_PROFILE = '''\
# VLC media player; host ~/remote is mounted read-only at ~/remote
[[profiles]]
id = "moonlight-profile-id"

[[profiles.apps]]
title = "VLC"
icon_png_path = "icons/vlc.png"
start_virtual_compositor = true

[profiles.apps.runner]
type = "docker"
name = "Wolf2VLC"
image = "gow/vlc:3.0.24"
devices = []
ports = []
mounts = [ "/home/p/remote:/home/retro/remote:ro" ]
env = [ "RUN_SWAY=1", "GOW_REQUIRED_DEVICES=/dev/input/* /dev/dri/* /dev/nvidia*" ]
base_create_json = \'\'\'{
  "HostConfig": {
    "IpcMode": "host",
    "Privileged": false,
    "CapAdd": [
      "NET_RAW",
      "MKNOD",
      "NET_ADMIN"
    ],
    "DeviceCgroupRules": [
      "c 13:* rmw",
      "c 244:* rmw"
    ]
  }
}\'\'\'
'''


def read_head() -> str:
    """The non-profile part of wolf2's config (hostname/uuid, gstreamer,
    paired clients). Prefer the installed config so pairings and the uuid
    survive regeneration; seed from wolf1's config only on first build."""
    live = pathlib.Path(WOLF2_CFG)
    if live.exists():
        text = live.read_text()
        match = PROFILES_HEADER.search(text)
        if match:
            return text[: match.start()].rstrip() + "\n"

    text = WOLF1_CFG.read_text()

    # Everything before paired_clients: config_version, hostname, uuid,
    # gstreamer pipelines. wolf2 gets fresh pairings, so drop the list.
    match = PAIRED_CLIENTS.search(text)
    if not match:
        raise ValueError("no [[paired_clients]] section found in wolf1 config")
    head = text[: match.start()].rstrip() + "\n"

    # Moonlight identifies hosts by uuid; a duplicate would make Moonlight
    # treat both Wolfs as the same host. wolf2 gets its own.
    head = re.sub(r"^hostname = 'Wolf'$", "hostname = 'Wolf2'", head, count=1, flags=re.MULTILINE)
    head = re.sub(
        r"^uuid = '[0-9a-f-]+'$", f"uuid = '{uuid.uuid4()}'", head, count=1, flags=re.MULTILINE
    )
    if "hostname = 'Wolf2'" not in head:
        raise ValueError("could not rewrite hostname")
    return head


def build() -> str:
    return read_head() + "\n" + VLC_PROFILE


def install(text: str) -> None:
    subprocess.run(
        [
            "docker", "run", "--rm",
            "--entrypoint", "sh",
            "-v", f"{WOLF2_CFG_DIR}:/cfg",
            "-v", f"{HERE}:/src:ro",
            WOLF_IMAGE,
            "-c", "cp /src/config.toml /cfg/config.toml",
        ],
        check=True,
    )
    print(f"installed -> {WOLF2_CFG}")


def main() -> int:
    do_install = "--install" in sys.argv
    try:
        text = build()
        data = tomllib.loads(text)
        apps = data["profiles"][0]["apps"]
        assert len(apps) == 1 and apps[0]["title"] == "VLC", apps
        assert data["hostname"] == "Wolf2"
        # paired_clients may be present: they are preserved from the live
        # config on regeneration (Wolf writes them when a client pairs).
    except (ValueError, KeyError, AssertionError, tomllib.TOMLDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    OUT.write_text(text)
    print(f"built {OUT}")
    print(f"hostname: {data['hostname']}  uuid: {data['uuid']}")
    print(f"apps: {[a['title'] for a in apps]}  runner: {apps[0]['runner']['name']}")

    if do_install:
        install(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
