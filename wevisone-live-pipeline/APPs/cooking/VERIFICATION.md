# 原型验收记录 · 2026-11-07

## APPs 目录迁移验证

来源为 `codex/supervision-information-bridge` 的 `d911e36`，本次PR将其 `cooking/` 应用整理至 `APPs/cooking/`，适配启动路径和使用说明，目标分支为 `main`，提交PR不表示已经合并。Python 包名仍为 `cooking`，模块及 Python 测试从 `APPs/` 运行；主随行助手及其桥接代码未随应用导入。

本次迁移后实际通过 Python128项（包括5项新增启动路径回归）、JS96项及 SDK Linux/Android build（70文件、6份JS）。独立18778服务从 `APPs/` 启动，控制台HTML与源文件逐字节一致，59张PNG逐一返回200且字节一致；四人份八步到served、油30毫升／生抽20毫升记录、撤销与重做均通过。此项是迁移后的HTTP与构建验证，不替代原生模拟器画面验证。

30秒视频完整保留，SHA256仍为 `99e2210f4bb96ce730ccf8203d4c61580c3027ce4de5d84ff703f391853fc618`。没有重新录制视频，也没有新增真人麦克风或原生画面验收。以下 V5/V4/V3 的端口、提交、包哈希、截图与 `.runtime/` 路径均属于旧分支／原工作区的历史证据，未复制到新应用目录；历史中“不合入main”等流程描述只指当时交付，当前以本节和本次PR为准。

## V5 最终交付：清晰文字、独立动画与30秒语音实录

本节覆盖最终版本；以下 V4/V3 的84秒视频、旧包和旧布局仅为历史记录。交付视频及方法见 [demo/README.md](demo/README.md)。用户授权发布到现有 `codex/supervision-information-bridge` 分支，保留桥接功能，不合入 main。

| 检查 | 最终结果与证据 |
|---|---|
| 自动检查与构建 | Python cooking 123项、JS 96项通过；SDK Linux/Android build/package通过，实际运行验证Linux模拟器。没有独立配置的lint或TypeScript任务，JS语法由SDK构建校验 |
| 文字与数量 | 食材／调料名称完整显示，备料两行24px、动作28px；隐藏重复说明与空闲计时器，真实计时／错误仍保留。原生2/4/12人猪肉分别250/500/1500克，人数变化不推进步骤；澄清短句与食材无重叠 |
| 独立运动 | 40ms时钟对已安装图层插值，刀与食物共享时间；业务帧未Accepted期间暂停计时，Accepted不代替Presented。新画面在资源加载、220ms淡入完成及随后真实Presented后才报告显示完成 |
| 平滑程度 | 最终视频选定1秒裁区中，切菜8个、翻炒9个显著不同像素姿态，旧基线分别3/5。此指标抑制压缩噪声，不代表实际应用FPS；30fps仅指录屏采样 |
| 单次装盘与保护 | 1200ms装盘只播一次，完成后两帧差异0px，预览返回终姿差异0px；澄清主图冻结0px。专注往返、预览禁止误完成、撤销生抽保留油／重新确认恢复均通过 |
| 30秒实录 | 连续30.000秒、640×480、900帧，八次真实 `/audio` → ASR → voice状态 → 原生Presented；最后完成回执29.504秒。实际记录油15mL、生抽10mL。首／中／末帧逐张目视检查 |
| 音画因果 | 合成PCM以20ms块实时进入录屏音轨，整句结束后同PCM提交ASR；首／末语音相关性0.99981/0.99991，偏移与漂移均0。没有加速、隐藏文本跳步或事后补旁白；不是新增真人麦克风验收 |
| 浏览器 | 实际1440/390宽度，scrollWidth与viewport一致；全部食材标签文字Range位于框内，图集0/50/100%均实际出现。四人八步操作至8/8，装盘后多次采样保持同一终姿；最终fresh session 0 errors/0 warnings且无4xx/5xx |
| 用户实例 | 备份后更新18776/28076，保持revision57、本餐、步骤、确认、回复及原指令；ASR available且取得新鲜原生显示心跳。测试18777/28077与自有Xvfb清理完成，用户实例保持运行 |

