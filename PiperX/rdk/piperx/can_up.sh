#!/bin/bash
# Bring up the USB-CAN adapter (candleLight gs_usb) used by the PiperX arm.
# Idempotent: safe to re-run. Piper firmware runs at 1 Mbit/s.
set -u
IFACE="${1:-can1}"
BITRATE="${2:-1000000}"

if ! ip link show "$IFACE" >/dev/null 2>&1; then
  echo "ERROR: $IFACE not found. Is the USB-CAN adapter plugged in?"
  echo "Available CAN interfaces:"; ip -brief link show type can
  exit 1
fi
DRV=$(ethtool -i "$IFACE" 2>/dev/null | awk -F': ' '/driver/{print $2}')
if [ "$DRV" != "gs_usb" ]; then
  echo "WARNING: $IFACE driver=$DRV (expected gs_usb = USB-CAN adapter). Check mapping."
fi

sudo ip link set "$IFACE" down 2>/dev/null
sudo ip link set "$IFACE" type can bitrate "$BITRATE" restart-ms 100
sudo ip link set "$IFACE" up
ip -brief link show "$IFACE"
STATE=$(ip -d link show "$IFACE" | grep -o 'can state [A-Z-]*')
echo "$IFACE driver=$DRV bitrate=$BITRATE $STATE"
