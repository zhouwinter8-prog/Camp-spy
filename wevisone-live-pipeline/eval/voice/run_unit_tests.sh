#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -m unittest tests.test_asr tests.test_voice -v 2>&1 | tee eval/voice/unit-tests.log