最终视频SHA256：`99e2210f4bb96ce730ccf8203d4c61580c3027ce4de5d84ff703f391853fc618`。录制包SHA256：`62c71e6a0041ad764f09334f8ba2c3e59c730c96c1c1bab2ced7cbed5ef11178`；用户重建包：`91961dbd4353c0b0177f4e7c3d9769c06333f278c8ee019a30b0680389431bc4`，生产源码一致，重建打包产物不要求字节一致。

本机证据在 `.runtime/evidence/tutorial-voice-native/`：`final-voice-result.json`、`commands-timecodes.json`、`final-audio-causality.json`、`final-motion-measurement.json`、`final-visual-qa.json`、`final-undo-pass.json`、`cleanup.json`。浏览器证据在根目录 `output/playwright/smooth-final-*`。用户备份与重启审计为 `.runtime/evidence/voice-motion-restart.json`，未提交数据库或运行日志。

桥接集成：功能提交 `554b74453c22c5836c833704c2fc76f5192e6963` 正常合入原桥接提交 `06d1ff55c14361793a3560c3b26c6185621511bb`，合并提交 `224278ee62784125affba9635dc83624f9ee98ed` 无冲突。合并后的 cooking Python123项、JS96项再次通过，SDK检查70文件／6份JS并成功打包。根项目Python运行12项，11通过、1因未配置 `SUPERVISION_SOURCE` Gateway checkout跳过；根分页JS2项通过。根桥接代码未改动，仅增加README入口；该跳过项不能视为Gateway端到端通过。原工作区用户README、server.py和未跟踪test_setup.py逐文件哈希保持不变，未带入交付。

合并后另从隔离worktree启动独立18778服务和数据库，真实浏览器重验八步至served、2/4人用量、加油确认／撤销／重做、30mL油及20mL生抽记录、预览保护与返回状态不变。桌面1440及手机390无溢出或标签截断，fresh session 0 JS errors/0 warnings、无HTTP4xx/5xx。证据在外层 `.runtime/evidence/delivery-bridge/`；独立服务与浏览器均已清理，用户18776和前台窗口保留。

曾试验设备AnimationClip，修复同步流程后仍分别耗时44.300秒、39.740秒，未满足短片目标；最终生产使用独立时钟及保留图层属性更新，没有将试验版性能或失败结果记为最终成功。最终原生日志无资源admission或semantic错误；活动图片估算247668/524288字节不含字形、缓存、瞬态，不能替代运行验证。

当前仍是逐句录音识别后更新步骤，非持续监听、摄像头观察或Unity实时3D。短片明确指令走本地规则；Zion历史真实模型验证见下文，不把本片当作云端模型验收。未新增真人厨房噪声、实物眼镜或Android真机验证。

## V4 最终交付：切块、名称、数量与完整八步实录

最终美术按用户选定的青椒切块制作：正刀抬起、直落接触、切块分离三态，固定100×80窗口合成300×80图集。18张PNG仅含绿色和透明通道，主图384×166；两种数量道具各24×40，17个食材／调料标签使用原生文字，锅刀铲不加名称。素材校验在 `.runtime/evidence/tutorial-polish/chunks-final/validation.json`。

