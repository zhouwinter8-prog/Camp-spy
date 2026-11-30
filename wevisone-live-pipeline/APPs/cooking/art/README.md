# Original miniature kitchen assets

The PNG layers are original procedural Blender models rendered with a fixed
orthographic camera. They are **pre-rendered 2.5D assets**, not runtime 3D meshes.
No external models, textures, baked text, or image generation service is used.
The background Blender process does not access an open interactive scene.

Rebuild on Windows (from the repository root):

```powershell
& 'C:/Program Files/Blender Foundation/Blender 4.5/blender.exe' --background --threads 8 --python APPs/cooking/art/build_kitchen.py
```

To re-render selected images, append e.g. `-- knife steam`. The manifest is
always regenerated. Output is `APPs/cooking/glasses/src/assets/kitchen`.

Composition contract is in `manifest.json`: draw one complete scene texture
scaled to the logical 600 x 260 canvas. Textures default to 384 x 166 because
the native renderer rejects the original 600 x 260 texture. Utensil/steam
textures are cropped to alpha support using Blender's native image buffer. Position
them using each overlay's `bounds`, expressed in logical 600 x 260 coordinates.
`width`/`height` on each overlay describe its actual PNG dimensions.
The standalone plate stays 96 x 64. Scale all logical bounds with the scene.
Set `KITCHEN_TEXTURE_WIDTH` to configure the source render width when rebuilding;
height is calculated from the logical aspect ratio. Use only small translations
or opacity changes for motion, or explicitly supply a utensil rotation pivot.

`served.png` depicts pepper and meat. `tomato-served.png` and `soup-served.png`
provide recipe-specific completion scenes. Steam has separate left frying-pan
and right soup-pot layers. Neither steam nor utensils are baked into the frames.
Animations are illustrative and do not indicate measured heat or food safety.

Verification: all 21 outputs are RGBA PNG, and red/blue channels are exactly zero.
The main image decodes to 127,488 bytes at the native 2-byte pixel format.
One main image plus all four overlays and one plate totals 149,058 decoded bytes;
even six plate instances without deduplication total only 210,498 bytes.
Do not preload every scene: release the previous scene texture before loading
the next to stay within the native 524,288-byte resource pool. The stage contact
sheet and composed prep/cook previews were visually inspected. Actual native
renderer and animated-frame verification belongs to integration.

## Step close-ups

`build_tutorial.py` creates original, separate food and utensil compositions for
the new pepper-pork tutorial: prep, cutting peppers, cutting pork, oil, peppers,
pork, measured soy seasoning, plating, and served. Pork uses broad, rounded cut
pieces with pale fat bands and a distinct uncut layered block. Peppers have a
continuous four-lobed skin and curved stems; cut peppers use short, irregular
chunks with dark skin and a bright cut face throughout the tutorial.
The board has a large rounded footprint and a recessed handhold; the cleaver has
a broad visible face, a real hanging hole, and handle rivets. Cooked ingredients
are spread across the pan so their silhouettes remain legible at native size.
Oil and soy bottles have distinct shapes and values. No Chinese text or
quantities are baked into the pictures. Ingredient and seasoning names are
provided as logical rectangles in `manifest.labels` for native/browser text.

```powershell
& 'C:/Program Files/Blender Foundation/Blender 4.5/blender.exe' --background --threads 8 --python APPs/cooking/art/build_tutorial.py
```

For art review, `TUTORIAL_OUTPUT_DIR` redirects output to a scratch directory and
`TUTORIAL_PHASES=cut_pepper,cut_meat,season` limits rendering to selected phases
and their overlays. `TUTORIAL_COMPOSITES=1` also renders full scenes with their
utensils for inspection. Leave these options unset for the complete production
asset set; composites are review artifacts and are not shipped.

Output is `APPs/cooking/glasses/src/assets/tutorial`. Each main frame is 384 x 166 RGBA PNG,
scaled to the logical 600 x 260 canvas. `manifest.json` maps `frames` to phase
filenames. `phaseOverlays` selects the independent knife, spatula, oil pour,
measured soy pour, steam, or plating layer. The oil stream includes a tipped
bottle; the soy stream includes a filled measuring spoon. Overlay textures use
Blender-rendered crop borders around their alpha support. Each overlay's
`width`/`height` are actual PNG pixels; `bounds` gives logical placement.

The full kitchen remains an existing navigation thumbnail, not part of these
close-up frames. Only green and alpha channels contain nonzero values. These
rendered illustrations do not infer actual cooking progress or doneness.

The pepper-cutting phase uses one transparent 300 x 80 food-only atlas, with
three fixed 100 x 80 frames: before contact, cut, and a pepper chunk separated
to the side. Frame durations are 500/350/650 ms. A separate upright `cutKnife`
layer is 78 x 27 pixels and moves continuously down by 28.7388 logical pixels
from its raised bounds. The pepper stays fixed on the board. The atlas costs
48,000 bytes and the knife 4,212 bytes at the native 2-byte pixel estimate.
The existing meat-cutting knife is unchanged.

`TUTORIAL_MOTION_ONLY=1` updates only the pepper-cutting atlas, its independent
knife, and the related entries in an existing complete manifest. It preserves
the main images, other overlays, quantity props, and ingredient labels. Leave
this option unset for a complete, reproducible rebuild.

Neither prep nor cutting bakes whole peppers into its main image. Separate
24 x 40 `wholePepper` and `halfPepper` props support a quantity-driven inventory
within `quantityQueue`. Cutting's active pepper is in the atlas, so the queue
shows only the remaining quantity. Each prop instance costs 1,920 bytes before
any renderer deduplication. The three static chunks at the board's right show
the target cut shape, not completed pieces or ingredient quantity.
