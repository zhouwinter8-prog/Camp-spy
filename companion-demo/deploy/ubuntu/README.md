# Ubuntu 24.04 部署与运维

本方案部署小棘文字版网关和独立用户数据，不在云服务器运行模型权重。适用于先从2核2GB的小范围联调开始；两用户worker上限不是性能保证，也不是正式开放人数承诺。

## 当前状态

- 2026-11-24 已部署独立xiaoj服务。现有宝塔Nginx代理到127.0.0.1:3020，正式API为 https://xiaoj-api.soothing.xin 。未覆盖已有Java/Nginx站点。Node位于/opt/xiaoj-runtime/node-v24.22.3-linux-x64，服务使用单worker及650MB上限。
- runtime.env.example默认MINI_RELEASE_MODE=true：新登录和聊天返回503，公开服务暂停；已登录账号的退出/撤回等入口保留。
- 未成年人模式、监护人流程、内容审核、全量注销及正式合规材料尚未完成。不要以关闭该开关代替完成PRELAUNCH-REVIEW.md中的阻断项。

## 文件布局

- `/opt/xiaoj/`：部署包中的第一方源码；`npm ci --omit=dev --ignore-scripts`安装根后端依赖。
- `/opt/xiaoj/.trial/`：运行期账号、身份绑定与各用户数据库，不随代码更新覆盖。
- `/opt/xiaoj/data/`：程序初始化目录，不导入开发电脑个人数据。
- `/etc/xiaoj/runtime.env`：由管理员私下配置，只包含服务端配置，不随代码包发布。
- `xiaoj.service`：使用独立低权限用户、资源限制和进程组退出，管理网关及其用户worker。
- `Caddyfile.example`：HTTPS/SSE反向代理模板，域名必须替换为自己控制的真实域名。

## 获得服务器后的操作顺序

1. 确认公网IP、SSH用户及密钥登录方式，首次连接核验服务器主机指纹。不发送密码、私钥或AppSecret到聊天里。
2. 验证Ubuntu版本和可用内存/磁盘，安装系统级Node24并确认路径为`/usr/bin/node`；若不同，先修改systemd单元。
3. 管理员创建xiaoj系统用户，部署源码到`/opt/xiaoj`，创建`.trial`与`data`并赋予该用户写权限；源码由管理员控制，不给所有用户写权限。
4. 在服务器创建`/etc/xiaoj/runtime.env`并填密钥；同时补主体、联系方式与地域。不要把填好的文件复制回仓库。
5. 安装根后端依赖，先运行离线测试，再安装systemd单元；只开放必要的SSH、HTTPS端口，3020和worker端口仅loopback监听。
6. 配置真实域名及HTTPS（本机已有宝塔Nginx，勿另启Caddy抢占端口），验证证书、`/mini/legal`、暂停状态和反向代理分块响应；按平台要求完成域名和备案事项。
7. 将小程序config.js指向该HTTPS根地址，在微信开发者工具与真机验收登录、用户隔离、文字流、停止、记忆、日记和待办。
8. 定义备份、恢复和删除流程后做演练；SQLite备份使用一致性备份，不能只复制一个正在写入的sqlite主文件而忽略WAL。
9. 所有发布阻断项完成并复核后，才决定开放体验及提审，不自动提交微信审核。

新服务器暂无历史身份或邀请码。运行`node scripts/trial-invitations.mjs`可生成独立测试邀请码；仅私下分发，不打印或上传完整users.json。

## 验证命令（管理员确认安装后）

```sh
node --version
npm ci --omit=dev --ignore-scripts
npm test
sudo systemctl daemon-reload
sudo systemctl enable --now xiaoj
sudo systemctl status xiaoj
curl -i http://127.0.0.1:3020/mini/legal
```

上述操作说明未在目标服务器执行。systemd配置与TLS模板仍需目标环境验收。

此部署包不包含Bramble的静态Web构建。微信小程序直接请求API，不依赖Expo/Metro；如果另需网页试用，需要单独构建静态产物。

HTTPS证书由Certbot webroot签发，续期挑战目录/var/lib/xiaoj-acme，续期后hook验证并reload原Nginx。证书私钥不进入项目或Git。公网页面/mini/legal=200；发布暂停/mini/auth/wechat=503。微信AppSecret仍待安全填写，正式小程序request域名需在公众平台配置；.mini-dev继续本机3030联调。
