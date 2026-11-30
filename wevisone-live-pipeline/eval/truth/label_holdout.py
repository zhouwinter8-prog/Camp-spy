"""Manual draft labels from all 60 frames per held-out clip. No model truth."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
config = json.loads((ROOT / 'eval/datasets.json').read_text())
LABELS = {'beijing': [('toy', 'LEGO', '玩具店', 'text', 2.5, [(2.5, [422, 230, 485, 285]), (4, [422, 225, 485, 285]), (7, [422, 225, 485, 285])]), ('toy2', 'POP MART', '玩具店', 'text', 9.5, [(9.5, [490, 95, 615, 215]), (10, [480, 90, 615, 220])]), ('guidance', '导向牌', '导向标识', 'text', 7.5, [(7.5, [340, 45, 625, 175]), (9, [335, 50, 625, 180]), (12, [335, 40, 625, 190]), (16.5, [335, 40, 625, 190]), (23, [330, 100, 630, 185]), (26.5, [330, 100, 630, 185])])], 'tianjin': [('sink', '洗手台', '洗手设施', 'object', 2.5, [(2.5, [370, 150, 760, 350]), (4, [80, 130, 930, 500]), (9, [0, 130, 950, 540])]), ('slip', '小心地滑', '警示标识', 'text', 9.5, [(9.5, [565, 70, 655, 290]), (11, [450, 330, 590, 540])]), ('flush', '便后请冲水', '提示标识', 'text', 13.5, [(13.5, [355, 50, 615, 160]), (14, [380, 0, 700, 50]), (22.5, [600, 0, 820, 100]), (23.5, [560, 0, 810, 120]), (26.5, [450, 60, 680, 150])])], 'wheelchair': [], 'restroom_route': [('overhead', '洗手间', '厕所标识', 'object', 0.5, [(0.5, [560, 0, 720, 100]), (1.5, [565, 0, 745, 75]), (2, [520, 0, 680, 60])]), ('wall_icon', '女洗手间右转', '厕所标识', 'object', 3.5, [(3.5, [535, 285, 590, 335]), (5, [520, 270, 580, 340]), (7, [535, 160, 615, 270]), (9, [495, 190, 550, 285])]), ('door', '洗手间', '厕所标识', 'text', 17.5, [(17.5, [580, 200, 655, 260]), (21.5, [565, 45, 755, 175]), (22, [450, 0, 620, 105]), (29.5, [500, 95, 635, 200])]), ('pull', '拉', '提示标识', 'text', 11.5, [(11.5, [580, 225, 620, 285]), (14.5, [605, 265, 650, 325]), (22, [680, 240, 730, 310]), (23.5, [685, 220, 750, 315])])]}

def frames(anchors):
    result = []
    for i in range(60):
        ts = i / 2
        if not anchors[0][0] <= ts <= anchors[-1][0]:
            continue
        a, b = (anchors[0], anchors[-1])
        for x, y in zip(anchors, anchors[1:]):
            if x[0] <= ts <= y[0]:
                a, b = (x, y)
                break
        f = (ts - a[0]) / (b[0] - a[0]) if a[0] != b[0] else 0
        result.append(dict(frame_id=i + 1, source_ts=ts, box=[round(x + (y - x) * f, 1) for x, y in zip(a[1], b[1])], reviewed=True, position='rough_manual_anchor_interpolation'))
    return result
for clip in config['holdout']:
    ident = clip['id']
    objects = []
    for key, name, cat, kind, readable, anchors in LABELS[ident]:
        objects.append(dict(id=key, canonical_name=name, category=cat, kind=kind, level='must', reflection=False, first_readable=readable, frames=frames(anchors)))
    intents = clip['intents']
    if ident == 'tianjin':
        intents = ['找洗手台', '找出口']
        clip['intents'] = intents
    target_ids = [o['id'] for o in objects if ident == 'tianjin' and o['id'] == 'sink' or (ident == 'restroom_route' and o['category'] == '厕所标识')]
    truth = dict(status='draft', confirmed_by_user=False, split='holdout', source=clip['source'], source_sha256=clip['source_sha256'], fps=2, image_size=[960, 540], reviewed_frames=list(range(1, 61)), objects=objects, reminder_target_ids=target_ids, intents=intents, negative_for_configured_intents=ident in ['beijing', 'wheelchair'], limitations=['240张采样帧均已目视检查；标题字幕属于视频叠字，不作为真实世界招牌真值', '名称和粗位置为草稿；少量远处不可读小字未计入 must', '剪辑跳切处插值不作精确定位依据；按时间段与粗方位匹配', '现有长视频场景偏向商场和卫生间，不能据此证明室外泛化能力'])
    (ROOT / 'eval' / f'{ident}.draft.json').write_text(json.dumps(truth, ensure_ascii=False, indent=2))
config['holdout_annotation_status'] = 'draft, not confirmed'
(ROOT / 'eval/datasets.json').write_text(json.dumps(config, ensure_ascii=False, indent=2))
md = ['# 留出集人工标注草稿（待确认）', '', '四段均取现有原视频最初30秒，各60帧；逐帧联系表已目视检查。无循环凑时长。', '', '| 留出视频 | 内容 | 配置意图 | 目标情况 |', '|---|---|---|---|', '| beijing | 北京商场导向牌/店铺 | ATM、充电设施 | 两类均未见，负样本 |', '| tianjin | 天津洗手台及厕间 | 洗手设施、出口 | 洗手台可见，出口未确认 |', '| wheelchair | 轮椅使用无障碍设施 | 药店、咖啡 | 两类均未见，负样本 |', '| restroom_route | 厕所路线、女厕图标和门牌 | 厕所、出口 | 多次厕所指引，出口未确认 |', '', '注意：这些视频包含新闻标题、字幕、镜头切换；字幕不等于真实世界店招。原有素材场景分布偏窄，报告必须保留此限制。', '上述真值尚未获确认；各视频详细标签见同目录 *.draft.json。']
(ROOT / 'eval/HOLDOUT-TRUTH.md').write_text('\n'.join(md) + '\n')
