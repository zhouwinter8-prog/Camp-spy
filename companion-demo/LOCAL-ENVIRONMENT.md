# 微信小程序本机开发环境

2026-11-23 已配置：Node24.22.1、根后端依赖、pnpm、Python3.12.10、SSH/SCP，以及微信开发者工具2.02.2609231。文字后端不依赖Python语音环境。

微信工具安装包下载自腾讯官方地址，SHA256与Microsoft winget清单一致，Authenticode腾讯签名为Valid。工具安装在`.tools/wechat-devtools`，该目录不上传GitHub。首次引导、平台协议及微信扫码登录由本人完成，没有替用户登录或开启命令行服务端口。

## 本机联调

1. 双击根目录`start-mini-dev.cmd`，或执行`npm run mini:dev`。后端仅监听`127.0.0.1:3030`，不建立公网隧道。
2. 用有本项目AppID开发权限的微信登录开发者工具，在界面选择“导入项目”，目录选`.mini-dev/`。
3. 此目录由`npm run mini:prepare`从正式源码生成，设置仅本机开发HTTP、关闭开发期域名检查，并显示“仅邀请码登录”。不能把它上传为发布版。
4. 邀请码在`.trial/invitations/tester-1.txt`等个人文件中；不要共享完整账号文件。先阅读测试说明、自报年龄并明确授权；监护流程未完成时未成年人登录仍被拒绝。
5. 本机邀请码登录是真实的独立测试账号登录，不代表微信code2Session已通过。正式微信登录仍需在服务器私下配置AppSecret。

正式`miniprogram/`工程保持HTTPS要求、域名检查和关闭邀请码登录；两个工程不共享前端配置文件。修改源码后重新执行prepare或重启mini:dev刷新开发副本；请编辑正式源码，不要把修改只留在生成目录。

手机真机不能把127.0.0.1当成开发电脑，本机HTTP配置只用于同电脑的开发者工具。真机与体验版等待稳定HTTPS入口，不擅自创建公网入口或假装连接成功。

## 常用命令

```sh
npm run mini:doctor    # 工具、依赖、AppID与端点状态；不显示密钥
npm run mini:prepare   # 生成 .mini-dev 开发副本
npm run mini:dev       # 生成并启动本机网关
npm run mini:test      # 小程序专项离线/临时数据接口测试
npm test              # 完整回归测试
npm run mini:package   # 打包不带凭证/数据的部署源码
npm run release:check # 当前应明确报告尚不可公开发布
```

如工具安装在其他路径，可在本机私有`.env`中设置`WECHAT_DEVTOOLS_PATH`为cli.bat（macOS为CLI）绝对路径。CLI服务端口关闭不影响手工导入，不应为了自动化而无条件打开安全端口。

当前已验证本机/mini/legal返回200和正确草稿版本、正式源码与生成配置分离、133项测试通过。尚未验收微信模拟器编译、真实微信登录或手机真机；它们需要本人扫码和实际操作。

服务器IP/SSH、正式域名、AppSecret及合规资料仍由用户稍后补充，没有填入虚构值，也未登录或修改云服务器。

2026-11-24 用户要求切云端：新增npm run mini:cloud，将当前.mini-dev复制为正式HTTPS配置，关闭开发邀请码及本地HTTP；此次已执行，urlCheck开启（微信平台需登记request域名）。不复制或迁移本地账号/日记，云端按微信身份新建或恢复。mini:dev仍明确切回本地并启动3030；仅换客户端不会解除云端发布暂停。
