# Steam image = upstream GOW Steam + one cont-init hook that fixes ownership of
# the Steam tree. The steam-library volume is mounted over
# ~/.local/share/Steam/steamapps, and Docker creates the parent directories as
# root in the per-client state folder; the upstream entrypoint chowns only
# $HOME itself, so Steam (uid $PUID) dies on startup with
# "mkdir: cannot create directory '~/.local/share/Steam/ubuntu12_32':
# Permission denied". See 20-chown-steam.sh.
FROM ghcr.io/games-on-whales/steam:fedora

COPY 20-chown-steam.sh /etc/cont-init.d/20-chown-steam.sh
