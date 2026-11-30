  var NAIXUE = [46, 124, 64, 56], WC = [334, 108, 48, 24];
  var DEMO = { icon: 'demo' };
  var SCENES = [
    { t: '01 完全关闭', s: '模式', d: '形象是暗下来的闭眼，不动、没有声波。不听也不看，屏幕上只有这一个图标。', persona: 'off', eye: 'off' },
    { t: '02 仅语音', s: '模式', d: '摄像头关着：形象闭眼，声波跳动表示在听、在想。只靠语音和文字，回答照样出在卡片上。', persona: 'voice', eye: 'busy', right: [{ icon: 'mic', st: 'rec' }], card: { icon: 'mic', title: '奶茶店在哪？', dim: true } },
    { t: '03 视觉开启 · 待命', s: '模式 · 待命', d: '形象睁眼，左右看。还没有任务；最左边的小三角表示这是演示视频。', eye: 'standby', right: [DEMO], hint: '想找什么？' },
    { t: '04 语音输入', s: '新需求', d: '用户说话：形象左边出现话筒，胶囊里的填充跟着音量跳。识别出的话写在卡片上。', eye: 'standby', right: [{ icon: 'mic', st: 'rec' }, DEMO], card: { icon: 'mic', title: '找奶茶和厕所', dim: true } },
    { t: '05 处理中', s: '处理中', d: '形象眯眼；状态栏出现任务图标，四个角一收一放表示正在找（两个任务也只有这一个图标）。', eye: 'busy', right: [DEMO], tasks: [['task', '奶茶', 'seek', 1], ['task', '厕所', 'seek', 1]] },
    { t: '06 候选', s: '待确认', d: '看到像奶茶店的招牌：短角标框，店名写在框上；任务图标带 ?。', eye: 'standby', right: [DEMO], tasks: [['task', '奶茶', 'maybe', 1], ['task', '厕所', 'seek', 1]], boxes: [[NAIXUE, '奈雪的茶', 'maybe']] },
    { t: '07 完成', s: '完成', d: '核实成功：框锁定、闪一下，形象带 ✓。框在画面里时不出卡片。', eye: 'done', right: [DEMO], tasks: [['task', '奶茶', 'found', 1], ['task', '厕所', 'seek', 1]], boxes: [[NAIXUE, '奈雪的茶', 'found']] },
    { t: '08 内容修改 · 文字', s: '换输入方式', d: '用户改用文字“不要奶茶了，找咖啡”：键盘亮 2 s，卡片只写变化。', eye: 'busy', right: [{ icon: 'kbd', st: 'typing' }, DEMO], tasks: [['task', '咖啡', 'seek', 1], ['task', '厕所', 'seek', 1]], card: { icon: 'kbd', title: '奶茶 → 咖啡' } },
    { t: '09 重点与布局', s: '重点变化', d: '“先找厕所”：任务顺序在后台调整，状态栏不变；卡片只用大字给方向。', eye: 'done', right: [DEMO], tasks: [['task', '厕所', 'found', 1], ['task', '奶茶', 'seek', 1]], boxes: [[WC, '', 'found']], card: { icon: 'task', hero: '右前方' } },
    { t: '10 歧义与确认', s: '待确认', d: '“全部清空”和前一句“只停咖啡”冲突：先问，没确认之前什么都不改。镜腿上下选，点按确认。', eye: 'ask', right: [DEMO], tasks: [['task', '咖啡', 'seek', 1], ['task', '厕所', 'found', 1]], card: { title: '全部清空？', opts: ['确认', '只停咖啡'], sel: 1 } },
    { t: '11 语音纠正', s: '跨方式纠正', d: '用户换回语音“不对，是奶茶”：沿用上下文，只改这一项。', eye: 'busy', right: [{ icon: 'mic', st: 'asr' }, DEMO], tasks: [['task', '奶茶', 'seek', 1], ['task', '厕所', 'found', 1]], card: { icon: 'mic', title: '改回奶茶' } },
    { t: '12 服务失败', s: '异常', d: '识别服务没响应：形象半闭带 ！；卡片一行说明，并注明这是注入测试；旧框变暗。', eye: 'error', right: [DEMO], tasks: [['task', '奶茶', 'seek', 1], ['task', '厕所', 'found', 1]], boxes: [[NAIXUE, '', 'stale']], card: { title: '识别重试中 · 测试' } },
    { t: '13 连续请求', s: '旧结果作废', d: '新指令进来时，上一条还没回来的结果直接作废，只显示新的回答。', eye: 'done', right: [DEMO], tasks: [['task', '奶茶', 'found', 1], ['task', '厕所', 'found', 1]], card: { title: '奶茶在左手边' } },
    { t: '14 连接中断', s: '异常', d: '和手机断开：形象半闭带 ！，任务图标变暗带 ×；卡片一行写“连接中断”。', eye: 'error', tasks: [['task', '奶茶', 'miss', 1], ['task', '厕所', 'miss', 1]], card: { title: '连接中断' } }
  ];

module.exports=SCENES;
