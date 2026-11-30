import unittest
import tempfile,io
from pathlib import Path
from PIL import Image
from eval.diagnostics.tile_tools.answers import parse_answer, task_prompt
from eval.diagnostics.tile_tools.votes import TileVotes
from eval.diagnostics.tile_tools.tiles import tile_image,board_tiles

class TileVerify(unittest.TestCase):
    def view(self, frame, scale=1):
        return dict(frame_id=frame,box=[0,0,100*scale,20],sharpness=10*scale)
    def test_strict_parser(self):
        for raw in ['有+向上','有，↑','有，箭头向上。','有↑','<ref>有+向上</ref><box><1><2><3><4></box>']:
            self.assertEqual(parse_answer(raw)['verdict'],'yes')
        for raw in ['图中有没有标志？','有没有标志？','有无标志？','有+箭头方向 / 没有 / 看不清','有 + 箭头方向']:
            self.assertEqual(parse_answer(raw)['verdict'],'invalid')
        self.assertEqual(parse_answer('有')['direction'],'未知')
        self.assertEqual(parse_answer('有')['verdict'],'yes')
        self.assertEqual(parse_answer('没有。')['verdict'],'no')
        self.assertEqual(parse_answer('无此标识')['verdict'],'no')
        self.assertEqual(parse_answer('不清楚')['verdict'],'unclear')
        self.assertEqual(parse_answer('看不清')['verdict'],'unclear')
    def test_distinct_frames(self):
        votes=TileVotes();view=self.view(1);answer=[dict(verdict='yes')]
        self.assertTrue(votes.start('board','task',view))
        self.assertFalse(votes.accept('board','task',view,answer)['confirmed'])
        self.assertFalse(votes.eligible('board','task',view))
        self.assertFalse(votes.accept('board','task',view,answer)['confirmed'])
        view=self.view(2);self.assertTrue(votes.start('board','task',view))
        self.assertTrue(votes.accept('board','task',view,answer)['confirmed'])
        self.assertFalse(votes.eligible('board','task',self.view(3)))
    def test_retry_cap_and_quality(self):
        votes=TileVotes()
        for index in range(3):
            view=self.view(index,2**index)
            self.assertTrue(votes.start('board','task',view))
            self.assertFalse(votes.eligible('board','task',self.view(index+1,2**(index+1))))
            votes.accept('board','task',view,[dict(verdict='invalid')])
        self.assertFalse(votes.eligible('board','task',self.view(4,16)))
        self.assertTrue(votes.eligible('other','task',self.view(1)))
        votes=TileVotes();view=self.view(1);votes.start('board','task',view)
        votes.accept('board','task',view,[dict(verdict='no')])
        self.assertFalse(votes.eligible('board','task',self.view(2,1.1)))
        self.assertTrue(votes.eligible('board','task',self.view(2,2)))
    def test_board_tiles_uses_original_and_camera_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            original=Path(tmp)/'original.jpg';frame=Path(tmp)/'frame.jpg'
            Image.new('RGB',(1920,1080),'red').save(original)
            Image.new('RGB',(960,540),'blue').save(frame)
            tiles=board_tiles(dict(original_path=str(original),frame_path=str(frame),box=[100,100,300,140]))
            for tile in tiles:
                self.assertEqual(tile['camera_box'],[v/2 for v in tile['box']])
                pixel=Image.open(io.BytesIO(tile['jpeg'])).getpixel((0,0))
                self.assertGreater(pixel[0],pixel[2])
    def test_grid_covers_both_axes(self):
        for size in [(300,50),(50,300),(100,100)]:
            tiles=tile_image(Image.new('RGB',size))
            self.assertEqual(tiles[0]['box'][:2],[0,0])
            self.assertEqual(tiles[-1]['box'][2:],list(size))
            self.assertTrue(all(max(t['size'])==384 for t in tiles))

if __name__=='__main__':unittest.main()