| 检查 | 最终证据 |
|---|---|
| 自动检查 | Python123项、JS86项通过；最终SDK Linux/Android build/package通过，实际运行验证Linux模拟器 |
| 原生流程 | `tutorial-chunks-native/flow-pass.json`：24个事件，八步和成菜均有真实截图及Presented，含油／生抽确认、撤销、回忆、只读预览和合成ASR回归 |
| 动作与状态 | 同revision切块主区域变化3239像素，调味变化748像素；三态原生裁图可见接触与块分离，澄清冻结仍为0像素差异。时间不推进任务 |
| 数量 | `quantity-and-three-states.json`：3个=示范1+待切2；1.5个=1+半个；6个=1+5；18个=1+5并明确另12个未画。改人数不改变步骤确认。备料也验证三整椒与一整加半椒 |
| 标签与布局 | 实际原生帧逐页检查名称、数量和食材位置；实际浏览器1440px与390px无横向溢出、动作裁切或标签互叠。手机说明标签曾重叠约1.5px，已仅调整控制台小屏间距后复验；最终资源全200，无JS或网络错误 |
| 用户实例 | 备份后更新18776/28076，保持原revision56的本餐和确认；以相同人数刷新指导文案至revision57，meal、步骤状态和确认记录未变。当前两人辣椒炒肉切椒，实际Presented508.18ms，本地ASR可用。这个单次延迟不含语音采集或识别 |
| 完整视频 | `native-complete-steps-1-to-8.mp4`：连续84.334秒、640×480、约12fps采样、1011帧、12个页面；根据实际视频文字区域校正时间码，各页可见至少6秒，首／中／末帧已查看。包含油15mL、生抽10mL、回忆、撤销回调味和重新确认。全部由脚本文字输入触发，不是真人语音或自动观察 |

最终独立证据在 `.runtime/evidence/tutorial-chunks-native/`，视频时间表为 `commands-timeline.md` 与 `commands-timecodes.json`。用户窗口证据为 `chunks-live-native.png`、`chunks-live-state.json`、`chunks-live-windows.json`，备份归属记录为 `chunks-restart.json`。用户安装包SHA256：`b830103341eed77016e458950ffe09d41c9bb8a78cef604d7a1745f0f0f335af`。最终浏览器截图为 `output/playwright/tutorial-chunks-live-{desktop,mobile}.png`。视频与时间表已复制到工作区根目录，复制哈希一致。

`final-validation.json` 汇总最终46次真实Presented与数量、三态、流程、录屏结果。`cleanup.json` 记录测试进程全部按归属清理，18777／28077已关闭，用户18776／28076继续运行。

资源边界经过实际失败再修复：精修后的旧大Dock在切肉到加油时已占505664／524288字节，再申请21888字节失败。改为每帧实际显示尺寸32×24，四图集从98304降为24576字节；保持主图细节。修复后的前一版同实例48事件无资源拒绝；最终切块版再覆盖数量边界、全流程和84秒录屏，无admission或semantic错误。最终活动纹理最坏估算243456字节不含字形、缓存及延迟回收，不能替代上述原生验证。首次和精修失败日志保留，未记为成功。

仍未实现持续免按键监听、自动断句、TTS、摄像头识别和Unity运行时；实时交互是逐句录音识别后更新状态。未新增真人厨房噪声、实物眼镜、佩戴或Android真机验证。工作保留在用户要求的feature分支，未合并主分支。

## V4：八步特写、动态 Dock 与调料确认（精修前历史快照）

本节保留美术精修前的独立功能验收。以下帧和包属于当时的测试版本；最终切块素材和用户实例状态以上方最终交付记录为准。后文V3.1／V3的live更新记录也仅指对应历史版本。

