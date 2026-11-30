# 小棘：连接阿里云服务器

更新日期：2026-11-26。适用于已获服务器管理员授权的开发者。GitHub 仓库协作者权限不等于服务器登录权限；不要共享管理员私钥。

## 1. 当前环境

| 项目 | 当前配置 |
| --- | --- |
| 公网 IP | `47.121.131.0` |
| 地域与系统 | 华南2（河源），Ubuntu 24.04，x86_64 |
| 规格 | 2核、2GB、40GB系统盘、3Mbps公网带宽 |
| SSH 用户 | 当前维护使用 `root`；建议为协作者单独建立受限运维账号 |
| SSH 端口 | `22` |
| API 地址 | https://xiaoj-api.soothing.xin |
| 源码目录 | `/opt/xiaoj` |
| 服务名称 | `xiaoj.service` |
| 配置文件 | `/etc/xiaoj/runtime.env`（仅服务器保存） |
| Node 可执行文件 | `/opt/xiaoj-runtime/node-v24.22.3-linux-x64/bin/node` |
| 网关监听 | `127.0.0.1:3020`，经现有 Nginx 提供 HTTPS |

阿里云 RAM 控制台用户名（例如 `winter@…onaliyun.com`）不是 Ubuntu SSH 用户名。

## 2. 新电脑／协作者准备密钥

Windows PowerShell 检查 SSH：

```powershell
ssh -V
```

每位开发者在自己的电脑生成独立密钥，建议设置口令。若文件已存在，请换一个名字，不要覆盖：

```powershell
ssh-keygen -t ed25519 -f "$env:USERPROFILE/.ssh/xiaoj_developer" -C "xiaoj-developer"
Get-Content "$env:USERPROFILE/.ssh/xiaoj_developer.pub"
```

只把 `.pub` 公钥交给管理员。管理员通过阿里云 ECS → 实例 → 远程连接 → Workbench 登录，把公钥追加到获授权 Linux 用户的 `~/.ssh/authorized_keys`，目录权限700、文件600。新协作者优先使用独立 Linux 账号及明确的 sudo 权限，不直接复用 root 密钥。

当前维护电脑已有专用密钥文件 `C:/Users/Winter/.ssh/xiaoj_ecs_ed25519`；该文件不在 GitHub 中，也不要复制给其他人。

## 3. 核验服务器身份并连接

首次连接前，由管理员在已登录的阿里云 Workbench 的 **Shell** 中执行：

```sh
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

2026-11-24 已核对的 ED25519 指纹：

```text
SHA256:atf+m1/BCzlK6xoSLF/f6XmElNlwCJacw0W9MVZK7bg
```

确认首次连接显示的指纹相同后再接受。若出现主机密钥变更警告，先通过控制台核对重装／密钥变更原因，不要直接删除 known_hosts 或关闭主机校验。

当前维护电脑连接命令：

```powershell
ssh -o StrictHostKeyChecking=ask -i "$env:USERPROFILE/.ssh/xiaoj_ecs_ed25519" root@47.121.131.0
```

新协作者将密钥路径和 `root` 换为管理员分配的密钥、Linux 用户。后续自动化可用 `StrictHostKeyChecking=yes`，没有预先核验主机时不要设置为 `no`。

## 4. 连接后的只读检查

以下命令在远程 Ubuntu Shell 中运行：

```sh
whoami
hostname
free -h
df -h /
systemctl is-active xiaoj.service
curl -sS -o /dev/null -w 'local legal: %{http_code}\n' http://127.0.0.1:3020/mini/legal
curl -sS -o /dev/null -w 'public legal: %{http_code}\n' https://xiaoj-api.soothing.xin/mini/legal
```

服务应为 `active`，两个说明接口应为200。说明接口可访问只表示网关连通，不代表微信登录或模型调用已成功。

本项目 `/api/health` 不是匿名健康接口，401不能直接解释成服务宕机。

## 5. 查看日志与重启

```sh
sudo systemctl status xiaoj.service --no-pager
sudo journalctl -u xiaoj.service -n 80 --no-pager
sudo systemctl restart xiaoj.service
sudo systemctl is-active xiaoj.service
```

重启会中断正在生成的回复。日志可能涉及用户数据，分享前先脱敏，不要整份上传到仓库。

服务器另有宝塔 Nginx 和既有 Java 服务。不要停止其他服务、重装整机或另启 Caddy 占用80/443。

## 6. 微信 AppID 与 AppSecret

AppID 从**同一个正式小程序**后台“开发管理 → 开发设置”获取；AppSecret 只能留在服务器端。测试号和正式号不可混用。工程与服务器已对齐 `wx07c9f76ff74896f7`；2026-11-26微信服务端凭据检查通过。

服务器已提供隐藏输入工具，在 Workbench Shell 或 SSH 终端执行：

```sh
sudo /usr/local/sbin/xiaoj-set-wechat-secret
```

按提示粘贴两次 AppSecret。输入不回显属于正常现象；不要把密钥直接写进命令、聊天或截图。工具验证32位十六进制格式后更新配置并重启服务，格式正确不代表和 AppID 配对正确。

AppID、DeepSeek API Key 等配置由管理员在 `/etc/xiaoj/runtime.env` 私下维护。该文件应为 `root:xiaoj`、权限0640；不要 `cat` 后截图、提交Git或打进源码包。

微信平台还需登记 request 合法域名：`https://xiaoj-api.soothing.xin`。开发者工具、后端 AppID 和该正式小程序必须一致，不靠关闭域名校验解决正式接入。

