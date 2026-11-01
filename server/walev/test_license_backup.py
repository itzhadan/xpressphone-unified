import base64
import io
import json
import unittest
from unittest.mock import patch
from PIL import Image
import license_backup as backup
import license_ocr

PLATE = '12345678'
VIN = '1HGCM82633A004352'


class BackupTests(unittest.TestCase):
    def setUp(self):
        image = Image.new('RGB', (200, 350), 'white')
        output = io.BytesIO(); image.save(output, format='PNG')
        self.encoded = base64.b64encode(output.getvalue()).decode()

    def test_numeric_json_identifiers_are_validated_without_digit_repair(self):
        self.assertEqual(backup.normalized('license_number',12345678),PLATE)
        self.assertIsNone(backup.normalized('license_number',True))
        self.assertIsNone(backup.normalized('id_number',111111111))
        self.assertIsNone(backup.normalized('license_number',123456789))

    def test_matching_local_vin_can_anchor_name_when_plate_is_unreadable(self):
        local={'license_number':PLATE,'chassis_number':VIN}
        cloud={'license_number':PLATE+'-27-5','chassis_number':VIN,'policy_holder_name':'שם לדוגמה'}
        self.assertEqual(backup.merge(local,cloud,cloud),{**local,'policy_holder_name':'שם לדוגמה'})
        cloud['license_number']='87654321'
        self.assertEqual(backup.merge(local,cloud,cloud),local)

    def test_disabled_never_sends_or_decodes(self):
        with patch.object(backup, 'settings', return_value=[]), patch.object(backup, 'request_read') as send:
            self.assertEqual(backup.augment('bad base64', {'license_number':PLATE}), {'license_number':PLATE})
            send.assert_not_called()

    def test_complementary_fields_keep_local_values(self):
        read = {'license_number':PLATE, 'policy_holder_name':'שם לדוגמה'}
        local = {'license_number':PLATE, 'chassis_number':VIN, 'amount':'4799'}
        self.assertEqual(backup.merge(local, read, read), {**local,'policy_holder_name':'שם לדוגמה'})

    def test_disagreement_in_name_not_used(self):
        a = {'license_number':PLATE,'policy_holder_name':'שם אחד'}
        b = {'license_number':PLATE,'policy_holder_name':'שם אחר'}
        self.assertEqual(backup.merge({'license_number':PLATE},a,b), {'license_number':PLATE})

    def test_other_vehicle_cannot_supply_name(self):
        read = {'license_number':'87654321','policy_holder_name':'שם אחר'}
        local = {'license_number':PLATE}
        self.assertEqual(backup.merge(local, read, read), local)

    def test_plate_alone_cannot_start_identity(self):
        read = {'license_number':PLATE,'policy_holder_name':'שם אחר'}
        self.assertEqual(backup.merge({},read,read), {})
        read['chassis_number'] = VIN
        self.assertEqual(backup.merge({},read,read), read)

    def test_invalid_identity_never_repaired_or_truncated(self):
        read = {'license_number':PLATE,'id_number':'111111111','chassis_number':'Z'+VIN}
        self.assertEqual(backup.merge({'license_number':PLATE},read,read), {'license_number':PLATE})

    def test_conflicting_name_left_for_manual(self):
        read = {'license_number':PLATE,'policy_holder_name':'שם אחר'}
        result = backup.merge({'license_number':PLATE,'policy_holder_name':'שם קודם'},read,read)
        self.assertNotIn('policy_holder_name',result)

    def test_labelled_text_and_two_cell_markdown_only(self):
        text = 'שם בנק לא קשור\n| בעלים | שם לדוגמה |\n**מספר רישוי:** 12345678\nמספר שלדה: '+VIN
        self.assertEqual(backup.parse_text(text), {'license_number':PLATE,'policy_holder_name':'שם לדוגמה','chassis_number':VIN})
        self.assertEqual(backup.parse_text('שם לדוגמה\n12345678\n| בעלים | שם לדוגמה | מספר רכב | 12345678 |'),{})

    def test_ambiguous_repeated_plates_omitted(self):
        self.assertNotIn('license_number', backup.parse_text('מספר רכב: 12345678\nמספר רכב: 87654321'))

    def test_provider_failure_preserves_local_and_hides_body(self):
        local = {'license_number':PLATE}
        with patch.object(backup,'settings',return_value=[('groq','secret')]), patch.object(backup,'request_read',side_effect=TimeoutError('private body')):
            with self.assertLogs(level='WARNING') as logs:
                self.assertEqual(backup.augment(self.encoded,local), local)
        self.assertNotIn('private body',' '.join(logs.output))
        self.assertNotIn('secret',' '.join(logs.output))

    def test_complete_core_skips_cloud(self):
        local = dict(zip(backup.CORE, [PLATE,VIN,'שם לדוגמה','000000018']))
        with patch.object(backup,'settings',return_value=[('groq','secret')]), patch.object(backup,'request_read') as send:
            self.assertEqual(backup.augment(self.encoded,local),local)
            send.assert_not_called()

    def test_transport_has_fixed_endpoint_and_no_searchable_pdf(self):
        response = {'OCRExitCode':1,'IsErroredOnProcessing':False,'ParsedResults':[
            {'FileParseExitCode':1,'ParsedText':'מספר רכב: 12345678'}]}
        with patch.object(backup,'post',return_value=response) as post:
            self.assertEqual(backup.request_read('ocrspace','secret',b'image'), {'license_number':PLATE})
        url,body,headers=post.call_args.args
        self.assertEqual(url,'https://api.ocr.space/parse/image')
        self.assertIn(b'isCreateSearchablePdf=false',body)
        self.assertIn(b'OCREngine=3',body)
        self.assertNotIn(b'secret',body)
        self.assertEqual(headers['apikey'],'secret')

    def test_partial_or_failed_provider_output_is_ignored(self):
        with patch.object(backup,'post',return_value={'OCRExitCode':2,'ParsedResults':[]}):
            self.assertEqual(backup.request_read('ocrspace','secret',b'image'),{})

    def test_local_failure_can_reach_backup(self):
        read = {'license_number':PLATE,'chassis_number':VIN,'policy_holder_name':'שם לדוגמה'}
        with patch.object(license_ocr,'_read_local_license',side_effect=RuntimeError()), patch('license_vision.configuration',return_value=None), patch.object(backup,'settings',return_value=[('groq','secret')]), patch.object(backup,'request_read',return_value=read):
            self.assertEqual(license_ocr.read_license(self.encoded),read)

    def test_second_provider_not_used_after_dispute(self):
        read = {'license_number':PLATE,'policy_holder_name':'שם אחר'}
        with patch.object(backup,'settings',return_value=[('ocrspace','one'),('groq','two')]), patch.object(backup,'request_read',return_value=read) as send:
            result=backup.augment(self.encoded,{'license_number':PLATE,'policy_holder_name':'שם קודם'})
        self.assertNotIn('policy_holder_name',result)
        self.assertEqual(send.call_count,2)


if __name__ == '__main__':
    unittest.main()