| 检查 | 实测结果与范围 |
|---|---|
| 自动检查 | Python 123 项、JS 79 项通过；覆盖八步 guidance、调料确认与撤销、旧任务版本、原生资源释放与显示围栏、Dock、长建议确认保护、专注实际差异 |
| 独立原生流程 | `flow-pass.json`：规则模式独立 `18777/28077`，24 个事件通过；`prep → cut_pepper → cut_meat → oil → pepper → meat → season → finish → served` 全部取得实际帧与对应 Presented |
| 明确确认与回忆 | “油放好了”写入四人份食用油 30 毫升；“生抽放好了”写入生抽 20 毫升；“刚才放生抽了吗？”只读取证据，不推进步骤；来源、步骤和当时用量均保留 |
| 撤销与人数变化 | 撤销生抽确认只移除生抽，保留之前的油记录；重新确认恢复。四人份全部确认后改两人，已加入油 30 毫升／生抽 20 毫升未改写。浏览器另测油 30 毫升确认后改三人，后续生抽计划变 15 毫升 |
| 真实合成语音 | 预录合成 WAV → 实际本地 ASR → `oil` 到 `pepper` → 语音来源油 30 毫升记录 → 原生 Presented；HTTP 输入到 Presented 单次 2383.65 ms，处理 835.95 ms；不含录音采集时长，不是延迟分位数，也不是新增真人麦克风验证 |
| Dock 与动作 | 四个原生小图集按真实步骤显示活动／完成状态；相同 revision 15 的切菜与 Dock 两帧有 1074 像素变化。时间只移动像素，不推进做饭 |
| 澄清保留当前菜 | 实际规则输入“放了吗？”产生澄清，不是种子 fixture；保留调味特写、实际操作与油记录，独立区域提问。同 revision 26 的画面裁区变化 0 像素，示意动作和 Dock 均暂停 |
| 专注／总览 | 最终原生 `overview → focus → overview` 均 Presented，meal／steps／ledger 不变。专注放大动作、隐藏下一步并减暗导航；导航平均绿值 0.12007 → 0.0480433，变化 3669 像素 |
| 预览保护 | 番茄预览时保留当前辣椒任务；完成／撤销均被阻止，返回后恢复八步教程；原生控制继续绑定已 Presented 的任务版本和操作语义 |
| 旧版本恢复 | 独立真实 SQLite fixture 恢复缺省版本为 1 的四步任务及确认记忆，继续从 `pepper` 到 `meat`；显式新建后才变八步版本 2。此项是数据库恢复验证，不是用户 DB 或旧版本原生恢复展示 |
| 真实 Zion | 独立 DB 的真实模型请求提出“本餐改为4人”待确认方案，确认后版本 2、八步与四人份用量正确；模型解释 6419.99 ms、请求 6424.86 ms。原生 24 事件流程是 rules-only，不能当作模型端到端验收 |
| 真实浏览器 | 独立服务实际确认／撤销、改人数与用量、图片加载通过；桌面 `scrollWidth=innerWidth=1440`、手机均为 390。最终只读刷新根页、状态、manifest、四 Dock、192px 导航、步骤图与刀图共 10 个请求全 200，无页面 JS 异常 |
| 清理与用户实例 | 独立服务、Client、Xvfb 和 helper 已按归属清理；18777／28077 关闭，用户 18776／28076 保持。未因本轮验收更新用户任务或新建用户演示 |

原生资源失败没有记成成功：初版完成画面回待命时，已有 413680／524288 字节资源，再申请 127488 字节背景被拒绝，随后出现 `semantic-capture-fault`。修复使用公开 `Image.resetSource()` 释放旧源、未使用特写／运动层／Dock 图集，切换模式先释放旧场景。小导航改为 192×83 单背景（31872 字节运行时图片数据），不带全尺寸运动层与盘子。主特写仍为 384×166；估算活动纹理约 257664–278214 字节，不包含字形、缓存与转换瞬态，不能替代真实 admission 检查。修复后的完整流程与最终专注对照未出现 admission 拒绝或语义显示故障。

主要本机证据位于忽略目录 `cooking/.runtime/evidence/tutorial-native/`：

- `flow-events.json`／`flow-pass.json`：24 个状态、调料证据、原生场景与 Presented 回执。
- `01-prep.png` 至 `13-served.png`、`14-resize-keeps-actuals.png`、`17-recipe-preview.png` 至 `20-return-tutorial.png`：对应真实原生帧；`05-pepper-synthetic-audio.json` 标明合成录音及真实 ASR 范围。
- `motion-result.json`、`clarification-frozen-result.json`、`focus-result.json` 及对应截图：实际运动、暂停和布局对照。
- `legacy-recovery-result.json`：明确标注独立数据库 fixture 的旧版恢复结果。
- `native-first-resource-failure.log` 保留首次失败，`native-flow-pass.log` 与最终 `native.log` 保留修复后记录。
- `planned-active-budget.json`：估算边界；`build-evidence-flow.json` 与 `build-evidence.json`：完整流程包及最终专注包的来源哈希，均不代表当前美术精修包。
- `cleanup.json`：已无自有测试进程，用户端口保留。

真实 Zion 独立证据另在 `.runtime/evidence/tutorial-zion.json`。浏览器截图在 `output/playwright/tutorial-{oil-desktop,oil-mobile,season-desktop,final-desktop,final-mobile}.png`；这些是测试时的功能画面，不是最新精修素材的视觉验收。

