# 对话推荐自然声音

已下载两段公开许可的真实录音，原文件不修改：

| 卡片 | 作者 | 来源 | 许可 |
| --- | --- | --- | --- |
| 雨落窗边（Rain.ogg，约 10 秒） | ジダネ | https://commons.wikimedia.org/wiki/File:Rain.ogg | 作者释放至公有领域（PD-self） |
| 海岸潮声（Oceanwavescrushing.ogg，120 秒） | Luftrum | https://commons.wikimedia.org/wiki/File:Oceanwavescrushing.ogg ，原始 https://freesound.org/people/Luftrum/sounds/48412/ | CC BY 3.0，https://creativecommons.org/licenses/by/3.0/ |

聊天卡片显示作者、原始作品页面、许可链接和未修改说明。音频缓存在本机 `data/music/`，下载来源、字节数及哈希见 manifest.json；海浪 SHA-1 与来源页记录核对。不是程序合成音，也没有流行歌曲曲库。

可说“推荐一点冥想音乐”“我想听雨声”“来点海浪声音”，小伴会从现有曲库推荐两段声音并提供播放器。说“换一个”调整推荐顺序，说“停止播放”暂停当前播放器。当前意图使用中文关键词与显式请求匹配，不是通用语义工具调用；仅表达心情不会自动推荐。推荐信息绑定同一会话的回复，刷新仍可看到。

点击播放器才开始播放，初始音量 30%，可循环，5/10/20 分钟后自动停止；切换曲目自动暂停上一首。录音前暂停声音以减少麦克风回收。浏览器循环不保证无缝，长时间音景可后续增加；当前不宣称医疗效果。

运行 `npm run music:download` 重新下载，不抓取无下载许可的商业平台。`node verify-music.mjs` 验证字节范围请求、真实聊天推荐、卡片历史与立即停止事件，测试后清理自己的会话。
