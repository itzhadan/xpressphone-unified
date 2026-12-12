import base64,json,unittest
from unittest.mock import patch
import license_google as g
import license_docai as d
import license_gemini as m

class GoogleTests(unittest.TestCase):
    def test_verified_local_address_survives_cloud_disagreement(self):
        local={'license_number':'12345678','policy_holder_address':'רחוב לדוגמה 12','_verified_local_fields':['policy_holder_address']}
        extra={'license_number':'12345678','policy_holder_address':'רחוב אחר 99','manufacturer_model':'MAKE MODEL'}
        result=g.merge(local,extra,prefer_agreed=True)
        self.assertEqual(result['policy_holder_address'],'רחוב לדוגמה 12')
        self.assertEqual(result['manufacturer_model'],'MAKE MODEL')
    def test_two_pass_maker_can_replace_weak_legacy_value(self):
        old={'license_number':'12345678','manufacturer_model':'PARTIAL'}
        extra={'license_number':'12345678','manufacturer_model':'MAKE MODEL'}
        self.assertEqual(g.merge(old,extra,prefer_agreed=True)['manufacturer_model'],'MAKE MODEL')
        self.assertNotIn('manufacturer_model',g.merge(old,extra))
        self.assertEqual(g.merge(old,{**extra,'license_number':'87654321'},prefer_agreed=True),old)
    def test_verified_snapshot_survives_all_backup_stages(self):
        import license_ocr
        first={'license_number':'12345678','policy_holder_address':'רחוב לדוגמה 12','_verified_local_fields':['policy_holder_address']}
        changed={'license_number':'12345678'}
        with patch.object(license_ocr,'_read_local_license',return_value=first),patch('license_vision.augment',return_value=changed),patch('license_backup.augment',return_value=changed),patch.object(g,'augment',return_value=changed):
            result=license_ocr.read_license(base64.b64encode(b'synthetic').decode())
        self.assertEqual(result['policy_holder_address'],'רחוב לדוגמה 12')
        self.assertNotIn('_verified_local_fields',result)
    def test_different_plate_cannot_add_owner(self):
        self.assertEqual(g.merge({'license_number':'12345678'},
            {'license_number':'87654321','policy_holder_name':'אדם לדוגמה'}),{'license_number':'12345678'})
    def test_no_plate_cannot_add_data(self):
        self.assertEqual(g.merge({}, {'policy_holder_name':'אדם לדוגמה'}),{})
    def test_invalid_identifiers_are_rejected(self):
        self.assertEqual(g.normalize({'id_number':'111111111','chassis_number':'123','amount':'4799'}),{})
    def test_text_anchor_uses_segment_indices(self):
        self.assertEqual(d.anchor_text({'textAnchor':{'textSegments':[{'startIndex':'2','endIndex':'5'}]}},'abXYZde'),'XYZ')
    def test_invalid_text_anchor_rejected(self):
        with self.assertRaises(ValueError): d.anchor_text({'textAnchor':{'textSegments':[{'endIndex':'999'}]}},'x')
    def test_form_labels_map_to_bot_fields(self):
        doc={'text':'','pages':[{'formFields':[
          {'fieldName':{'confidence':.99,'textAnchor':{'content':'מספר רכב'}},
           'fieldValue':{'confidence':.99,'textAnchor':{'content':'12345678'}}},
          {'fieldName':{'confidence':.99,'textAnchor':{'content':'מען'}},
           'fieldValue':{'confidence':.99,'textAnchor':{'content':'רחוב לדוגמה 1'}}}]}]}
        self.assertEqual(d.parse(doc),{'license_number':'12345678','policy_holder_address':'רחוב לדוגמה 1'})
    def test_motor_word_never_infers_motorcycle(self):
        self.assertEqual(d.parse({'text':'רכב מנוע אופנוע','pages':[]}),{})
    def test_gemini_requires_two_agreeing_reads(self):
        with patch.object(m,'settings',return_value={'GEMINI_API_KEY':'synthetic'}),patch.object(m,'request',side_effect=[
            {'license_number':'12345678','policy_holder_name':'אדם לדוגמה'},
            {'license_number':'12345678','policy_holder_name':'שם אחר'}]):
            self.assertEqual(m.read('image'),{'license_number':'12345678'})
    def test_failing_reader_does_not_block_next(self):
        local={'license_number':'12345678'}
        with patch('license_vision.image_bytes',return_value=b'png'),patch.object(g,'prepare',return_value=b'png'),patch.object(d,'read',side_effect=RuntimeError()),patch.object(m,'read',return_value={'license_number':'12345678','vehicle_type':'פרטי נוסעים'}):
            self.assertEqual(g.augment(base64.b64encode(b'image').decode(),local)['vehicle_type'],'פרטי נוסעים')
    def test_unknown_layout_preserves_original_pixels(self):
        import io
        from PIL import Image
        out=io.BytesIO();Image.new('RGB',(500,700),'white').save(out,format='PNG')
        png=out.getvalue()
        with patch('israeli_license.stripe_crop',return_value=None):
            self.assertEqual(g.prepare(png),png)
    def test_all_fields_skip_cloud(self):
        fields={k:'synthetic' for k in g.KEYS}
        with patch('license_vision.image_bytes') as prep:
            self.assertIs(g.augment('unused',fields),fields);prep.assert_not_called()

if __name__=='__main__':unittest.main()
