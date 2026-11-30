# HUD 冻结修复验收

基线为 `5dcc922`，分支 `fix/hud-freeze`，工作区 `live-pipeline-hudfix`。
只修改 glasses 目录；未调用 Modal、未传 Mac、未合并或推送。

## 同脚本修前 / 修后

隔离 Xvfb `:97`、mock `18778`、模拟器 `28059`、独立 SDK state 目录。
mock 每 0.5 秒产生编号 PNG；待像素确认第一张编号帧出现后，连续采样
30 秒、每秒一张真实 Mono 截图，用世界层内七条二进制条纹读出帧号并比较
像素哈希。保留待命眨眼、录音、任务、演示标记及目标框以覆盖跨组重排。
日志计数包含本次启动及像素采样前的短暂热身。

| 指标 | 修前 baseline | 修后 fixed |
|---|---:|---:|
| 逐秒变化间隔 / 29 | 26 | 29 |
| 30 张截图中的不同画面 | 27 | 30 |
| 合成失败 | 12 | 0 |
| `removing from _widgets` 节点移除 | 359 | 0 |
| 最大控件数（含两个世界 Image） | 58（单 Image） | 64 |
| `/camera-displayed` 回执数（含热身） | 53 | 53 |

回执数量相同并不代表修前画面流畅；修后还断言截图解出的帧号严格递增。
修前初次复现完成后才修改 HUD 生产代码；最终对照使用归档的原始源码，
与修后使用同一 fixture 和脚本。早期采集尝试保留在 runtime 中，表中只取
`baseline/` 和 `fixed/`。

证据位于仓库根目录 `runtime/hud-freeze/`（本地运行产物，Git 忽略）：

- [修前录屏](../../../runtime/hud-freeze/baseline/hud.mp4)、[统计与逐秒帧号](../../../runtime/hud-freeze/baseline/stats.json)、[日志](../../../runtime/hud-freeze/baseline/simulator.log)
- [修后录屏](../../../runtime/hud-freeze/fixed/hud.mp4)、[统计与逐秒帧号](../../../runtime/hud-freeze/fixed/stats.json)、[日志](../../../runtime/hud-freeze/fixed/simulator.log)
- 两目录均保留 30 张原始截图、打包源码、包、mock 回执及进程退出记录。

## 实现

四个语义组各持有固定节点池：形象 13、输入 14、任务 14、演示 3。
它们直接挂在同一 board 下，省掉四个容器；动画只修改位置、尺寸、颜色和
隐藏状态，创建后不再换父节点或增删控件。覆盖所有有效状态及错误角标。

世界层改为两个相同位置、尺寸和亮度的 Image：隐藏层解码，画面和该帧的
目标框一起提交 `FusionRoot.requestPresentation()`，等待栅栏
`PresentationState.Presented` 后才发回执、释放旧资源并允许下一帧请求。
Pending 期间不重绘 HUD，避免后续动画替换尚未确认的更新。失败、暂停、
旧 HTTP 回调都不发过期回执；正在使用及尚未完成上屏的文件保留。

预算固定为：SDK root + board 2，Image 2，状态方块 44，覆盖方块 8，
文本/卡片控件 8，共 64。覆盖预算优先保留一个完整目标框及其标签；空间
不足时省略卡片装饰图标。原有最多三框的动态预算现收紧为最多一框，以保证
连续切换最坏状态时也不需要搬移或重新分配节点。卡片问题、选项与模式不变。

## 检查

- `node assistant/display/glasses/dev/check.js`：通过；权威图标、像素一致压缩、
  固定分配、所有有效状态/眨眼、同帧框投影、Pending 禁止重绘、双缓冲、
  解码不回执、栅栏回执、失败及暂停、文件保留均覆盖。
- `node assistant/display/glasses/dev/input-check.js`：通过。
- `python3 tools/sdk.py test assistant/display/glasses`：通过。
- `python3 tools/sdk.py build assistant/display/glasses`：通过，生产地址仍为 18765。
- `python3 -m unittest discover -s tests`：151 项通过，13.203 秒。
- 所有测试专属 Xvfb、mock、模拟器、录屏进程均已退出。

复跑（输出目录须不存在）：

```bash
python3 assistant/display/glasses/dev/freeze-check.py --output runtime/hud-freeze/new-fixed
```

对原始归档复跑：

```bash
python3 assistant/display/glasses/dev/freeze-check.py \
  --source-project runtime/hud-freeze/before-verified/project \
  --output runtime/hud-freeze/new-baseline --expect-freeze
```

这是本机 Mono 的连续送帧验收，尚未做真实眼镜设备验证。
