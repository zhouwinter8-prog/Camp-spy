# 人体关键点与画面侧倾观察

2026-11-30，已接入 RTMPose 的本地 ONNX 推理、COCO-17 关键点适配、连续侧倾候选、询问与事件记录。支持网页摄像头、视频文件和外部关键点输入。没有连接真实 Vbot，也没有把检测事件转换成已执行的停步动作。

## 启动与使用

本机已经安装 rtmlib 0.0.16，并缓存官方 YOLOX-tiny + RTMPose-s ONNX 模型，合计约42 MB。依赖和权重在 Git 忽略的 runtime/ 中；源码不包含模型副本。

首次迁移运行：

```powershell
python -X utf8 -m tools.setup_pose
```

启动小棘与姿态观察：

```powershell
.\start-xiaoci.ps1 -Pose
```

打开 http://127.0.0.1:18765/companion 。点击“打开摄像头”才申请视频权限，不采集麦克风；也可以选择本地视频。摄像头/视频最多每200ms上传一帧，推理工作线程只保留最新待处理帧。关闭页面、切后台或点击“停止采集”停止输入。网页显示原视频、同一分析帧的骨架和偏角，点击分析画面中的人物可重新选择目标。

默认 -Pose 不启动 Modal/OCR，使用本机CPU，并可持续运行到手动停止。-Pose -Vision 才同时启用既有云端视觉链路，仍保留该模式的300秒计算窗口。模型未安装或加载失败会显示错误，不用模拟关键点冒充推理结果。

也可以独立启动，不使用小棘模型服务：

```powershell
python -X utf8 -m assistant.input.server --pose-only --pose-backend rtmpose --continuous-local --mode vision --port 18766 --run-dir runtime/pose-only
```

该模式可使用姿态观察页；陪伴聊天需要另加 --companion-url。UI中的小棘姿态询问使用确定的事件文案，未向聊天接口伪造一条用户发言。

## 接入的能力

- 17个COCO人体关键点及分数，原图像素坐标，包含肩、髋、肘、腕、膝、踝等。
- 本地 RTMPose-s ONNX + YOLOX-tiny 人体检测，rtmlib负责推理；不是安装整套MMPose训练环境。
- `from_mmpose` 转换标准 MMPoseInferencer 的 predictions；`MMPoseBackend` 支持已有MMPose环境的本地配置/权重。当前实例使用ONNX后端，完整MMPose依赖未安装。whole_image检测模式仅用于已经裁好单人的输入。
- 单人场景自动开始几何关联；多人初始画面需点击选择。外部track_id存在时按ID保持，否则使用bbox重叠关联。丢失超过1秒后要求重新选择，不擅自选择最大的另一个人。
- 肩中点与髋中点形成躯干轴，计算它相对画面竖直方向的偏角。关键点分数、躯干长度和肩宽比例控制可观测性。
- 连续多帧侧倾、提示去重、连续恢复判断、用户回应，以及未执行的停步请求。
- 原图骨架预览、HTTP状态、关键事件日志、视频叠图与JSONL导出。

## 默认判断参数

参数位于 config.yaml 的 posture，属于可调整的原型参数，未根据登山数据完成标定：

|参数|默认值|
|---|---|
|肩、髋关键点最低分数|0.55|
|画面躯干偏角候选阈值|25度|
|候选持续时间|至少0.7秒且至少3个不同时间点|
|连续证据最大间隔|0.5秒|
|恢复阈值|偏角不超过12度，持续0.8秒且至少3帧|
|目标丢失重选阈值|1秒|
|实时结果/骨架最大年龄|1.5秒|

关键点不清楚、躯干太小、肩部投影过窄、目标不明确等情况返回unobservable。低质量帧、长间隔打断候选累计。重复或倒序时间戳不增加票数。连续恢复之前，同一事件不反复发出询问。

## 事件与设备边界

触发后写入 `suspected_side_lean`，界面显示“小棘：我看到画面里你有些侧倾，需要停下休息吗？”。用户可回应“我没事”或“需要帮助”。该回应不触发外部通知，不自动恢复机器狗行走。

`/state.motion_requests` 中新增：

```json
{"action":"stop","status":"awaiting-device-adapter","executed":false,"expires_at":1234567890.0}
```

这是供以后Vbot适配器读取的请求，不是已发给机器狗的指令。超期未处理变为expired-unhandled。当前代码没有设备停稳确认、自动伸臂或恢复行走。像素姿态恢复也不代表底盘停稳。

