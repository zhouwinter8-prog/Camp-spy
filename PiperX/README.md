# PiperX 机械臂 · RDK X5 源码先行包

这是一份 2026-12-07 的源码快照。Windows 端的指挥台、RDK X5 端的机械臂项目和现有识别资源分别放在对应目录。界面配色、跟随参数、初始位和录制数据按快照原样交付。本包先提供全部项目源码、配置和录制数据。大体积模型与黄金基线压缩包另行整理，现役板子继续使用已有资源。解压或打开源码本身不会让机械臂动作。

## 目录

| 路径 | 内容 |
| --- | --- |
| `frontend/v2.html` | 当前指挥台，包含画面、演练、跟随按钮、平稳结束与任务状态。 |
| `frontend/v1.html`、`frontend/index.html` | 保留的旧版和原始页面。 |
| `frontend/server.mjs` | Windows 上的 Node.js 服务，监听 `127.0.0.1:8096`，负责任务调度、视频代理及 SSH 调用。 |
| `frontend/dog-posture.py` | 当前指挥台引用的现有机器狗辅助脚本，随完整前端项目保留。 |
| `rdk/piperx/follow/` | 板上现用的机械臂源码、相机和识别代码、参数、录制数据以及已有测试脚本。 |
| `rdk/piperx/dualview/index.html` | 板上双画面页面。 |
| `rdk/piperx/backups/` | 原有黄金基线校验清单。 |
| `rdk/piperx/can_up.sh`、`read_status.py`、`restore_golden.sh` | 板上的原有辅助脚本。 |
| `rdk/systemd/can1-up.service` | 板端原有的 CAN 服务定义，供核对。 |
| `SHA256SUMS.txt` | 包内文件的 SHA-256 清单。 |

现行源码目录省略运行日志、Python 缓存和运行锁文件。SSH 私钥、登录密码和整套 SDK、系统镜像及 Python 安装目录未打包。

## Windows 指挥台

1. 在解压后的 `frontend` 目录打开 PowerShell。使用已安装的 Node.js 和 Windows OpenSSH。这个 `server.mjs` 使用 Node.js 内置模块，无需运行 `npm install`。
2. `server.mjs` 保留了原机器的 `DIR`、`RDK_IP`、`S100_IP` 和 `SSH_KEY` 设置。在其他目录试跑时，只在你的运行副本里把 `DIR` 改为解压后的 `frontend` 绝对路径，并核对 RDK X5 地址与 Windows 上现有的 SSH 密钥路径。
3. 先确认板子能通过 SSH 登录，再启动指挥台。同一台电脑只运行一个监听 8096 的实例。

```powershell
ssh -o BatchMode=yes sunrise@10.103.205.75 hostname
node --check .\server.mjs
node .\server.mjs
```

打开 [本机指挥台](http://127.0.0.1:8096/)。旧版页面在 [本机指挥台旧版](http://127.0.0.1:8096/v1)。修改 `server.mjs` 后，需要重新启动 Node.js 进程才能加载后端代码，刷新浏览器会重新加载页面。

## RDK X5 板端环境

板端工作目录是 `~/piperx/follow`。这套系统在 RDK X5 的 aarch64 环境上使用 Python 3.10.12、已有的 `piper_sdk`、OpenCV、NumPy 和 `~/piperx/pylibs2` 内的 MediaPipe 0.10.18。机械臂通过 `can1` 通信，配置为 1 Mbps、发送队列长度 4096。

默认 BPU 路径依赖板上的 `hbm_runtime` 和厂商样例目录 `/app/pydev_demo`。其中 `04_pose_sample/01_ultralytics_yolo11_pose/` 存放 `ultralytics_yolo11_pose.py` 和 `yolo11n_pose_bayese_640x640_nv12.bin`。`rdk/bpu-demo` 保留了这些文件及其 `utils` 目录，可与已有板端文件核对。系统库仍由 RDK X5 环境提供。MediaPipe 模型文件位于 `follow/models/pose_landmarker_lite.task`。

板端有两路彩色画面。335 用于人体姿态输入，腕部相机用于手势和近距状态。设备枚举可能在重启后变化，可以用 `v4l2-ctl --list-devices` 查看。

| 端口 | 用途 |
| --- | --- |
| `22` | SSH 登录板子。 |
| `8080` | 335 相机，`/stream` 为视频，`/snap` 为单帧，`/stats` 为状态。 |
| `8081` | 腕部相机，接口同上。原程序可能在进入跟随后关闭腕部流以释放资源。 |
| `8090` | 板端双画面页，启动其静态服务时使用。 |
| `8096` | Windows 本机 Node.js 指挥台和视频代理。 |

SSH 在线但指挥台显示「RDK 离线」时，先检查板端视频端口。指挥台的在线提示来自视频接口，板端刚启动且没有推流时会显示离线。可以在 Windows 用以下只读请求验证：

```powershell
curl.exe http://127.0.0.1:8096/api/live-status
curl.exe http://127.0.0.1:8096/api/arm/task-state
```

需要本地查看源码或备份时，保留原目录，使用解压副本。板端已存在控制程序时，先通过现有现场流程确认状态。仅需查看双相机、且相机与端口空闲时，可在板端使用程序现有的只预览模式：

```bash
cd ~/piperx/follow
PYTHONPATH="$HOME/piperx/pylibs2" PYTHONDONTWRITEBYTECODE=1 \
  python3 -u run_dog.py --dry-run --no-follow --no-grip --duration 1800
```

## 跟随、平稳结束与示教回放

- **跟随**由 `server.mjs` 调度准备、归位和启动，板端的 `run_dog.py` 实现原有姿态、手势、跟随和推流流程。`arm.py` 与 `joint_follow.py` 负责已有的关节控制和限速。正常跟随和直接跟随按钮均保留。
- **一键平稳结束**合并重复请求。启动途中点击停止，当前板端步骤收尾后取消后续启动。已有跟随进程使用板端原有的张爪和回中位逻辑，后台读取 CAN 反馈确认关节、夹爪与使能后报告结果。连接失败或反馈不足会显示「未确认」。
- **示教和回放**对应 `teach_record.py`、`teach_play.py`、`recordings/` 和 `taught_*.json`。`follow_home.json` 和 `pickup_home.json` 分别保存跟随中位与抓取初始位。
- 实机操作时保留原有安全要求。一条 CAN 只允许一个控制进程，禁止直接给电机失能，避免让 J2 向后顶限位。归档中的测试、探测和恢复脚本有些会动臂，按各自用途查阅。黄金基线恢复会替换板端当前 `follow/` 目录，日常启动无需执行。

## 快照校验

`SHA256SUMS.txt` 记录打包后的实际文件内容。在支持 `sha256sum` 的环境里，从压缩包根目录可运行：

```bash
sha256sum -c SHA256SUMS.txt
```