当时待完成的美术精修、资源过渡、用户实例备份升级与响应式复验已由顶部最终交付记录覆盖；真人厨房噪声、实际佩戴、Android真机和最终参赛材料仍未完成验收。

## V3.1：预览与当前任务、输入语义和短期上下文

用户明确问题是“串台”：按键操作和屏幕内容不对应。本轮修复预览 B 时仍可完成 A、原生新状态抢先改变旧画面按钮语义、澄清问题藏在底部的问题。保留 `feature/cooking-copilot`，不按通用交付流程合并其他分支。

| 检查 | 结果 |
|---|---|
| Python | 全部 110 项通过；预览内重复完成／撤销受保护，批量先返回再完成也不会绕过原始状态校验 |
| JS | 全部 59 项通过；覆盖 Presented 与按钮绑定、录音开始／结束语义、后台恢复、预览／当前任务、澄清冻结、连接提示和手机长问题展开 |
| 既有工程 | 13 项回归通过；未修改既有根目录服务等用户改动 |
| 菜谱用量 | 4 人辣椒炒肉为猪肉 500 克、生抽 20 毫升；预览不改变本餐步骤，控制台分别列出两者用量 |
| 真实 Zion | 独立 SQLite：当前番茄炒蛋、刚预览紫菜蛋花汤，追问“刚才那道菜怎么做”正确指向汤，本餐不变；最终样本 6658.73 ms |
| 真实浏览器 | 独立 HTTP 服务：预览另一道菜／同菜、返回、4 人用量与按钮禁用实际操作通过；1440px 与 390px 无横向溢出，成功场景无页面异常 |
| 实际原生 | 独立 18777/28077：辣椒备菜→翻炒→撤销，番茄预览→阻止完成和撤销→返回→完成，取得对应真实帧与 Presented；Client 实际点击“右”再“确认”返回当前做饭，854 ms 样本 |
| 用户当前实例 | 已更新 18776/28076 并重新置前；revision 53、本餐、步骤、确认记录和原语音澄清均保留；新鲜 Presented 心跳、ASR available，截图 `context-live-native.png` |
| 最终语音回归 | 明确标注的 2.069 秒合成录音→真实本地 ASR→辣椒 pepper 到 meat→原生 Presented，1884.51 ms 样本（不含录音时长）；不是新增真人麦克风验收 |

模型首次缺少指代规则时错误选择了正在做的菜；没有将其记为成功。最终加入当前预览和同餐历史的指代优先规则后重测通过。对话上下文只取本餐最近六条持久化请求，待确认建议标为 proposed，阻止操作保留实际拒绝消息，不将预览或建议当成已执行。

实际原生输入检查发现：Mono 绿光窗负责输出，发送物理方向键没有进入应用。输入由 Client 的“应用输入”导航控件提供，HUD 底栏已明确标注 Client；网页控制台也可操作。不能把 SDK 边界单元测试当作 Mono 窗口键盘操作成功。

当前用户实例安装包 SHA256：`2488afbb3d1ca9dbd24153a3597eb810491837c6b23db1b9ca1802d4f9b1a7e4`。SDK Linux/Android build/package 通过；实际运行只验证 Linux。重启只终止已核对 PID、参数、子进程和进程组归属的 Cooking 进程，并先用 SQLite backup 备份用户任务；`context-restart.json` 留有归属与备份记录。

证据在忽略目录：`.runtime/evidence/context-zion.json` 保存最终结果及之前失败尝试；`.runtime/evidence/context-native/` 保存独立原生帧、输入回执和运行日志；`output/playwright/final-live-*` 为真实 HTTP 浏览器截图。浏览器验收期间曾用自然语言访问 rules-only 测试服务而收到预期 503；成功流程使用明确规则指令，不宣称该测试接通了模型。

实时陪做边界：当前逐句录音提交，不是持续监听；自动断句、语音播报、摄像头步骤识别、自由生成菜谱和逐项调料操作记忆均未实现。真人 revision 53 的“我现在想要去做一个。”已识别并取得 Presented，因缺菜名请求澄清；HTTP 输入到显示 8234.14 ms，模型解释 6881.21 ms，不含录音时长，也不是延迟分位数。

