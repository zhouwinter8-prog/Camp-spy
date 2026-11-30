# HUD 与 bridge 接口

统一开发分支：`main`。眼镜 HUD 经本机 HTTP 连接 Python bridge；默认端口18765。

## 模式

`POST /mode`，JSON：`{"mode":"off|voice|vision"}`。返回完整 `/state`。

|模式|新画面与视觉任务|录音/语音|文字指令|
|---|---|---|---|
|off|拒绝|拒绝|允许|
|voice|拒绝|允许|允许|
|vision|允许|允许|允许|

模式切换清空排队画面、视觉任务及待确认的视觉提示，保留用户任务和长期记忆。重复设置同一模式不取消录音。关闭时 HUD 不打开麦克风、停止相机轮询并隐藏世界画面。

已经获准发送的推理 RPC 无法强行中断，仍可能消耗资源；`visual_inflight` 表示尚未结束的视觉调用数。切换后旧结果或旧错误被丢弃，不产生实体、任务修改或提醒；再次切回视觉也不会接纳先前的结果。语音模式仍可使用共享 GPU 执行大脑文字推理，不代表释放模型容器。

## 状态与输入

`GET /state` 包含：

- `mode` 与 `agent.mode`：一致的模式枚举。
- `agent.request_id/source/status/reply/options`：当前交互；source为text或voice。
- `voice.state/text/error`：idle、recording、recognizing或error。
- `input_source`：live为普通输入，启动时指定`--source`则为demo，用于HUD演示标记；不是agent.source。
- `bridge_session`：当前bridge实例标识。HUD发现新实例时重置请求顺序，避免后端重启后一直忽略新回复。
- `visual_inflight`、`tasks`、`highlights`：进行中的视觉调用、任务及当前目标框。非视觉模式不返回目标框。

`POST /command` 使用 `{"text":"指令","source":"text"}`。HUD按键选项可使用`source:navigation`，必须携带它显示的`request_id`；后端规范化为文字输入并拒绝过期选项。响应含reply与agent。过期选项不会取消当前录音。

`POST /voice/start`启动语音输入；`POST /voice`提交16000Hz、单声道s16le PCM。`POST /frame`提交JPEG。暂停的传感器返回409；非法模式/字段返回400；过期导航选项返回409。其他既有接口保留。

CLI新增`--mode off|voice|vision`，默认vision。运行真实server会按既有配置启动模型后端；接口测试不需要启动Modal。

视频画面接口 `/camera` 与显式延迟复核接口 `/camera-review` 的坐标、回看行为及当前限制见[视频目标框说明](video-target-boxes.md)。

## 验证范围

`tests/test_bridge_modes.py`启动真实ThreadingHTTPServer、Handler、Pipeline和调度线程，用本地模型/ASR替身验证HTTP状态、模式、输入、旧请求隔离及恢复；获取的真实HTTP状态还交给HUD的实际model.js解析。`dev/input-check.js`验证按键、延迟录音回调、相机暂停和重连。

这验证了应用接口契约，不代表真实眼镜麦克风、手机链路或云端推理效果已验收。既有CPU吞吐、mall定位与提醒迟到问题仍需另行修复。
