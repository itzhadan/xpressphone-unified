from pathlib import Path
import unittest
from unittest.mock import patch
from PIL import Image, ImageDraw
import license_preprocess as prep


class PreprocessTests(unittest.TestCase):
    def test_detects_shallow_header_tilt_without_a_hardcoded_customer_crop(self):
        image = Image.new('RGB',(480,760),'white')
        ImageDraw.Draw(image).polygon([(20,100),(455,130),(455,138),(20,108)], fill=(60,155,180))
        self.assertAlmostEqual(prep.header_tilt(image),4,delta=1)

    def test_rejects_small_cyan_icon_as_header(self):
        image=Image.new('RGB',(480,760),'white')
        ImageDraw.Draw(image).rectangle((20,10,60,40),fill=(30,150,180))
        self.assertIsNone(prep.header_tilt(image))

    def test_recovers_rotated_page(self):
        image=Image.new('RGB',(180,300),'white')
        def reader(view,*args):
            return {'license_number':'12345678','chassis_number':'1HGCM82633A004352','policy_holder_name':'שם לדוגמה'} if view.width>view.height else {}
        fields=prep.recover_form(image,'unused',Path('.'),{},reader)
        self.assertEqual(fields['policy_holder_name'],'שם לדוגמה')

    def test_different_vehicle_cannot_fill_missing_name(self):
        original={'license_number':'12345678','chassis_number':'1HGCM82633A004352'}
        with patch.object(prep,'photo_variants',return_value=iter([('other',None)])):
            fields=prep.recover_form(None,'unused',Path('.'),original,
                                    lambda *a:{'license_number':'87654321','policy_holder_name':'אדם אחר'})
        self.assertEqual(fields,original)

    def test_complete_initial_form_does_not_repeat_ocr(self):
        fields={'license_number':'12345678','chassis_number':'1HGCM82633A004352','policy_holder_name':'שם לדוגמה'}
        with patch.object(prep,'photo_variants') as variants:
            self.assertEqual(prep.recover_form(None,'unused',Path('.'),fields,None),fields)
            variants.assert_not_called()

    def test_deadline_stops_before_extra_read(self):
        with patch.object(prep,'photo_variants',return_value=iter([('test',None)])), \
             patch.object(prep.time,'monotonic',side_effect=[1,5]):
            def fail(*args):raise AssertionError('Read after deadline')
            self.assertEqual(prep.recover_form(None,'unused',Path('.'),{},fail,seconds=1),{})

    def test_failed_transform_keeps_previous_read(self):
        import subprocess
        fields={'license_number':'12345678'}
        with patch.object(prep,'photo_variants',return_value=iter([('test',None)])):
            def fail(*args):raise subprocess.TimeoutExpired('tesseract',8)
            self.assertEqual(prep.recover_form(None,'unused',Path('.'),fields,fail),fields)


if __name__=='__main__':unittest.main()
