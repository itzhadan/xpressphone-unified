import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import license_details as d
import license_neural as n

def w(text,box):return {'text':text,'bbox':box}
PLATE=w('12345678',[800,200,950,230])
WORDS=[w('נפח',[800,400,850,430]),w('1300',[650,400,750,430]),
       w('1500',[900,400,970,430]),w('לכביש',[800,500,870,530]),
       w('01/2017',[620,500,750,530]),w('01/2028',[620,100,750,130]),
       w('M1',[600,210,650,240])]

class DetailsTests(unittest.TestCase):
    def test_capacity_uses_value_to_left_of_caption(self):
        candidates=list(d.cells(WORDS,1200,PLATE))
        self.assertEqual(next(x[3] for x in candidates if x[0]=='engine_capacity'),'1300')

    def test_registration_does_not_use_expiry_date(self):
        candidates=list(d.cells(WORDS,1200,PLATE))
        self.assertEqual(next(x[3] for x in candidates if x[0]=='registration_date'),'01/2017')

    def test_unconfirmed_numeric_candidate_is_not_filled(self):
        with patch('license_sparse._repeat',return_value=None):
            self.assertEqual(d.read_details(Image.new('RGB',(1200,1800)),WORDS,PLATE,'.',Path('.')), {})

    def test_readings_must_match_printed_numeric_candidate(self):
        with patch('license_sparse._repeat',return_value='1600'):
            self.assertNotIn('engine_capacity',d.read_details(Image.new('RGB',(1200,1800)),WORDS,PLATE,'.',Path('.')))

    def test_metadata_is_merged_for_same_vehicle(self):
        first={'license_number':'12345678','policy_holder_name':'אדם לדוגמה'}
        actual=n.merge(first,{'license_number':'12345678','engine_capacity':'1300','registration_date':'01/2017'})
        self.assertEqual(actual,{**first,'engine_capacity':'1300','registration_date':'01/2017'})

    def test_other_vehicle_cannot_supply_metadata(self):
        first={'license_number':'12345678'}
        self.assertEqual(n.merge(first,{'license_number':'87654321','engine_capacity':'1300'}),first)

    def test_all_four_identifiers_do_not_skip_missing_details(self):
        import license_ocr,base64,io
        raw=io.BytesIO();Image.new('RGB',(1200,1800)).save(raw,format='PNG')
        core=dict(license_number='12345678',chassis_number='1HGCM82633A004352',
                  id_number='123456782',policy_holder_name='אדם לדוגמה')
        with patch('israeli_license.read_form',return_value=core),patch.object(n,'read_neural',return_value=core) as read:
            license_ocr._read_local_license(base64.b64encode(raw.getvalue()).decode())
        read.assert_called_once()

    def test_type_is_read_beside_category_without_inferring_from_code(self):
        words=[PLATE,w('M1',[600,210,650,240]),w('רכב',[530,210,590,240]),w('לדוגמה',[450,210,520,240])]
        candidates=[c for c in d.cells(words,1200,PLATE) if c[0]=='vehicle_type']
        self.assertEqual(candidates[0][3],'רכב לדוגמה')
        self.assertFalse(any(c[0]=='vehicle_type' for c in d.cells([PLATE,words[1]],1200,PLATE)))

    def test_generic_type_can_be_refined_but_conflicts_are_omitted(self):
        first={'license_number':'12345678','vehicle_type':'רכב'}
        self.assertEqual(n.merge(first,{'license_number':'12345678','vehicle_type':'רכב לדוגמה'})['vehicle_type'],'רכב לדוגמה')
        self.assertNotIn('vehicle_type',n.merge(first,{'license_number':'12345678','vehicle_type':'אופנוע'}))

if __name__=='__main__':unittest.main()