## V3：原生绿光微缩厨房

已在当前可见的 IrisView 实例（28076）加载动态厨房，最终安装包 SHA256 `f2617d0de9740bb2214a58912b44e06b07d40254a95b8e26ab750b548fc2f82c`。画面由原创三维模型渲染素材和独立运动图层组成；不是 Unity 实时三维场景，也不是播放整幅静态设计稿。

| 验收 | 证据 |
|---|---|
| 备菜／翻炒／煮汤／撤销 | 独立测试服务与原生 28077 实际操作，最终素材正确加载后取得对应阶段 Presented |
| 相同步骤有运动 | 最终 revision 39，两帧间隔 0.302 秒，厨房区域 910 像素发生变化；8 帧采样状态始终 revision 39 |
| 真实语音推进步骤 | 合成普通话“这一步完成了”→真实本地 ASR → `0-boil` 到 `0-finish` → 原生 Presented；不是固定文本注入 |
| 语音延迟样本 | 上述请求处理 772.43 ms，HTTP 输入到 Presented 1794.95 ms；不含约 2.069 秒的录音内容时长，不是分位数 |
| 自然语言查询与建议 | 真实 Zion 菜谱查询和待确认方案通过；只读预览不改本餐，待确认方案不提前替换场景 |
| 人数、计时、布局 | 人数变化显示相应小盘子；计时到期保持当前步骤；专注／总览切换原生验证通过 |
| 图片资源限制 | 600×260 图层曾触发资源 admission 拒绝；最终主纹理 384×166，刀／铲／蒸汽按透明边界裁小，真实原生通过 |
| 自动检查 | 40 项 JS 测试通过，含实际 PNG 尺寸／裁切元数据／资源预算、加载完成与 Presented 双重门槛；103 项 Python 回归通过；Linux/Android build/package 通过 |
| 独立评审 | 修复了待确认方案已冻结却回执称动画运行的问题；复核无剩余代码阻塞项 |
| 当前可见实例 | revision 52“辣椒炒肉”备菜，chopping 动作；新输入取得真实 Presented。3 秒目标窗口录屏已保存 |

最终证据：

- `.runtime/evidence/green-native/REPORT.md`：独立运行的完整记录，临时 18777/28077 已关闭。
- `green-native/final-01-prep.png`、`final-04-stir.png`、`final-08-soup-boil.png`、`final-11-after-voice.png`：最终素材的真实原生画面。
- `green-native/final-motion-a.png`、`final-motion-b.png`、`motion-proof.json`：相同状态下的实际动态证据。较早的 `final-02/03` 恰逢相同动作相位，不能用作动态差异证明。
- `green-native/synthetic-step-result.json`、`server/presentations.jsonl`：真实合成语音推进步骤与显示回执。
- `.runtime/evidence/green-live-native.png`、`green-live-motion.mp4`：当前用户可见的 28076 窗口截图及 640×480、3 秒录屏。录屏采样 10 fps，不代表测得的应用帧率。
- `.runtime/evidence/green-live-state.json`：当前演示起点。此前本餐已完成，新建演示前以 SQLite backup 保存 `.runtime/meal-before-green-demo.sqlite`；历史记录也保留。

边界：没有新增真人麦克风验收；用户先前确认能识别，本轮以明确标注的合成录音验证后续场景联动。Android 真机、实物眼镜和佩戴可读性未测。计时器保持独立，动画不推断熟度、不代替用户确认。

## V2：语音导入与 Zion 理解

用户已反馈真人说话可以识别，随后指出文字不能导入。修复将转写回填可编辑输入框；录音期间的新编辑不会覆盖，错误响应仍返回转写。模型理解自然表述，查菜谱只读，修改任务／长期偏好须先预览确认。长期偏好保存在本地 SQLite，与本餐确认和重试记录原子提交。

