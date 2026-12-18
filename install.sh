#!/bin/sh
# Build and install thunderbolt-net-apple-m5 with DKMS for the running kernel, plus its module settings.
# Needs: dkms and the headers of the exact running kernel. Run as root or with sudo.
set -eu
NAME=thunderbolt-net-apple-m5
VERSION=$(cat "$(dirname "$0")/VERSION")
SRC=/usr/src/$NAME-$VERSION
SUDO=; [ "$(id -u)" = 0 ] || SUDO=sudo
[ -d "/lib/modules/$(uname -r)/build" ] || { echo "Install the headers for kernel $(uname -r) first (linux-headers / linux-headers-\$(uname -r))." >&2; exit 1; }
command -v dkms >/dev/null || { echo "Install dkms first." >&2; exit 1; }
$SUDO rm -rf "$SRC"
$SUDO mkdir -p "$SRC"
$SUDO cp -r "$(dirname "$0")"/dkms.conf "$(dirname "$0")"/Makefile "$(dirname "$0")"/src "$(dirname "$0")"/VERSION "$SRC"/
$SUDO dkms remove "$NAME/$VERSION" --all >/dev/null 2>&1 || true
$SUDO dkms add "$NAME/$VERSION"
$SUDO dkms install "$NAME/$VERSION" -k "$(uname -r)"
$SUDO install -m 644 "$(dirname "$0")/packaging/thunderbolt-net-apple-m5.conf" /etc/modprobe.d/thunderbolt-net-apple-m5.conf
echo
echo "Installed. Load it now with:  sudo modprobe -r thunderbolt_net && sudo modprobe thunderbolt_net"
echo "If the link does not come back, unplug and replug the Thunderbolt cable."
