# 宝可梦 3D 卡牌对战

两位玩家可在同一台电脑上轮流操作太阳伊布 ex 和月亮伊布 ex 两副预组牌，每副 60 张。牌桌显示战斗场、备战区、奖赏卡和弃牌区，并在轮到玩家决策时列出当前可执行的动作。

## 启动一局

1. 在 Unity Hub 安装 Unity **6000.6.7f1**，选择 **Add**，将本目录 `APPs/pokemon-arena` 添加为工程。
2. 打开工程，等待 Unity Package Manager 安装依赖并导入模型。首次导入需要联网或已有包缓存。工程的包清单位于 [Packages/manifest.json](Packages/manifest.json)，使用 glTFast 6.0.1 导入 GLB 模型。
3. 在 Project 窗口打开 [Assets/Scenes/PreconstructedTcgTable.unity](Assets/Scenes/PreconstructedTcgTable.unity)，点击 **Play**，切到 **Game** 窗口。
4. 根据屏幕上的 P1 / P2 提示，为当前玩家选择 **Go first** 或 **Go second**，再选择首发宝可梦。此后由当前决策方点击动作按钮继续。

| 操作 | 效果 |
| --- | --- |
| 点击动作按钮，或用左右方向键翻页 | 浏览并选择当前合法动作 |
| N | 让游戏代选一个动作 |
| 空格 | 开始或暂停自动对局 |
| R | 重新开局 |

## IrisView 画面输出

Play 模式下，相机桥接组件会将 448 × 336 的 PNG 帧和 `latest.json` 写入工程同级目录 `../IrisView-Arena-Bridge/bridge/`。外部显示端可读取该目录。仅在 Unity 中玩牌时，直接使用 Game 窗口即可。
