# AI接入报告复核（2026-11-26）

后续修复：2026-11-27定位并修复线上会话ID下划线及空images数组校验错误，已部署。详见 [服务端会话修复](SESSION-FIX-20261127.md)。

## 已实测

- 阿里云 xiaoj.service 为 active。运行进程读取 /etc/xiaoj/runtime.env；MINI_RELEASE_MODE=false，TRIAL_MAX_WORKERS=1，YOUTH_ENABLED 未开启。本次未修改这些开关。
- 服务器正式 AppID 为 wx07c9f76ff74896f7；微信 stable_token 凭据检查成功。没有输出或保存 access_token。
- 用无效测试 code 请求公网登录返回401“微信登录凭证无效”，符合预期；这不是有效微信用户的登录成功证明。
- DeepSeek /models 返回200，deepseek-flash在可用列表中。最小合成文本生成返回200且有回复，使用45 tokens。没有发送用户聊天或其他个人资料。
- 云端登录及网关隔离测试6项通过；server.mjs语法检查通过。
- 云端 gateway及mini-auth与仓库哈希一致；server差异仅换行形式，文本diff为空。未发现报告所述调试残留。

## 已修复

本地 miniprogram/project.config.json、当前 .mini-dev/project.config.json仍为旧AppID wx22b184d2e0a0ae55，与服务端不一致，已对齐wx07c9f76ff74896f7。同步更新部署模板。重新编译／上传后才能影响微信客户端；修改仓库不会更新已经安装的预览包。

## 报告需要纠正的结论

1. POST /mini/auth/wechat返回JSON：token、expiresAt、user、aiConsent、youth；不通过Set-Cookie: xs发放小程序凭据。前端须保存JSON token并发送Authorization: Bearer。不要只从Cookie解析token。
2. 登录由trial-gateway直接处理，mini-auth调用微信验证；不是转发server.mjs处理。鉴权后按用户启动独立worker，再代理业务API。
3. SSE有命名事件，例如event: delta配data: {"text":"…"}；还需识别done/error/safety等。仅拼接所有data.text不能完整处理结束与错误。仓库miniprogram/utils/sse.js和api.js已有实现。
4. 当前未发现“招募够后自动降级”的代码，发布开关当前也不是true。不能仅根据报告里的转述认定模型被管理员关闭。
5. 静默本地规则回退会掩盖远程失败，不能作为AI接通的证据。预览缓存也只是待验证假设，不是已证明根因。
6. 当前worker上限1，多个账号同时访问可能出现503“测试服务暂不可用”；不等于AI永久关闭。没有在2GB机器上盲目提高上限。

## 尚需真机验收

报告中的utils/xiaoj-api.js及17页面前端不在当前仓库（当前仓库使用miniprogram/utils/api.js）。需要提供那份实际预览源码或所在仓库/分支，才能修复它的Cookie token读取、SSE及静默回退逻辑。

用正确AppID重新编译客户端，真实wx.login code只能在当前微信环境获取，不能用伪造code替代。验收应依次确认：登录200且JSON含token；携带Bearer访问账号接口200；聊天200且收到delta、done；刷新后历史归属同一账号；退出后旧凭证失效。未完成前不能声称真机端到端打通。

不得通过复制线上用户token或创建伪造微信会话绕过真实登录验收。现有开放状态不代表发布前合规、安全及未成年人验收已完成，详见PRELAUNCH-REVIEW.md。
