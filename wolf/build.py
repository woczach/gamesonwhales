#!/usr/bin/env python3
"""
Generate a Wolf instance's config.toml from:
  - the installed/live config head : host settings, paired clients, GStreamer
    pipelines (pairings and the instance uuid survive regeneration)
  - <instance>/apps.toml            : the compact list of apps shown in
    Moonlight, plus the Wolf UI "shared" profile used for cooperative lobbies

Three instances share this generator (wolf2/ and wolf3/ contain thin
wrappers that pass --instance):

    cd wolf   && ./build.py --install --restart            # wolf  = "gry"
    cd wolf2  && ./build.py --install --restart            # wolf2 = "media"
    cd wolf3  && ./build.py --install --restart            # wolf3 = "utilities"

Usage:
    ./build.py                      # build ./config.toml and validate it
    ./build.py --install            # also copy it to <cfg_dir>/config.toml
    ./build.py --install --restart  # ...and restart the instance's container
    ./build.py --print              # print the generated config to stdout
    ./build.py --instance wolf2 ... # operate on another instance

Installing uses a short-lived root container, so it needs no sudo: the
docker group alone is enough to write the root-owned config file.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tomllib
import uuid

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent

INSTANCES = {
    # Name shown in Moonlight is the instance's hostname.
    "wolf": {
        "dir": REPO / "wolf",
        "cfg_dir": "/etc/wolf/cfg",
        "service": "wolf",
        "hostname": "gry",
    },
    "wolf2": {
        "dir": REPO / "wolf2",
        "cfg_dir": "/etc/wolf2/cfg",
        "service": "wolf2",
        "hostname": "media",
    },
    "wolf3": {
        "dir": REPO / "wolf3",
        "cfg_dir": "/etc/wolf3/cfg",
        "service": "wolf3",
        "hostname": "utilities",
    },
}

WOLF1_CFG = REPO / "wolf" / "config.toml"
COMPOSE_FILE = REPO / "docker-compose.yaml"


def wolf_image() -> str:
    """The Wolf image from docker-compose.yaml; also used for the throwaway
    root container that installs the config, so both always match."""
    for line in COMPOSE_FILE.read_text().splitlines():
        if line.startswith("    image:") and "games-on-whales/wolf" in line:
            return line.split("image:", 1)[1].strip()
    raise ValueError(f"no wolf image found in {COMPOSE_FILE}")


WOLF_IMAGE = wolf_image()

# HostConfig presets. All apps also get IpcMode host + the device cgroup rules
# used by the Games on Whales images for input/DRM devices.
DEVICE_RULES = ["c 13:* rmw", "c 244:* rmw"]
CAPS = {
    "minimal": {
        "CapAdd": ["NET_RAW", "MKNOD", "NET_ADMIN"],
    },
    "elevated": {
        "CapAdd": ["NET_RAW", "MKNOD", "NET_ADMIN", "SYS_ADMIN", "SYS_NICE"],
    },
    "unconfined": {
        "CapAdd": ["SYS_ADMIN", "SYS_NICE", "SYS_PTRACE", "NET_RAW", "MKNOD", "NET_ADMIN"],
        "SecurityOpt": ["seccomp=unconfined", "apparmor=unconfined"],
    },
}

TEST_BALL_ICON = (
    "https://raw.githubusercontent.com/games-on-whales/wolf/refs/heads/stable/"
    "docs/images/test_ball_icon.png"
)


def toml_str(value: str) -> str:
    """A TOML string literal for arbitrary text."""
    if "\n" in value:
        if "'''" in value:
            raise ValueError("value cannot contain a triple single quote")
        return "'''" + value + "'''"
    return json.dumps(value)


def toml_array(values) -> str:
    if not values:
        return "[]"
    rendered = [toml_str(v) for v in values]
    one_line = "[ " + ", ".join(rendered) + " ]"
    if len(one_line) <= 100:
        return one_line
    body = "".join(f"    {v},\n" for v in rendered)
    return "[\n" + body + "]"


def base_create_json(app: dict, defaults: dict) -> str:
    preset = app["caps"]
    host = {
        "IpcMode": "host",
        "Privileged": False,
        "CapAdd": CAPS[preset]["CapAdd"],
        "DeviceCgroupRules": DEVICE_RULES,
    }
    if "SecurityOpt" in CAPS[preset]:
        host["SecurityOpt"] = CAPS[preset]["SecurityOpt"]
    if "nofile" in app:
        if preset != "unconfined":
            raise ValueError(f'{app["title"]}: nofile requires caps = "unconfined"')
        host["Ulimits"] = [{"Name": "nofile", "Hard": app["nofile"], "Soft": app["nofile"]}]
    if "network" in app:
        host["NetworkMode"] = app["network"]

    body = {"HostConfig": host}

    # Sway aborts on startup (wlr wayland backend, legacy wl_drm assertion) if it
    # attaches to the virtual display in the first few hundred ms. Give the
    # parent compositor a moment to finish advertising its globals.
    delay = app.get("startup_delay", defaults.get("startup_delay", 0))
    if delay:
        body["Entrypoint"] = ["/bin/sh", "-c", f"sleep {delay}; exec /entrypoint.sh"]

    return json.dumps(body, indent=2)


def render_app(app: dict, defaults: dict) -> str:
    for key in ("title", "image", "name", "icon", "caps"):
        if not app.get(key):
            raise ValueError(f'app is missing "{key}": {app}')
    if app["caps"] not in CAPS:
        raise ValueError(f'{app["title"]}: unknown caps "{app["caps"]}"')

    env = list(defaults.get("env", []))
    env += app.get("env_extra", [])
    start_vc = app.get("start_virtual_compositor", defaults.get("start_virtual_compositor", True))

    out = []
    if app.get("note"):
        out.append(f"# {app['note']}")
    out += [
        "[[profiles.apps]]",
        f"title = {toml_str(app['title'])}",
        f"icon_png_path = {toml_str(app['icon'])}",
        f"start_virtual_compositor = {'true' if start_vc else 'false'}",
        "",
        "[profiles.apps.runner]",
        'type = "docker"',
        f"name = {toml_str(app['name'])}",
        f"image = {toml_str(app['image'])}",
        "devices = []",
        "ports = []",
        f"mounts = {toml_array(app.get('mounts', []))}",
        f"env = {toml_array(env)}",
        f"base_create_json = {toml_str(base_create_json(app, defaults))}",
        "",
    ]
    return "\n".join(out)


def render_test_ball() -> str:
    run_cmd = "sh -c \"while :; do echo 'running...'; sleep 10; done\""
    return "\n".join(
        [
            "# Diagnostic GStreamer pipeline, handy for testing the encoder/network.",
            "[[profiles.apps]]",
            'title = "Test ball"',
            f"icon_png_path = {toml_str(TEST_BALL_ICON)}",
            "start_virtual_compositor = false",
            "start_audio_server = false",
            "",
            "[profiles.apps.runner]",
            'type = "process"',
            f"run_cmd = {toml_str(run_cmd)}",
            "",
            "[profiles.apps.video]",
            "source = '''videotestsrc pattern=ball flip=true is-live=true !",
            "video/x-raw, framerate={fps}/1",
            "'''",
            "",
            "[profiles.apps.audio]",
            "source = 'audiotestsrc wave=ticks is-live=true'",
            "",
        ]
    )


def strip_vulkan_encoders(text: str) -> str:
    """
    Drop the Vulkan encoder blocks that newer Wolf images insert by default.
    vulkanh264enc/vulkanh265enc crash inside libgstvulkan (SIGSEGV), while
    nvcodec is stable. Also used to keep a freshly migrated live config clean.
    """
    lines = text.splitlines(keepends=True)
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped == "[gstreamer.video.defaults.vulkan]":
            i += 1
            while i < len(lines) and not lines[i].lstrip().startswith("["):
                i += 1
            continue
        if line.lstrip().startswith("[[gstreamer.video.") and line.rstrip().endswith("encoders]]"):
            j = i + 1
            while j < len(lines) and not lines[j].lstrip().startswith("[["):
                j += 1
            block = "".join(lines[i:j])
            if "plugin_name = 'vulkan'" in block or any(
                name in block for name in ("vulkanh264enc", "vulkanh265enc", "vulkanav1enc")
            ):
                i = j
                continue
            out.extend(lines[i:j])
            i = j
            continue
        out.append(line)
        i += 1
    return "".join(out)


PAIRED_CLIENTS = re.compile(r"^\[\[paired_clients\]\]$", re.MULTILINE)
PROFILES_HEADER = re.compile(r"^\[\[profiles\]\]$", re.MULTILINE)
HOSTNAME_LINE = re.compile(r"^hostname = .*$", re.MULTILINE)
UUID_LINE = re.compile(r"^uuid = '[0-9a-f-]+'$", re.MULTILINE)


def read_head(instance: dict) -> str:
    """
    Return the non-profile part of the instance's config (host settings, paired
    clients, GStreamer pipelines). Prefer the installed config so clients
    paired after the last build (and the instance uuid) are not lost. New
    instances seed from wolf1's generated config; wolf1 seeds from base.toml.
    The instance hostname is always enforced.
    """
    hostname = instance["hostname"]
    live = pathlib.Path(instance["cfg_dir"]) / "config.toml"

    if live.exists():
        text = live.read_text()
        match = PROFILES_HEADER.search(text)
        if match:
            text = text[: match.start()].rstrip() + "\n"
        else:
            text = text.rstrip() + "\n"
    else:
        base = instance["dir"] / "base.toml"
        if base.exists():
            text = base.read_text().rstrip() + "\n"
        else:
            text = WOLF1_CFG.read_text()
            # Everything before paired_clients: config_version, hostname, uuid,
            # gstreamer pipelines. New instances get fresh pairings and a fresh
            # uuid (Moonlight identifies hosts by uuid).
            match = PAIRED_CLIENTS.search(text)
            if not match:
                raise ValueError("no [[paired_clients]] section found in wolf1 config")
            text = text[: match.start()].rstrip() + "\n"
            text = UUID_LINE.sub(f"uuid = '{uuid.uuid4()}'", text, count=1)

    text = strip_vulkan_encoders(text)
    if not HOSTNAME_LINE.search(text):
        raise ValueError(f"no hostname line found in {instance['cfg_dir']} head")
    text = HOSTNAME_LINE.sub(f"hostname = {toml_str(hostname)}", text, count=1)
    return text


def build(instance: dict) -> str:
    apps_file = instance["dir"] / "apps.toml"
    cfg = tomllib.loads(apps_file.read_text())
    base = read_head(instance).rstrip()
    defaults = cfg.get("defaults", {})
    apps = cfg.get("app", [])
    if not apps:
        raise ValueError(f"{apps_file.name} defines no [[app]] blocks")

    titles = [a.get("title") for a in apps] + ["Test ball"]
    if len(titles) != len(set(titles)):
        raise ValueError(f"duplicate app titles: {titles}")

    profile_id = cfg.get("profile_id", "moonlight-profile-id")
    profile_name = cfg.get("profile_name", "")
    shared_profile_id = cfg.get("shared_profile_id", "")
    shared_profile_name = cfg.get("shared_profile_name", "")

    def render_profile(pid: str, pname: str, profile_apps: list) -> list[str]:
        chunks = ["[[profiles]]", f"id = {toml_str(pid)}"]
        if pname:
            chunks.append(f"name = {toml_str(pname)}")
        chunks.append("")
        for app in profile_apps:
            chunks.append(render_app(app, defaults))
        return chunks

    chunks = [base, "", "#" + "=" * 77, "# Profiles (generated from apps.toml)", "#" + "=" * 77, ""]
    moonlight_apps = [a for a in apps if a.get("moonlight", True)]
    if not moonlight_apps:
        raise ValueError(f"{apps_file.name} defines no Moonlight tiles (all apps have moonlight = false)")
    chunks += render_profile(profile_id, profile_name, moonlight_apps)

    shared_apps = [a for a in apps if a.get("shared", True)]
    if shared_profile_id and shared_apps:
        chunks += [""] + render_profile(shared_profile_id, shared_profile_name, shared_apps)

    if cfg.get("include_test_ball", True):
        chunks.append(render_test_ball())

    return "\n".join(chunks).rstrip() + "\n"


def validate(text: str, expected_apps: int, shared_profile_id: str = "", expected_shared_apps: int = 0) -> None:
    data = tomllib.loads(text)
    profiles = data.get("profiles", [])
    moonlight = [p for p in profiles if p.get("id") == "moonlight-profile-id"]
    if len(moonlight) != 1:
        raise ValueError(f"expected exactly one moonlight-profile-id profile, got {len(moonlight)}")
    got = len(moonlight[0].get("apps", []))
    if got != expected_apps:
        raise ValueError(f"expected {expected_apps} apps in Moonlight profile, got {got}")
    for profile in profiles:
        for app in profile.get("apps", []):
            runner = app.get("runner", {})
            if runner.get("type") not in ("docker", "process"):
                raise ValueError(f'{app.get("title")}: invalid runner')
            if not app.get("title"):
                raise ValueError("app without title")
    if shared_profile_id:
        shared = [p for p in profiles if p.get("id") == shared_profile_id]
        if len(shared) != 1:
            raise ValueError(f"expected exactly one {shared_profile_id!r} profile, got {len(shared)}")
        got_shared = len(shared[0].get("apps", []))
        if got_shared != expected_shared_apps:
            raise ValueError(
                f"expected {expected_shared_apps} apps in {shared_profile_id!r} profile, got {got_shared}"
            )
    if "gstreamer" not in data:
        raise ValueError("gstreamer section missing from the config head")


def install(text: str, instance: dict) -> None:
    backups = instance["dir"] / "backups"
    backups.mkdir(exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    cfg = pathlib.Path(instance["cfg_dir"]) / "config.toml"
    if cfg.exists():
        backup = backups / f"config.toml.{stamp}"
        shutil.copy2(cfg, backup)
        print(f"backed up installed config -> {backup}")

    if subprocess.run(["docker", "image", "inspect", WOLF_IMAGE], capture_output=True).returncode:
        subprocess.run(["docker", "pull", WOLF_IMAGE], check=True)
    subprocess.run(
        [
            "docker", "run", "--rm",
            "--entrypoint", "sh",
            "-v", f"{instance['cfg_dir']}:/cfg",
            "-v", f"{instance['dir']}:/src:ro",
            WOLF_IMAGE,
            "-c", "cp /src/config.toml /cfg/config.toml",
        ],
        check=True,
    )
    print(f"installed -> {instance['cfg_dir']}/config.toml")


def restart(instance: dict) -> None:
    subprocess.run(
        ["docker", "compose", "-f", str(COMPOSE_FILE), "restart", instance["service"]],
        check=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--instance", choices=sorted(INSTANCES), default="wolf",
                        help="which Wolf instance to operate on (default: wolf)")
    parser.add_argument("--install", action="store_true", help="copy the result to <cfg_dir>/config.toml")
    parser.add_argument("--restart", action="store_true", help="restart the instance's container")
    parser.add_argument("--print", dest="print_config", action="store_true", help="print generated config")
    args = parser.parse_args()

    if args.restart and not args.install:
        parser.error("--restart must be combined with --install")

    instance = INSTANCES[args.instance]
    apps_file = instance["dir"] / "apps.toml"
    out = instance["dir"] / "config.toml"

    try:
        cfg = tomllib.loads(apps_file.read_text())
        text = build(instance)
        app_list = cfg.get("app", [])
        count = sum(1 for a in app_list if a.get("moonlight", True))
        count += 1 if cfg.get("include_test_ball", True) else 0
        shared_profile_id = cfg.get("shared_profile_id", "")
        shared_count = sum(1 for a in app_list if a.get("shared", True))
        validate(text, count, shared_profile_id, shared_count)
    except (ValueError, KeyError, tomllib.TOMLDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.print_config:
        print(text)
        return 0

    out.write_text(text)
    data = tomllib.loads(text)
    print(f"built {out}")
    print(f"hostname: {data['hostname']}  instance: {args.instance}")
    for profile in data["profiles"]:
        apps = profile["apps"]
        print(f"profile: {profile['id']}  apps: {len(apps)}")
        for app in apps:
            runner = app["runner"]
            what = runner.get("image") or runner.get("run_cmd")
            print(f"  - {app['title']:<20} {what}")

    if args.install:
        install(text, instance)
    if args.restart:
        restart(instance)
    return 0


if __name__ == "__main__":
    sys.exit(main())
