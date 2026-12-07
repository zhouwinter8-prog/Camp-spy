#!/usr/bin/env bash
set -euo pipefail
if ps -ef | grep -iE 'run_dog\.py|teach_play\.py|teach_record\.py|rdk_home\.py' | grep -v grep >/dev/null; then
  echo "ERROR: CAN control process is running. Stop it first before restoring."
  exit 2
fi
rm -rf ~/piperx/follow
tar -xzf ~/piperx/backups/GOLDEN_20261207_0847.tar.gz -C ~/piperx
(cd ~/piperx && sha256sum -c ~/piperx/backups/GOLDEN_20261207_0847.sha256 --quiet)
echo "RESTORE_OK: 100% byte-for-byte verified against GOLDEN_20261207_0847"
