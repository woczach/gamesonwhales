#!/bin/bash
set -e

# Docker creates the destination parents of bind/volume mounts as root, and the
# base image's 10-setup_user.sh only chowns $HOME itself (not recursively). When
# the steam-library volume is mounted over ~/.local/share/Steam/steamapps, the
# freshly created ~/.local/share/Steam tree ends up root-owned and Steam (which
# runs as $PUID) dies instantly with:
#   mkdir: cannot create directory '~/.local/share/Steam/ubuntu12_32':
#   Permission denied
# Chown the Steam tree (including the mounted volume) before the app starts.
# The guard skips the recursive chown once the tree is already app-owned.

PUID="${PUID:-1000}"
PGID="${PGID:-1000}"
steam_root="${HOME}/.local/share/Steam"
steamapps="${steam_root}/steamapps"

if [ ! -d "$steam_root" ]; then
    mkdir -p "$steam_root"
fi

needs_chown=0
if [ "$(stat -c %u "$steam_root")" != "$PUID" ]; then
    needs_chown=1
fi
# The mounted volume root is checked separately: the Steam tree can be app-owned
# while a freshly recreated steam-library volume is still root-owned.
if [ -d "$steamapps" ] && [ "$(stat -c %u "$steamapps")" != "$PUID" ]; then
    needs_chown=1
fi

if [ "$needs_chown" = 1 ]; then
    gow_log "Fixing Steam tree ownership (uid=$PUID gid=$PGID)"
    chown -R "$PUID:$PGID" "$steam_root"
else
    gow_log "Steam tree already owned by the app user, nothing to do"
fi

gow_log "DONE"