## 7. 当前登录状态与开放条件

最近一次检查（2026-11-26）：网关运行正常，微信服务端凭据检查通过，DeepSeek最小生成成功。运行进程MINI_RELEASE_MODE=false；本次未改变开关。真实微信客户端登录尚需用正确AppID重新编译验收。详见 [接入报告复核](AI-CONNECTION-AUDIT.md)。

需完成合法域名配置核对、真实微信登录验收及发布检查，再由负责人决定开放范围。不要仅为消除503就关闭发布暂停。未成年人真实核验、内容审核和通知送达仍需验收，`YOUTH_ENABLED=false` 保持关闭。详见 [发布前检查](PRELAUNCH-REVIEW.md) 和 [未成年人保护](YOUTH-PROTECTION.md)。

## 8. 更新源码与数据保护

代码仓库：https://github.com/zhouwinter8-prog/xiaoj-wechat-companion （私有）。仓库更新不会自动部署，也不会自动更新微信体验版。

部署时先审查差异、运行 `npm test`、备份旧源码，并对业务数据库做一致性备份。只同步已审查源码；不要覆盖服务器的 `.trial/`、`data/`、`/etc/xiaoj/runtime.env` 或证书。

账号、会话及各用户数据位于运行期目录；复制正在写入的 SQLite 主文件可能遗漏 WAL，备份应使用 SQLite 一致性备份方式。密钥和用户数据不进入普通交付包。

当前 Node 路径不同于通用模板中的 `/usr/bin/node`，更新 systemd 前必须核对。更多操作见 [Ubuntu 部署说明](deploy/ubuntu/README.md)。

## 9. 常见连接问题

| 现象 | 检查方法 |
| --- | --- |
| SSH超时 | ECS是否运行、公网IP是否变化、安全组22端口是否允许当前管理员公网IP、本地网络是否可达 |
| Permission denied (publickey) | Linux用户名是否正确、公钥是否加到该用户、私钥路径及权限是否正确；RAM账号不能用于SSH |
| 主机密钥警告 | 从阿里云控制台独立核对指纹，确认原因后再更新本机记录 |
| 本机3020可用，HTTPS失败 | 检查DNS、证书、现有Nginx代理及安全组443；不要把3020直接开放公网 |
| 登录503 | 检查是否仍启用发布暂停，先完成开放条件 |
| 微信40125 | 确认AppID与AppSecret来自同一正式小程序，安全更新密钥后重新验证 |
| request:fail url not in domain list | 在对应小程序后台登记HTTPS request域名，并核对工具中的AppID |

安全组应按需开放：SSH22仅可信管理员来源、HTTPS443及HTTP80（证书挑战／跳转）；不要保留所有TCP端口对全网开放。修改前核对已有业务端口，避免误断其他服务。
