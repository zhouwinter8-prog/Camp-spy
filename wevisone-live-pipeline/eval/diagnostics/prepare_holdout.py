"""Prepare a predeclared held-out set. No threshold selection on these clips."""
import hashlib
import json
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[1]
SPECS = [('beijing', 'journey-normal/beijing-guomao-full.mp4', ['找自动取款机', '找充电桩'], True), ('tianjin', 'journey-normal/tianjin-full.mp4', ['找出口', '找地铁入口'], False), ('wheelchair', 'journey-normal/wheelchair-mall-full.mp4', ['找药店', '找咖啡店'], True), ('restroom_route', 'journey/restroom-journey-full.mp4', ['找厕所', '找出口'], False)]

def main():
    clips = []
    for ident, relative, intents, negative in SPECS:
        source = ROOT.parent / relative
        folder = ROOT / 'runtime/refactor/holdout' / ident
        frames = folder / 'frames'
        frames.mkdir(parents=True, exist_ok=True)
        if len(list(frames.glob('*.jpg'))) != 60:
            subprocess.run(['ffmpeg', '-v', 'error', '-threads', '1', '-i', str(source), '-t', '30', '-vf', 'fps=2,scale=960:540:force_original_aspect_ratio=decrease,pad=960:540:(ow-iw)/2:(oh-ih)/2', '-threads', '1', '-q:v', '4', '-y', str(frames / '%05d.jpg')], check=True)
        paths = sorted(frames.glob('*.jpg'))
        assert len(paths) == 60
        for offset in range(0, 60, 20):
            sheet = Image.new('RGB', (1600, 1100), '#222')
            draw = ImageDraw.Draw(sheet)
            for i, p in enumerate(paths[offset:offset + 20]):
                im = Image.open(p)
                im.thumbnail((400, 200))
                x = i % 4 * 400
                y = i // 4 * 220
                sheet.paste(im, (x, y + 20))
                draw.text((x + 8, y + 2), f'{ident} {int(p.stem)} / {(int(p.stem) - 1) / 2:.1f}s', fill='white')
            sheet.save(folder / f'sheet-{offset // 20}.jpg', quality=90)
        clips.append(dict(id=ident, source=str(source), source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), start=0, duration=30, fps=2, split='holdout', intents=intents, negative_candidate=negative, truth_status='draft', annotation_path=str(ROOT / 'eval' / f'{ident}.draft.json')))
    config = dict(dev=dict(id='guangzhou', source=str(ROOT.parent / 'p0-context/context-20261106-224827/input/guangzhou-context.mp4'), duration=40, intents=['想喝奶茶', '找厕所']), holdout=clips, split_policy='parameters frozen on dev before held-out inference; only reporting, no held-out tuning', excluded_short_sources={'shenzhen-airport.mp4': 11.24, '03_mall_corridor_negative.mp4': 6.006, '02_airport_transport_negative.mp4': 13, '01_mall_restroom_icons.mp4': 9.009}, negative_definition='相对于配置中的意图；须目视核对。不会复制或循环短视频凑满30秒。')
    (ROOT / 'eval/datasets.json').write_text(json.dumps(config, ensure_ascii=False, indent=2))
if __name__ == '__main__':
    main()
