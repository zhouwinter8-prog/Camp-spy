# 小棘私有源码仓库

主工程入口：`miniprogram/` 微信小程序、`server.mjs` 后端、`scripts/trial-gateway.mjs` 鉴权网关、`bramble-app/` 原Expo前端。微信适配配置见 MINIPROGRAM.md；上线前阻断事项见 PRELAUNCH-REVIEW.md。

本仓库只存源码、锁文件、测试和配置模板。`.env`、`.trial`、聊天数据库、邀请码、数据集、模型、虚拟环境、依赖目录、构建产物、日志及交付压缩包不上传。AppID是公开应用标识，AppSecret与模型密钥只在服务端配置。

## 日常修改

```sh
git pull --ff-only
git switch -c feature/your-change
# 编辑源码
npm ci
npm test
git status --short
git diff
git add <修改的源码路径>
git diff --cached
git commit -m "描述具体修改"
git push -u origin HEAD
```

通过PR审查和测试后合并到main。紧急修复也先检查差异，不使用force push。私有仓库不等于可提交密钥或个人数据；不要强制添加被忽略的数据文件。

## 新电脑继续开发

克隆仓库，使用Node24，根目录 `npm ci`；小程序导入miniprogram目录。原Expo开发另在bramble-app执行对应依赖安装。复制`.env.example`为`.env`，本机填写自己的服务端配置。源码克隆不会恢复用户数据或邀请码，它们需要单独、加密、受控迁移。

CI仅运行离线和临时空白数据测试，不连接生产数据，不上传小程序，不发布网站，不自动部署。推送到GitHub不会自动改变线上版本。当前功能是否可发布仍以PRELAUNCH-REVIEW.md为准。
