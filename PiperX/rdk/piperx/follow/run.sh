#!/bin/bash
# 统一入口：带上 mediapipe 的 PYTHONPATH
export PYTHONPATH=$HOME/piperx/pylibs2
cd $HOME/piperx/follow
exec python3 "$@"
