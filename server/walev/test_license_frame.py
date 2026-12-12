import io,unittest
from unittest.mock import patch
from PIL import Image,ImageDraw
import license_frame as frame

class FrameTests(unittest.TestCase):
    def image(self):
        image=Image.new('RGB',(900,700),'white');draw=ImageDraw.Draw(image)
        draw.rectangle((100,50,700,450),outline=(90,150,200),width=25)
        out=io.BytesIO();image.save(out,format='PNG');return out.getvalue()
    def test_frame_requires_readable_header_to_choose_rotation(self):
        raw=self.image()
        with patch.object(frame,'header_score',side_effect=[4,0]):
            result=frame.prepare(raw)
        image=Image.open(io.BytesIO(result))
        self.assertGreater(image.height,image.width)
        self.assertLess(image.width*image.height,900*700)
    def test_ambiguous_orientation_keeps_original_document(self):
        raw=self.image()
        with patch.object(frame,'header_score',return_value=0):
            self.assertEqual(frame.prepare(raw),raw)

if __name__=='__main__':unittest.main()
