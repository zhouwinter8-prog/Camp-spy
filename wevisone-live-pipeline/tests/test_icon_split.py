import io
import unittest
from PIL import Image, ImageDraw
from docs.archive.cpu_icon_path.icon_split import split_icons, credible_text, vlm_text_boxes
from assistant.understanding.vision import normalize_reading

class IconSplit(unittest.TestCase):

    def test_mask_text_keep_nontext_components(self):
        im = Image.new('RGB', (180, 60), 'black')
        d = ImageDraw.Draw(im)
        d.rectangle([10, 20, 75, 35], fill='white')
        d.rectangle([120, 17, 130, 39], fill='white')
        b = io.BytesIO()
        im.save(b, 'PNG')
        r = split_icons(b.getvalue(), [dict(text='TESTLABEL', confidence=0.99, box=[9, 19, 76, 36])])
        self.assertTrue(r['candidates'])
        self.assertTrue(all((c['box'][0] > 100 for c in r['candidates'])))

    def test_disagreement_retains_name_without_semantic_confirmation(self):
        e = normalize_reading(['任意名称'], dict(category='未知', candidate_category='餐厅', confidence=0.9, vote_agreement=False))
        self.assertEqual(e['canonical_name'], '任意名称')
        self.assertEqual(e['status'], 'uncertain')
        self.assertFalse(e['confirmable'])

    def test_symbol_like_ocr_does_not_mask_wide_component(self):
        self.assertFalse(credible_text(dict(text='个', confidence=0.99, box=[0, 0, 70, 12])))

    def test_vlm_coordinates(self):
        self.assertEqual(vlm_text_boxes('<ref>字</ref><box><100><200><300><400>', 200, 100)[0]['box'], [20, 20, 60, 40])