事件通过原有提醒接口进入HUD状态与日志。个人任务确认选项仍沿用原有显示优先级；网页独立显示姿态询问。没有新增眼镜控件或自动TTS播报。

## 外部关键点接口

用 --pose-backend external 启动后，外部处理器可POST /pose/observations，直接复用同一判断流程，不重复运行模型：

```json
{
  "source_ts": 1.2,
  "image_size": [640,480],
  "people": [{
    "track_id": "hiker-1",
    "keypoints": [[100,80]],
    "keypoint_scores": [0.95],
    "bbox": [50,30,300,450]
  }]
}
```

上例仅展示字段结构，实际必须提供完整17个点和17个分数；坐标为原图像素，bbox为xyxy。source_ts为同一视频流单调递增的秒。多人track_id应来自上游跟踪器，不能将每帧检测序号当稳定身份。

- GET /pose/state：关键点、判断结果及服务状态。
- GET /pose/preview：同帧骨架PNG（base64）及对应状态；过期或非视觉模式隐藏画面。
- POST /pose/target：`{"point":[0.5,0.5]}`，点击位置为归一化坐标。
- POST /pose/reset：新视频流重置，返回revision；帧上传可带X-Pose-Revision拒绝旧采集回调。
- POST /pose/ack：`{"incident_id":"事件ID","response":"okay"}`，response也可为help。

Vbot原生人体关键点可以将来接入该接口，但本次没有假定其消息字段、坐标和关节顺序已经一致，仍需按真实设备Schema转换与测试。

## 摄像头和准确率边界

当前规则判断二维投影中的躯干侧倾，不是训练好的踉跄/跌倒分类器。转身、前倾、登山杖遮挡、背包、坡地以及相机滚转都可能影响结果。几何关联不等同于外观ReID，不能保证多人交叉时身份正确。

默认假定相机保持水平。外部输入可提供camera_roll_deg抵消已标定的画面竖直方向旋转；不能直接把未经相机外参转换的机身IMU角度当作该值。机器狗运动时须验证相机姿态补偿或使用稳定云台。视觉不可观测时返回未知，不宣称安全或正常。

## 验证与复现

- 新增姿态规则及服务检查22项，加上此前小棘端到端6项，共28项定向测试通过。覆盖持续/短暂侧倾、置信度、视角可观测性、多人物选择、目标丢失、乱序、去重恢复、模式隔离、旧目标结果隔离、最新帧队列、服务错误、持续本地输入和事件回应。
- 真实模型：官方640×425样例检测到1人、17点，三次CPU推理87.90/57.29/60.55ms，空白图0人。HTTP上传→后台真实模型→同帧骨架链路通过，该次推理47ms。这些是单图冒烟结果，不是户外准确率或稳定吞吐基准。
- 浏览器上传本地WebM样例，真实模型预览可见，未出现页面脚本错误。未自动打开真实摄像头。
- 12帧重复样例视频导出骨架视频与JSONL通过，0次侧倾事件；该视频不是动作识别评测集。
- 完整Python回归202项（第22项新测试加入前）仍保留已在原始版本复现的5个问题，未声称全量通过；详见xiaoci-integration.md。

```powershell
python -X utf8 -m unittest tests.test_posture tests.test_pose_service tests.test_companion -v
python -X utf8 -m tools.verify_pose
python -X utf8 -m tools.pose_video your-video.mp4 --out runtime/posture-demo
```

实际结果与图像保存在runtime/pose-verification/。模型下载URL、大小和SHA256保存在runtime/pose-models/manifest.json。验收还需采集扶栏模拟侧倾、正常转身/弯腰、背包持杖、不同距离和运动相机等视频，报告漏报、误报与响应时间；本次没有填报方案中4/5等现场指标。

## 上游来源

- [MMPose / RTMPose](https://github.com/open-mmlab/mmpose/tree/main/projects/rtmpose)：模型与训练/部署工程。
- [MMPose Inferencer](https://mmpose.readthedocs.io/en/latest/user_guides/inference.html)：标准推理输出及单人裁图用法。
- [rtmlib](https://github.com/Tau-J/rtmlib)：轻量ONNX推理，版本0.0.16。
- [官方样例](https://github.com/open-mmlab/mmpose/blob/main/tests/data/coco/000000000785.jpg)：仅用于本机验证，没有把样例图或权重提交到源码。
