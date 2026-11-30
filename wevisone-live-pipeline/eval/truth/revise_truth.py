"""Apply the user's §6.2 annotation corrections; retain draft status."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def interpolate(anchors):
    rows = []
    for i in range(80):
        ts = i * 0.5
        if not anchors[0][0] <= ts <= anchors[-1][0]:
            continue
        a, b = (anchors[0], anchors[-1])
        for x, y in zip(anchors, anchors[1:]):
            if x[0] <= ts <= y[0]:
                a, b = (x, y)
                break
        f = (ts - a[0]) / (b[0] - a[0]) if b[0] != a[0] else 0
        rows.append(dict(frame_id=i + 1, source_ts=ts, box=[round(x + (y - x) * f, 1) for x, y in zip(a[1], b[1])], reviewed=True, position='manual_keyframe_anchors_interpolated_spotchecked'))
    return rows
p = ROOT / 'eval/ground_truth.draft.json'
j = json.loads(p.read_text())
objects = {o['id']: o for o in j['objects']}
for o in objects.values():
    o['level'] = 'must' if o['canonical_name'] else 'optional'
    o['reflection'] = False
objects['left_food'].update(canonical_name='粉面饭', category='餐厅', level='must', first_readable=0.5)
objects['nayuki'].update(first_readable=22.0, frames=interpolate([(20, [245, 218, 290, 270]), (22, [210, 150, 302, 225]), (24, [90, 125, 265, 215]), (26, [0, 50, 240, 200]), (28, [0, 25, 165, 150]), (31, [0, 0, 70, 110])]))
objects['direction'].update(first_readable=26.0, components=['中区', '高德置地夏广场', '花城汇北区', '巴黎·夜巴莎', 'P4 P2', '妇儿中心站', '🚻↑'], frames=interpolate([(20, [390, 205, 490, 220]), (22, [375, 170, 510, 191]), (24, [355, 145, 540, 170]), (26, [340, 116, 555, 145]), (28, [320, 40, 605, 65]), (29, [315, 0, 665, 42]), (29.5, [315, 0, 665, 20])]))
objects['restroom'].update(category='厕所指引（直行）', first_readable=26.5, direction='直行', components=['🚻', '↑'], frames=interpolate([(22, [490, 170, 510, 191]), (24, [515, 145, 540, 170]), (26, [528, 122, 550, 144]), (28, [570, 40, 605, 65]), (29, [621, 21, 654, 42]), (29.5, [635, 0, 665, 20])]))
objects['taekwondo'].update(canonical_name='辣椒泰拳', category='运动场馆', level='must', first_readable=36.0, frames=interpolate([(35, [620, 235, 650, 280]), (36, [625, 219, 655, 269]), (39.5, [660, 175, 715, 260])]), notes='重新核对原图：招牌在画面右侧远处门楣竖牌，不在左侧柱子；草稿名称为辣椒泰拳，待用户确认。')
objects['exit'] = dict(id='exit', canonical_name='出口', category='出口标识', level='must', reflection=False, first_readable=29.0, frames=interpolate([(25, [705, 235, 730, 246]), (26, [717, 235, 747, 246]), (29, [785, 218, 825, 230]), (33, [940, 207, 960, 220])]))
objects['reflection'] = dict(id='reflection', canonical_name=None, category='倒影线索', level='optional', reflection=True, first_readable=None, frames=interpolate([(13.5, [870, 150, 960, 205]), (16, [830, 160, 960, 220]), (18, [890, 140, 960, 195])]), notes='玻璃镜面左右反转文字，不计目标首次可读、漏检或误报。')
j.update(objects=list(objects.values()), status='draft', confirmed_by_user=False, revision_source='REFACTOR.md §6.2 用户给出的八处修订；位置经抽帧复核，仍是草稿粗框')
p.write_text(json.dumps(j, ensure_ascii=False, indent=2))
md = ['# 修订后的开发集真值草稿（待确认）', '', '已落实 REFACTOR.md §6.2 八处修订。must 计入指标，optional 和 reflection 只作参考。位置为手工关键帧粗框与抽查后的插值。', '', '| ID | 名称 | 类别 | 层级 | 首次可读（秒） |', '|---|---|---|---|---:|']
for o in j['objects']:
    md.append(f"| {o['id']} | {o['canonical_name'] or '未知'} | {o['category']} | {o['level']} | {o['first_readable']} |")
md += ['', '导向牌复合信息：中区、高德置地夏广场、花城汇北区、巴黎·夜巴莎、P4 P2、妇儿中心站、🚻↑。', '奈雪门头与方灯箱同组，首次可读22秒；反射不作为目标首次可读。厕所为直行指引，首次可读26.5秒。', '辣椒泰拳重新定位至右侧远处竖牌；原左侧柱子框已撤销。', '留出集配置见 datasets.json。开发集和留出集均未获正式确认，结果保持 draft。']
(ROOT / 'eval/GROUND-TRUTH.md').write_text('\n'.join(md) + '\n')
