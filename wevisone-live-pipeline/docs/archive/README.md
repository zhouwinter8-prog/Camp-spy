# 随行助手：官方模拟器 + 实时 Modal 推理

2026-11-07 更新：已按 `OPTIMIZE.md` 完成五项优化，并只跑一次 40 秒对比。当前改用新颖度/清晰度缓冲选帧、禁用逐帧描述、OCR 门控厕所核验及宽松奶茶候选触发。结果为 15 帧、模型耗时中位 1.89 秒，命中奈雪的茶、未命中厕所。完整逐帧结果、限制和资源记录见 [OPTIMIZE-REPORT.md](OPTIMIZE-REPORT.md)。下方 9 帧数据和 52 秒实录为优化前基线，保留供对照。

实际链路：MP4/浏览器视频 → 实时 JPEG 输入 → 单槽最新帧队列 → Modal 上的真实 WeVisOne-VL 4B BF16 → SQLite → 官方 FusionUI 单目 HUD。没有读取旧实验识别结果。Modal 暂代手机，后续可替换推理进程，输入、调度、记忆和眼镜通信保持独立。

眼镜窗口为 640×480 黑底绿色 HUD；输入画面在手机端网页查看。摄像头输入不等于眼镜必须显示摄像头整幅视频。本版未实现空间 AR 对齐。曾尝试在 HUD 中加入视频纹理，但官方运行时出现 IV-RT:1116 合成失败，现使用已验证的原生文本输出；不能据此断言 SDK 不支持纹理。

## 已验证

- 官方应用包 `live-assistant.fuiapp` 可构建、运行，应用 ID `iris.personal.liveassistant`。
- 真实 40 秒原速输入：80 帧接收、9 帧完成、71 帧替换；45 次模型调用，无推理错误；9 次结果均收到原生 UI 提交回执。
- 原始模型输出、调用起止、输入源时间、结果可用时间、显示提交时间、OCR 及待办均记录在 `runtime/<run>/memory.sqlite`。
- 本次没有核验成功的目标，待办没有被误标完成；不将链路成功表述成检测召回已达标。
- `python3 -m unittest discover -s tests -v`：4 个核心行为测试通过，包括背压、重开记忆、时间过滤、未知问题和阴性不误完成。

吞吐分析及下一阶段方案见 [OPTIMIZATION.md](OPTIMIZATION.md)。

## 运行

本机已安装 Pillow、ffmpeg、Modal CLI。没有新增大模型下载、没有公开云推理 URL、没有常驻部署。每次服务最多 300 秒 / 24 次帧推理，首次错误停止；GPU 空闲 10 秒缩容。预热后再输入短视频。限时是应用级止损，不是服务商费用硬封顶；启动前确认剩余免费额度。

终端一：

```sh
cd /home/ubuntu/wevisone-modal/live-pipeline
python3 server.py --seconds 300 \
  --source ../p0-context/context-20261106-224827/input/guangzhou-context.mp4
```

在 `http://127.0.0.1:18765/state` 中等到 `backend_ready: true`。手机端控制网页为 `http://127.0.0.1:18765/`，可以选择任意本地视频、开始/暂停摄像头替身输入、发送需求与检索、查看完整结果。网页和下面的 feeder 是两种可替换输入，勿同时运行。

终端二：

```sh
cd /home/ubuntu/wevisone-modal/live-pipeline
python3 sdk.py build glasses
python3 sdk.py package glasses --debug-unsigned --output live-assistant.fuiapp
python3 sdk.py run live-assistant.fuiapp --allow-debug-unsigned \
  --allow-debug-replace --audio-mode silent --port 28046 \
  --state-dir runtime/simulator
```

应从本机桌面会话运行，或提供当前 DISPLAY/XAUTHORITY。本次桌面为 `:99`。本机 noVNC：`http://100.91.198.5:6080/vnc.html?autoconnect=1&resize=scale`，沿用已有连接密码。

本机 Ubuntu 24.04 及 Node 24.18.0/npm 11.16.0 与 Kit 固定要求不同。`sdk.py` 仅在本进程做显式兼容适配，不修改 Kit 文件；构建仍执行 SDK 元数据与 JS 检查，运行使用官方内置 Node 24.13.0/native 引擎。尚未验证手机和实物眼镜。

终端三（或直接使用网页的播放按钮）：

```sh
cd /home/ubuntu/wevisone-modal/live-pipeline
curl -s -H 'Content-Type: application/json' \
  -d '{"text":"帮我留意厕所标识和奶茶店"}' http://127.0.0.1:18765/command
python3 feed_video.py ../p0-context/context-20261106-224827/input/guangzhou-context.mp4
```

停止推理：`curl -X POST -d '{}' http://127.0.0.1:18765/stop`。退出本地服务用 Ctrl+C。按本次 systemd 方式运行时，仅停止自己的两个 unit：`systemctl --user stop irisview-live-bridge irisview-live-glasses`。

读取实测：`python3 measure.py runtime/<run>`。`capture_native.py <png>` 可抓取真实窗口；录制文件为 `runtime/20261107-032848/simulator-live.mp4`，直接 X11 录屏，无后期叠字或加速。

该录屏轮与上面的首次基线不同：由于预热后空闲超过 10 秒，容器已缩容，首次输入再次冷启动。实录共 52 秒，源视频 40 秒，处理 6 帧、替换 74 帧，首次结果约 19.75 秒后可用；完整数据在同目录 `metrics.json`。录屏开始时模型未完成首帧，窗口仍显示“等待视频输入”，这是当前状态文案滞后的已知问题，不代表实际没有接收到帧。基线轮的数据保存在 `runtime/20261107-032408/`。

## 边界

当前只支持留意厕所标识和奶茶店，以及相关记忆查询、待办取消；未知问题不会默认变成茶店查询。SQLite 支持单服务进程内多线程加锁，不作为多用户产品数据库。HTTP 仅绑定回环，配置端点固定为本机 18765；实际手机接入需要配置安全的设备通信。显示回执证明 JS 已提交更新，不是光学显示延迟的测量。分辨率、目标召回、长期运行与完整优化尚待后续验证。

Round two (`OPTIMIZE2.md`) uses streaming adjacent-frame segments and a separate
Modal CPU PP-OCRv4 mobile detector/recognizer. Each keyframe is screened; broad
text proposals and every third keyframe's restroom icon fallback enter an
independent, single-A10G verification queue. Only WeVisOne crop evidence can
fulfill intents. `/eof` flushes the final segment and drains both stages.
The 24-request cap applies across text and icon verification. See
`OPTIMIZE2-REPORT.md`: this first bounded experiment regressed because the
front of the clip exhausted that cap; this policy needs deduplication and
coverage-aware admission before another experiment.

## 原生输入预览（2026-11-07 修复）

原生应用现在通过 `/camera` 独立获取当前输入画面，在 HUD 下显示640×360预览和源时间/帧号；不等待模型结果。当前默认输入为2fps采样，尚非全帧率视频。官方Mono窗口呈绿色单色。SDK构建、打包及无GPU显示验证通过；证据见 `runtime/preview-fix/`。显示修改未重跑或覆盖REFACTOR2冻结评测。

2026-11-07 更正：此前40秒录屏在连续更新期间实际停在黑幕，事后截图不能作为连续显示证据。改为异步Image加载、onDataCompletion背压和至少1.5秒更新间隔，避免连续resetSource/立即解码导致的停画；当前为低帧率预览，不声称全帧率。新交付必须检查视频5/15/25/35秒与结尾的实际画面。单帧识别因素对照见 DIAGNOSTIC29-REPORT.md。
