"""Render small kitchen navigation frames from the original Blender models.

Run Blender --background --python cooking/art/build_navigation.py. This executes
only the scene definitions of build_kitchen.py, before its export pipeline, and
renders fresh 192x83 frames into a separate directory. Original assets stay intact.
"""
import json
import os
from pathlib import Path
import struct

SOURCE = Path(__file__).with_name('build_kitchen.py')
OUT = Path(__file__).resolve().parents[1] / 'glasses/src/assets/navigation'
FRAMES = ['idle', 'pepper-prep', 'pepper-cook', 'meat-cook', 'pepper-finish',
          'tomato-prep', 'egg-cook', 'tomato-cook', 'tomato-finish',
          'soup-prep', 'soup-boil', 'soup-finish', 'served', 'tomato-served', 'soup-served']


def original_scene():
    source = SOURCE.read_text(encoding='utf-8')
    definitions, marker, _ = source.partition('\noverlay_names=')
    if not marker:
        raise RuntimeError('Kitchen scene export boundary changed; review this builder before rendering.')
    namespace = {'__file__': str(SOURCE), '__name__': 'navigation_scene_definitions'}
    previous_width = os.environ.get('KITCHEN_TEXTURE_WIDTH')
    os.environ['KITCHEN_TEXTURE_WIDTH'] = '192'
    try:
        exec(compile(definitions, str(SOURCE), 'exec'), namespace)
    finally:
        if previous_width is None:
            os.environ.pop('KITCHEN_TEXTURE_WIDTH', None)
        else:
            os.environ['KITCHEN_TEXTURE_WIDTH'] = previous_width
    return namespace


def main():
    definitions = original_scene()
    bpy, scene = definitions['bpy'], definitions['scene']
    OUT.mkdir(parents=True, exist_ok=True)
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.render.image_settings.color_depth = '8'
    for index, name in enumerate(FRAMES):
        definitions['clear_models']()
        definitions['setup_stage'](name)
        scene.render.filepath = str(OUT / (name + '.png'))
        bpy.ops.render.render(write_still=True)
        header = Path(scene.render.filepath).read_bytes()[:33]
        if header[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack('!II', header[16:24]) != (192, 83):
            raise RuntimeError('Unexpected navigation bitmap dimensions: ' + name)
        # Check the freshly rendered original, without modifying its pixels.
        image = bpy.data.images.load(scene.render.filepath, check_existing=False)
        pixels = list(image.pixels)
        if any(pixels[offset] != 0 or pixels[offset + 2] != 0 for offset in range(0, len(pixels), 4)):
            raise RuntimeError('Navigation render must use green and alpha only: ' + name)
        if not any(pixels[offset + 3] > 0 for offset in range(0, len(pixels), 4)):
            raise RuntimeError('Navigation render is empty: ' + name)
        bpy.data.images.remove(image)
        print(f'NAVIGATION_FRAME {index + 1}/{len(FRAMES)} {name} 192x83 RGBA={192 * 83 * 4}', flush=True)
    manifest = dict(width=600, height=260, textureWidth=192, textureHeight=83, frames=FRAMES)
    (OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(f'NAVIGATION_READY {OUT}', flush=True)


if __name__ == '__main__':
    main()