| 检查 | 实际结果 |
|---|---|
| Python 功能及回归 | `cooking-venv/bin/python -m unittest discover -s cooking/tests -q`：103 passed |
| 原生及控制台 JS | Node `--test cooking/glasses/tests/*.test.js`：16 passed |
| 既有项目回归 | SDK venv `-m unittest discover -s tests -q`：13 passed |
| 模型真实端到端 | 独立临时 SQLite + HTTP + Zion，菜谱问题、任务方案确认、偏好保存／继承／忘记全部通过 |
| 真实语音输入链路 | 浏览器发送合成普通话 PCM → 本地 ASR → Zion → 可编辑文字及菜谱；HTTP 200，7348 ms，meal/steps 未变 |
| 浏览器错误／编辑保护 | 真实 Chromium、明确模拟响应：成功回填、503 保留转写、录音期间编辑不覆盖通过 |
| 响应式界面 | 390px 与 1280px，方案／转写／偏好／菜谱卡片实际渲染，无横向溢出 |
| SDK | Linux/Android 构建通过；Android 真机未测 |
| 原生运行恢复 | 清理了仅属于 Cooking 的旧子进程并重新打包运行；最终只读菜谱请求 revision 50 实际 `Presented`，295.75 ms，原端口 28046 未触碰 |

4 次真实 Zion 解释分别耗时 7715.80、5675.41、5385.69、5458.12 ms；本地确认约 7–9 ms。这是单次样本，不是端到端延迟分位数。模型服务失败会明确报错，不能以本地规则结果宣称模型成功。

证据（均位于忽略的本机运行目录）：

- `evidence/v2-zion-integration.json`：独立临时 HTTP 服务的真实模型链路，测试结束已关闭并清理数据库。
- `browser-real-audio-recipe.png`：真实 ASR/Zion 后的输入框和只读菜谱；没有模拟后端响应，没有使用真人麦克风。
- `browser-real-audio-evidence.json`：真实浏览器音频请求、转写／输入框一致、recipe kind 和本餐未变的记录。
- `evidence/native-v2-recipe.png`：实际 Cooking 模拟器菜谱预览；运行验收发现长菜谱三行截断后，改为首步摘要，完整菜谱保留在控制台。
- `evidence/native-v2-recipe.json`：最终只读请求到原生显示的回执，meal/steps/timers/confirmations 均未改变；此延迟不含 ASR/Zion。
- `browser-audio-error-preserved.png`：模拟模型失败时，真实浏览器保留转写。
- `browser-proposal-mobile.png`、`browser-proposal-desktop.png`、`browser-recipe-mobile.png`：明确使用测试状态的卡片视觉验证。

范围：三份示例菜谱；Zion 已接入，Unity／团结、LightMem 未接入。真人噪声场景、佩戴设备、最终参赛视频／提交说明未验收。工作保留在用户要求的 `feature/cooking-copilot`，未合并主分支。

## V1 历史验收（以下是升级前证据）

结论：V1 可交付为本地原生原型。原生运行、显示更新、官方 Client 文字测试注入、真实离线 ASR、本餐状态与浏览器控制台已分别验证；当时真人麦克风和完整赛事验收仍未完成。以下未接入模型等表述仅指 V1。

## 代码与运行检查

| 检查 | 实际结果 |
|---|---|
| Python 新功能测试 | `cooking-venv/bin/python -m unittest discover -s cooking/tests -v`：41 passed |
| 原生 JS 边界与格式测试 | SDK Node 24.13.0 `--test cooking/glasses/tests/*.test.js`：8 passed |
| 既有工程回归 | SDK venv `-m unittest discover -s tests -v`：13 passed |
| Python 编译 | `cooking-venv/bin/python -m compileall -q cooking`：通过 |
| SDK build/package | 实际构建及打包通过，包含 Linux/Android；仅验证 Linux 模拟器运行 |
| Windows 入口 | 实际执行 `Start-Cooking.ps1` 成功，确认新的 Presented 心跳并打开控制台 |
| 原生运行 | WSLg 可见实例端口 28076；独立测试用 28077 已停止；原端口 28046 未改动 |
| 独立评审 | 首轮 3 项问题修复后复审通过：回忆显示、隐藏计时器、过期启动就绪证据 |

