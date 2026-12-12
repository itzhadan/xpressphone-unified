"""Synthetic regression cases for OCR disagreement and independent fields."""
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image
import israeli_license as reader


VIN='1HGCM82633A004352'


class ImageRecoveryTests(unittest.TestCase):
    def cell_readings(self,vin_readings):
        return [
            'רישיון רכב','12345678','12345678','12345678-2','12345678-2',
            *vin_readings,'1598','1598','05/2020','05/2020',
            'אדם לדוגמה','אדם לדוגמה','רחוב הדוגמה 10 עיר לדוגמה 12345',
            'פרטי','M1','טויוטה','MODEL 100',
        ]

    def read_cells(self,texts):
        responses=iter(texts)
        calls=[]
        def run(args,**kwargs):
            calls.append(args)
            return SimpleNamespace(stdout=(next(responses)+'\n').encode())
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(reader,'stripe_crop',return_value=Image.new('RGB',(500,900),'white')), \
             patch.object(reader,'verify_coupon_plate',return_value=False), \
             patch.object(reader,'read_native_identifier',return_value=None), \
             patch.object(reader.subprocess,'run',side_effect=run):
            fields=reader._read_form(Image.new('RGB',(500,900),'white'),directory,Path(directory),align=True)
        return fields,calls

    def test_extra_glyph_in_one_vin_read_is_retried(self):
        fields,calls=self.read_cells(self.cell_readings([VIN,'1HZGCM82633A004352',VIN]))
        self.assertEqual(fields['chassis_number'],VIN)
        self.assertEqual(fields['policy_holder_name'],'אדם לדוגמה')
        self.assertEqual(fields['engine_capacity'],'1598')
        self.assertTrue(any(args[args.index('--psm')+1]=='6' and args[args.index('-l')+1]=='eng' for args in calls))

    def test_conflicting_vins_are_not_repaired_or_guessed(self):
        fields,_=self.read_cells(self.cell_readings([
            VIN,'2HGCM82633A004352','3HGCM82633A004352','4HGCM82633A004352',
        ]))
        self.assertNotIn('chassis_number',fields)

    def test_confirmed_coupon_retains_other_fields_without_vin(self):
        candidate={
            'license_number':'12345678','_plate_confirmed':True,
            'policy_holder_name':'אדם לדוגמה',
            'policy_holder_address':'רחוב הדוגמה 10 עיר לדוגמה 12345',
            'registration_date':'05/2020',
        }
        with patch.object(reader,'_read_form',return_value=candidate.copy()), \
             patch.object(reader,'read_weight',return_value=None):
            fields=reader.read_form(None,'unused',Path('.'))
        self.assertEqual(fields['policy_holder_name'],'אדם לדוגמה')
        self.assertNotIn('chassis_number',fields)
        self.assertNotIn('_plate_confirmed',fields)

    def test_later_complete_crop_cannot_override_confirmed_vehicle(self):
        primary={'license_number':'12345678','chassis_number':VIN}
        wrong={
            'license_number':'87654321','chassis_number':'2HGCM82633A004352',
            'policy_holder_name':'שם אחר','policy_holder_address':'כתובת אחרת',
            'registration_date':'05/2020',
        }
        with patch.object(reader,'_read_form',side_effect=[primary,wrong,{},{},{},{}]), \
             patch.object(reader,'complete_form',side_effect=lambda fields,*args:fields):
            fields=reader.read_form(None,'unused',Path('.'))
        self.assertEqual(fields['license_number'],'12345678')
        self.assertNotIn('policy_holder_name',fields)

    def test_optional_weight_timeout_keeps_verified_fields(self):
        fields={'license_number':'12345678','chassis_number':VIN}
        with patch.object(reader,'read_weight',side_effect=subprocess.TimeoutExpired('tesseract',8)):
            self.assertEqual(reader.complete_form(fields.copy(),None,'unused',Path('.')),fields)

    def test_model_code_is_used_when_trade_name_is_blank(self):
        values=iter(['','', 'AB12','AB12'])
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(reader.subprocess,'run',side_effect=lambda *args,**kwargs:SimpleNamespace(stdout=next(values).encode())):
            model=reader.read_model(Image.new('RGB',(500,900),'white'),directory,Path(directory))
        self.assertEqual(model,'AB12')

    def test_conflicting_model_glyphs_are_not_guessed(self):
        values=iter(['','', '59CR','S9CR'])
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(reader.subprocess,'run',side_effect=lambda *args,**kwargs:SimpleNamespace(stdout=next(values).encode())):
            self.assertIsNone(reader.read_model(Image.new('RGB',(500,900),'white'),directory,Path(directory)))

    def test_another_vehicle_in_coupon_does_not_confirm_identity(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(reader.subprocess,'run',return_value=SimpleNamespace(stdout=b'87654321-27-8')):
            self.assertFalse(reader.verify_coupon_plate(Image.new('RGB',(500,900),'white'),directory,Path(directory),'12345678'))

    def test_native_identifier_retry_uses_two_matching_reads(self):
        values=iter([VIN+' extra',VIN+' extra'])
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(reader.subprocess,'run',side_effect=lambda *args,**kwargs:SimpleNamespace(stdout=next(values).encode())):
            result=reader.read_native_identifier(Image.new('RGB',(500,900),'white'),directory,Path(directory),(.012,.248,.44,.285),r'[A-HJ-NPR-Z0-9]{17}','vin')
        self.assertEqual(result,VIN)

    def test_native_identifier_retry_does_not_truncate_extra_glyphs(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(reader.subprocess,'run',return_value=SimpleNamespace(stdout=('X'+VIN).encode())):
            result=reader.read_native_identifier(Image.new('RGB',(500,900),'white'),directory,Path(directory),(.012,.248,.44,.285),r'[A-HJ-NPR-Z0-9]{17}','vin')
        self.assertIsNone(result)

    def test_compressed_weight_caption_keeps_corroborated_value(self):
        values=iter(['משקלנולל - 1580 | משקל עצמי', 'משקלולל 1580 | משקל עצמי'])
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(reader,'stripe_crop',return_value=Image.new('RGB',(500,900),'white')), \
             patch.object(reader.subprocess,'run',side_effect=lambda *args,**kwargs:SimpleNamespace(stdout=next(values).encode())):
            self.assertEqual(reader.read_weight(None,directory,Path(directory)),'1580')

    def test_weight_disagreement_is_not_guessed(self):
        values=iter(['משקל כולל 1580', 'משקל כולל 1590'])
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(reader,'stripe_crop',return_value=Image.new('RGB',(500,900),'white')), \
             patch.object(reader.subprocess,'run',side_effect=lambda *args,**kwargs:SimpleNamespace(stdout=next(values).encode())):
            self.assertIsNone(reader.read_weight(None,directory,Path(directory)))


if __name__=='__main__':
    unittest.main()
