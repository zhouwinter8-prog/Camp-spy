# 落到 FusionUI

把规范写进代码的对应关系。目标是在应用里建一个 `src/hud/` 模块，组件只从这里取值，不在业务代码里直接写颜色和字号。

## token 对应

| 规范 | FusionUI |
|---|---|
| `lum-peak` / `lum-high` / `lum-mid` / `lum-low` / `lum-ghost` | `Color.fromRGB8(0, 255, 0)` / `(0, 212, 0)` / `(0, 160, 0)` / `(0, 112, 0)` / `(0, 56, 0)` |
| `hud-void` | 不画。Board 背景用 `Color.fromRGB8(0, 0, 0)` |
| `hud-hero` … `hud-caption` | `Font.getCachedFont("", 44 / 32 / 26 / 22 / 20, 0, 0)`。返回值可能是 null，先检查再调用 `setTextFont` |
| `dur-*` | AnimationClip 关键帧时间（毫秒） |
| `ease-enter` / `ease-exit` / `ease-lock` / `ease-breath` | `withCubicBezier(...)`，参数照抄 token |
| 对齐 | `TextAlign.TOP_LEFT`；空屏单行提示用 `TextAlign.CENTER` |
| 溢出 | `TextLongMode.LONG_DOT_END` |

```js
// src/hud/tokens.js —— 唯一的取值来源
const { Color, Font } = require("@irisview/osx/fusionui");
const LUM = { peak: [0,255,0], high: [0,212,0], mid: [0,160,0], low: [0,112,0], ghost: [0,56,0], void: [0,0,0] };
const TYPE = { hero: 44, title: 32, body: 26, label: 22, caption: 20 };
const color = (k) => Color.fromRGB8(...LUM[k]);
const font = (k) => Font.getCachedFont("", TYPE[k], 0, 0);
const MS = { quick: 120, standard: 240, gentle: 400, think: 1200, breath: 2400, hold: 8000, stale: 1500, honest: 3000 };
module.exports = { color, font, MS, SAFE: { x: 32, y: 24 }, CARD_TOP: 304, RAIL_W: 144 };
```

## 场景结构

```
Window (0.64 × 0.48)
└─ FusionRoot
   └─ Board 640×480（唯一一个，setIgnoreLayout(true)，背景 hud-void）
      ├─ View  strip      状态条：AgentPulse + 两个 Text
      ├─ View  railLeft   TaskRail
      ├─ View  railRight  AlertCue
      ├─ View  targets    最多 3 个 TargetBracket（每个 8 个 View + 1 个 Text）
      └─ View  cardZone   GlanceCard 或 FocusList（同一时间只有一个可见）
```

- 所有对象在 ON_CREATE 里一次建好并保留引用；之后只改文字、颜色和可见性，不反复创建、销毁。
- 隐藏用 `setHidden(true)`，显示用 `setHidden(false)`。
- 进入后台（ON_BACKGROUND）时暂停循环动画和轮询；回到前台先刷新状态，再恢复动画。

## 动画写法

- 卡片进入：作用在 `cardZone` 上，TranslationY 16→0 加 Opacity 0→1，`MS.standard`，`ease-enter`。
- 锁定：作用在框的容器上，ScaleX 和 ScaleY 1.25→1，`MS.standard`，`ease-lock`；同时 Intensity 关键帧，峰值保持约 240ms 后回落。
- 呼吸与思考：用无限循环的 AnimationClip，不要在 JS 里每帧改值。离开状态时 `cancel()`。
- 依赖“画面已显示”的下一步：`root.requestPresentation()` 拿到 fence，在之后的更新里检查 `getState()`，等到 Presented 再继续；`isAccepted()` 不能当作已显示。

## 开发预览与真机

- 开发预览可以在最底层加一个“相机画面”层，便于对照识别结果；真机构建里这一层不建。用一个构建开关区分，不要用运行时判断。
- 规范预览里的 `world-*`、`bench`、`annotate` 在代码里不出现。