构建不能证明实际显示。原生首次运行发现 1px Board 分隔线导致 `program-projection` 失败；改用原生文字笔画后，实际帧与 `Presented` 回执通过。

## 实际运行证据

本机证据位于 `cooking/.runtime/`，不提交录音、数据库、二进制或日志到 Git。

- `evidence/native-overview.png`：真实模拟器窗口，总览布局。
- `evidence/native-focus-recall.png`：真实模拟器窗口，专注布局显示最近确认与当前步骤。
- `evidence/native-client-text-test-injection.json` 及同名 PNG：官方 `FUSIONUI_DEMO_TEST_USER_TEXT` → Client `--test-user-text` → 公共 `takeTextInput()` → 后端 revision 8 → 实际原生 Presented。属于测试注入，不是物理键盘操作。
- `synthetic-audio-evidence.json`：合成普通话录音 → 本地 faster-whisper → 真正修改本餐；约 1010 ms，包括 HTTP/识别/状态处理，不包含当时未运行的原生显示。
- `evidence/synthetic-audio-to-native.json`：最终版本合成普通话 PCM → 真实离线 ASR → 本餐状态 → 可见 WSLg 原生 Presented，单次实测 1430.26 ms；不包含录音采集，也不是延迟分位数。
- `evidence/native-latency-10.json`：可见 WSLg 实例独立运行时，10 次 HTTP 文字指令到原生 Presented 回执。P50 383.395 ms，P90 630.17 ms，范围 243.10–673.73 ms。**不含真人输入或 ASR，不能当作语音全链路延迟。**
- `presentations.jsonl`：与 request ID、revision 绑定的实际显示回执。只有 Presented 后才发送，过期版本不纳入当前显示。

ASR 使用样例菜名作为解码提示，不生成固定转写。实测“今晚两个人，七点开饭，做番茄炒蛋和紫菜蛋花汤”成功；另一条录音把“灶”听成“造”，应澄清而非自动替换。模型、哈希与精确时延见 `SPEECH-SETUP.md`。

## 浏览器验收

直接使用 Playwright 操作本地控制台，没有创建 E2E 测试脚本：

- 输入、修改人数／灶位、确认步骤、撤销确认、回忆、切换总览／聚焦、创建计时与取消计时、未知菜谱澄清均实际操作通过。
- 桌面 1280×720 与移动 390×844 截图经过视觉检查；移动窄屏文字裁切已修复，实测 scrollWidth=390、innerWidth=390，无水平溢出。
- 截图在工作区 `output/playwright/cooking-desktop.png`、`cooking-mobile.png`。
- 首次 favicon 404 已修复；服务重启时出现预期的连接失败，服务恢复后正常。未将重启期间的网络错误隐藏为“零错误”。
- 麦克风按钮连接了实际 Web Audio PCM 采集，但本轮未启动真人麦克风；这项交互未验收。

## 对照赛题的边界

| 验收方向 | 本轮证据与不足 |
|---|---|
| 新需求 | 两种示例菜谱、人数／灶位／时间解析和排程真实执行；开放自然语言未实现 |
| 内容修改 | 状态测试、实际控制台与原生帧通过 |
| 重点／布局 | 总览和聚焦实际原生截图通过 |
| 跨方式交互 | 真实合成音频 ASR + 独立文字纠正通过；原生真人麦克风仍待验收 |
| 歧义／确认 | 未知食材、语义不支持、计时取消歧义、确认／撤销有测试及部分实际交互 |
| 服务失败 | ASR 失败单元测试、服务重启后的实际连接异常与恢复；未完成全套现场故障注入录像 |
| 连续请求 | 版本冲突、跨连接写入、原生录音版本绑定和过期丢弃测试通过 |
| 显示边界 | 原生中文换行／截断测试、真实截图；浏览器移动裁切修复。长时佩戴可读性未测 |

尚未产出最终 120 秒参赛视频或 2 页提交说明；尚未接入 Zion、Unity／团结、LightMem 或通用大模型。保留 `feature/cooking-copilot` 分支，不合并既有主分支。
