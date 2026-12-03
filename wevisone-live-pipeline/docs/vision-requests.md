# 按需视觉调用

新增服务独立于原来的持续查找/Modal流水线。场景讲解由用户点击触发，不连续发送视频，不触发底盘或机械臂动作，不写入个人长期记忆。

## 配置与启动

在启动山友的同一个 PowerShell 窗口配置环境变量：

```powershell
$env:SHANYOU_VLM_URL='https://你的服务地址/v1/chat/completions'
$env:SHANYOU_VLM_MODEL='支持图像输入的模型名称'
$env:SHANYOU_VLM_API_KEY='你的密钥'
.\start-shanyou.ps1 -Pose
```

需要先按根目录 README 安装依赖、配置陪伴服务并下载姿态模型。三个变量直接传给 Python，不会从 companion-demo/.env 自动读取。URL 填完整 Chat Completions 接口；供应商需支持图像 data URL 和 JSON 文本回复。密钥只留本机。远程服务将收到点击时的当前画面。

打开 `/companion`，开启摄像头或播放视频，点击“讲解当前画面”。结果显示在独立视觉卡片。停止采集、换视频、重新选择姿态目标、切换模式会使旧结果失效。未配置模型时显示失败提示；本轮未接入语音自动触发、语音播报或实体机器狗控制。

## 调度规则

- 一个后台线程最多进行一个模型调用，等待区仅保留最新请求；新请求使旧结果失效。同一等待槽内的重复请求自然合并为最新请求。
- 图片缩放到最长边 960、JPEG 质量 80；只按按钮截取，默认不保存图片。
- 请求带服务端 request_id、task_revision 和客户端 frame_id、captured_at（Unix 秒）；绑定当前模式和姿态目标版本。
- 默认模型超时 12 秒、图像有效期 20 秒。取消立即返回并清除结果。已发出的网络请求只能排空，不保证供应商停止计算或计费；排空期间不另开并发请求。
- HTTP socket 有超时；若供应商持续缓慢传输，后台连接可能晚于 12 秒结束，但状态查询会显示超时，晚到结果不会采用。
- 仅接受校验过的 JSON 字段。unknown 是正常结果；错误详情、凭据和原图不放入诊断记录。

## HTTP 接口

- POST `/vision/request`：`task_type`（describe_scene/select_person）、`frame_id`、`captured_at`、`image_base64`，可选 `question`。
- select_person 还需 `candidates:[{id:"person-1",box:[x1,y1,x2,y2]}]`（归一化坐标），图像必须由调用方对应这些候选；当前 UI 只支持场景讲解，人物接口尚未接检测器及跟随适配器。选择结果始终要求确认。
- POST `/vision/cancel`：`{}`。
- GET `/vision/state`：queued/running/done/error/timeout/cancelled/expired/superseded，成功时带 result。
- GET `/vision/events`：最近 100 次处理元数据，仅在内存保留。含排队耗时、模型耗时、图像字节和丢弃原因，不含图像/回复/密钥。

接口沿用本地服务的同源限制。仅在可信本机开放，不直接暴露公网。

## 验证

```powershell
cd wevisone-live-pipeline
python -X utf8 -m unittest tests.test_vision_requests tests.test_posture tests.test_pose_service tests.test_companion -q
```

测试使用假模型及本机 HTTP 服务，覆盖最新请求替换、取消、目标变化、过期、超时、格式错误、元数据脱敏，以及 HTTP 接口和图像请求封装。真实模型质量与延迟需配置自己的视觉模型后另测。
