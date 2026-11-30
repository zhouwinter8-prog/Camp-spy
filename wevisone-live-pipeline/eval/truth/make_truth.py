"""Expand manually inspected anchor boxes into editable per-frame draft labels.
No inference output is used as ground truth. Coordinates are approximate.
"""
import hashlib
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / 'p0-context/context-20261106-224827/input/guangzhou-context.mp4'
SPECS = [('left_food', None, '餐厅', [(0, [0, 80, 160, 200]), (4, [0, 70, 45, 180])]), ('salon', '漾沙龙', '美发店', [(0, [170, 130, 250, 300]), (7, [0, 130, 90, 340])]), ('shijiao', '拾椒', '餐厅', [(0, [275, 165, 370, 245]), (7, [175, 85, 340, 210]), (13.5, [0, 0, 200, 190]), (15, [0, 0, 100, 160])]), ('yoshinoya', '吉野家', '餐厅', [(0, [350, 210, 390, 300]), (13, [210, 145, 330, 340]), (20, [0, 0, 270, 430]), (25, [0, 0, 70, 400])]), ('lefit', '乐刻健身', '健身房', [(0, [865, 80, 960, 140]), (7, [825, 90, 960, 150]), (10, [940, 80, 960, 130])]), ('bama', '八马茶业', '茶叶店', [(0, [620, 240, 680, 280]), (13, [660, 100, 960, 215]), (19, [745, 45, 960, 170]), (22, [935, 0, 960, 120])]), ('nayuki', '奈雪的茶', '奶茶店', [(13.5, [330, 250, 355, 285]), (20, [200, 220, 260, 270]), (24, [70, 100, 240, 200]), (27, [0, 65, 160, 195]), (31, [0, 0, 70, 110])]), ('xiaonv', '小女当家', '餐厅', [(0, [540, 240, 620, 265]), (17, [520, 220, 760, 270]), (25, [555, 195, 960, 260]), (33, [725, 160, 960, 240]), (39.5, [590, 140, 960, 275])]), ('direction', '中区', '导向标识', [(0, [430, 231, 505, 243]), (15, [405, 160, 500, 173]), (24, [320, 83, 530, 105]), (28, [320, 40, 605, 65]), (29.5, [315, 0, 665, 20])]), ('restroom', '厕所指示牌', '厕所标识', [(0, [500, 231, 505, 243]), (15, [491, 160, 500, 173]), (24, [505, 83, 530, 105]), (28, [570, 40, 605, 65]), (29, [621, 21, 654, 42]), (29.5, [635, 0, 665, 20])]), ('taekwondo', None, '运动场馆', [(30, [170, 275, 185, 350]), (39.5, [185, 212, 245, 370])]), ('far_right', None, '未知店铺', [(0, [510, 245, 545, 285]), (20, [435, 235, 500, 300]), (39.5, [460, 230, 545, 310])]), ('left_menus', None, '广告牌', [(0, [0, 315, 230, 400]), (10, [0, 310, 220, 410]), (20, [0, 400, 40, 535])]), ('lefit_poster', None, '广告牌', [(0, [910, 220, 960, 340]), (10, [805, 160, 910, 360]), (14, [935, 130, 960, 350])]), ('bama_poster', None, '广告牌', [(10, [650, 205, 685, 340]), (20, [810, 180, 880, 380]), (22.5, [905, 150, 960, 430])]), ('xiaonv_poster', None, '广告牌', [(0, [565, 265, 610, 315]), (20, [560, 265, 640, 360]), (29, [630, 235, 815, 410]), (35.5, [880, 200, 960, 425])]), ('left_vertical_far', None, '招牌', [(29, [290, 240, 310, 315]), (39.5, [320, 190, 360, 350])]), ('right_vertical_far', None, '招牌', [(29, [545, 225, 570, 315]), (39.5, [510, 175, 565, 360])])]

def main():
    items = []
    for ident, name, cat, anchors in SPECS:
        frames = []
        for idx in range(80):
            t = idx * 0.5
            if not anchors[0][0] <= t <= anchors[-1][0]:
                continue
            a, b = (anchors[0], anchors[-1])
            for left, right in zip(anchors, anchors[1:]):
                if left[0] <= t <= right[0]:
                    a, b = (left, right)
                    break
            f = (t - a[0]) / (b[0] - a[0]) if b[0] != a[0] else 0
            box = [round(x + (y - x) * f, 1) for x, y in zip(a[1], b[1])]
            frames.append(dict(frame_id=idx + 1, source_ts=t, box=box, reviewed=True, position='rough_manual_interpolation'))
        items.append(dict(id=ident, canonical_name=name, category=cat, frames=frames, notes='草稿；相邻招牌组和广告牌按物理表面记录；未知名称不计名称准确率'))
    truth = dict(status='draft', confirmed_by_user=False, source=str(SOURCE), source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(), fps=2, image_size=[960, 540], reviewed_frames=list(range(1, 81)), annotation_method='逐帧目视核对八张十帧联系表，关键字和图标另查放大图；位置为手工锚点插值的粗框，非像素级人工框。远处无法区分的店牌只标未知组，不能声称完整穷举。', limitations=['远处/遮挡/模糊小字不可可靠命名，草稿存在漏标风险', '招牌框为粗框；正式位置指标需用户修订确认', '奈雪分散店招合为一实体，反射文字不单列实体', '厕所图标和共用导向牌分别标注，允许空间包含'], objects=items)
    (ROOT / 'eval/ground_truth.draft.json').write_text(json.dumps(truth, ensure_ascii=False, indent=2))
    md = ['# 人工真值草稿（待用户确认）', '', '已目视检查全部 80 帧，采样间隔 0.5 秒。粗位置按手工锚点插值；未知招牌保留未知，远处小字仍可能漏标。此文件不宣称已获用户确认。', '', '| ID | 名称 | 类别 | 可见时间（秒） |', '|---|---|---|---|']
    for o in items:
        md.append(f"| {o['id']} | {o['canonical_name'] or '看不清，未知'} | {o['category']} | {o['frames'][0]['source_ts']}–{o['frames'][-1]['source_ts']} |")
    md += ['', '评测将显式标注 draft。完整逐帧数据见 `ground_truth.draft.json`；图片在 `runtime/refactor/frames/`、联系表在 `runtime/refactor/sheets/`。', '两项目标首次远处可见与首次可读应分开理解：微小图标早期仅为数个像素，出现到提醒的延迟会大于可识别画面到提醒的延迟。', '确认方式：请指出名称、类别、时间范围和位置的修订，或明确确认此草稿；没有回复不会自动转为正式真值。']
    (ROOT / 'eval/GROUND-TRUTH.md').write_text('\n'.join(md) + '\n')
if __name__ == '__main__':
    main()
