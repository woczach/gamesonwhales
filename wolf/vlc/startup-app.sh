#!/bin/bash
set -e

source /opt/gow/bash-lib/utils.sh
source /opt/gow/launch-comp.sh

gow_log "Starting VLC"
# --no-qt-privacy-ask skips the first-run network/privacy dialog.
launcher /usr/bin/vlc --no-qt-privacy-ask
