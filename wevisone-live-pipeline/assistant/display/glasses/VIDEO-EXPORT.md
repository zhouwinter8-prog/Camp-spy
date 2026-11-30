# 将现有 HUD 烧录进 MP4

入口：`python3 assistant/display/glasses/dev/export_video.py`。
本功能位于 `feat/hud-video-export`，基于已验收的 HUD 冻结修复 `c5873b4`。
不修改眼镜应用的生产代码，也不启动 SDK 模拟器或模型服务。

## 已导出的样片

交付目录：`/home/ubuntu/suixing-video-review/overlay-demo/`。

| 视频 | 内容 | 时长 | 帧数 | 格式 |
|---|---|---:|---:|---|
| `wallet-ui.mp4` | 原始竖屏钱包片段 + 已有检测缓存的源时间回放 | 15.5 秒 | 465 | 640×480 / 30 fps / H.264 + AAC |
| `hud-style-preview.mp4` | 原始横屏片段 + 14 个既有 UI 场景 | 22.133 秒 | 664 | 640×480 / 30 fps / H.264 + AAC |

两个文件都保留原视频音轨内容（转为 AAC），视频按原速播放。第二个是
明确标注的 **UI 样式演示**，里面的目标框、文案和录音状态来自设计 fixture，
不能当作该视频的真实检测结果。第一个是已有缓存回放，不表示实时推理性能，
也没有重新运行检测、复核或修正历史模型结果。

产物包含首/中/末三张原始输出截图、参数与源码哈希 manifest。导出日志及
原始产物还保存在本 worktree 的 `runtime/video-ui/`；两段完整解码检查通过。
钱包最终导出约 9.1 秒，样式演示约 9.3 秒；单线程编码，逐帧数据通过管道
传递，不生成逐帧 PNG 目录。钱包世界区域 16 个逐秒取样哈希全部不同。

## 绘制路径

`video_hud.js` 给生产 `screen.js` 提供一个记录绘制命令的后端，复用同一份
`icons.js`、`tokens.js` 和 `model.js`。因此图标几何、五档绿色亮度、动画、
卡片布局和确认选项都沿用当前 HUD。动画及文字翻页使用视频时间，不使用
机器的当前时间。无需截图模拟器或为每个图标准备另一套位图。

Python 读取原视频帧，在相同 640×480 坐标系内重绘命令并编码。
世界画面按比例放入 `(0,60,640,360)`；实际整数画幅与所有目标框使用同一套
投影参数。默认保留原视频颜色；`--monochrome` 可输出压暗的单绿画面。
文字使用本机 Noto CJK，字形栅格及字体度量可能与 SDK 略有差异。

## 使用

已有 pipeline 缓存（需 `ocr-cache.json`、`ground-cache.json`，推荐同时提供
`evaluation-export.json` 与 `pre-video-state.json`）：

```bash
python3 assistant/display/glasses/dev/export_video.py \
  --video /home/ubuntu/suixing-video-review/video2.mp4 \
  --run-dir /home/ubuntu/wevisone-modal/live-pipeline/runtime/fixall/wallet-confirmed-video2 \
  --output runtime/video-ui/new-wallet.mp4
```

此适配器显示物品/图标轨迹及与提示记录关联的文字轨迹；候选保持“待确认”，
只在记录明确给出 `confirmed_source` 后切换“已找到”。相同轨迹相邻两次
观测相隔至多 0.5 秒时对位置插值；缺帧、跨轨迹以及末次观测后均不外推。
插值使用离线已知的下一次观测，不声称是实时跟踪。没有轨迹时只在定位
对应的采样帧画框，避免把历史框长时间叠在移动的视频上。

重放设计里的 14 个场景：

```bash
python3 assistant/display/glasses/dev/export_video.py \
  --video /home/ubuntu/suixing-video-review/video1.mp4 \
  --demo-scenes --output runtime/video-ui/new-style-preview.mp4
```

也可以使用 `--timeline timeline.json` 输入自己的 HUD 状态序列：

```json
[
  {
    "at": 0,
    "state": {
      "agent": {"mode": "vision", "status": "待命", "reply": "留意钱包"},
      "tasks": [{"label": "钱包", "status": "寻找中"}],
      "input_source": "demo",
      "highlights": []
    }
  }
]
```

`at`、`reply_at`、`alert.created` 均为视频起点后的秒数。每个快照持续到
下一条快照；调用方应按标记有效期提交新快照清空旧框，或提供逐帧状态。
若框已在 HUD 坐标中，设置 `coordinate_space: "hud"`，box 为 xywh。
通用 timeline 使用生产 `model.js` 的既有坐标规则；缓存适配器则直接将
原图 xyxy 投影到实际视频画幅，支持竖屏。

可加 `--seconds 5` 先导出短片、`--scale 2` 输出 1280×960。
输出文件必须不存在，禁止覆盖原视频。当前支持恒定帧率视频；检测到变帧率
会报错，避免静默改变音画时钟。需要 Python/Pillow、Node、ffmpeg/ffprobe，
以及参数 `--font` 指定的中文字体；均使用本机已有工具，无新增安装或消费。

## 验证

```bash
python3 assistant/display/glasses/dev/test_export_video.py
node assistant/display/glasses/dev/video-check.js
node assistant/display/glasses/dev/check.js
node assistant/display/glasses/dev/input-check.js
```

全部通过。新测试覆盖竖屏框投影、越界裁剪、未来状态及未来确认不提前出现、
同轨迹插值边界、缺帧/末次观测后隐藏、眨眼、原亮度、确认选项、确定性时钟
和视频第 0 秒创建回复的翻页。实际 MP4 还校验帧数、音轨存在及完整解码。
