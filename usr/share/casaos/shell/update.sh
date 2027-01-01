#!/bin/sh
# Pi Deploy: always use the systemd-less CasaOS updater.
exec /usr/local/lib/pideploy/casaos-update.sh "$@"
