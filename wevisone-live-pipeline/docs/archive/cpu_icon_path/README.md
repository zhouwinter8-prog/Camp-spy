# 历史图标路径，仅用于溯源

icon_split.py 是原 CPU 连通块实现；jobs.py / vision.py 是移除其生产调用前的源码快照。历史 tests/test_icon_split.py 继续测试这里的纯函数，生产代码不导入。

tile_verify_once.py 是已经完成的旧云端诊断驱动，依赖已移除的生产 tile_batch，不可作为当前运行入口。切块及解析纯函数保留在 eval/diagnostics/tile_tools/，当前路径使用原帧 referring + 裁图核验。
