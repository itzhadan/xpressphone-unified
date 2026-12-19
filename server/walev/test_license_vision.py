import base64
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from PIL import Image
import license_vision as vision
import license_ocr


class VisionTests(unittest.TestCase):
    def setUp(self):
        self.config = patch.object(vision, 'configuration', return_value=('test-key', 'gpt-4.1'))
        self.config.start()
        image = Image.new('RGB', (100, 180), 'white')
        data = io.BytesIO(); image.save(data, format='PNG')
        self.encoded = base64.b64encode(data.getvalue()).decode()

    def tearDown(self):
        self.config.stop()

    def test_disabled_does_not_send_or_decode_document(self):
        with patch.object(vision, 'configuration', return_value=None), patch.object(vision, 'request_read') as request:
            self.assertEqual(vision.augment('invalid', {'license_number':'12345678'}), {'license_number':'12345678'})
            request.assert_not_called()

    def test_requires_matching_plate_and_name_in_two_reads(self):
        first = {'license_number':'12345678','policy_holder_name':'שם לדוגמה'}
        second = {'license_number':'12345678','policy_holder_name':'שם אחר'}
        with patch.object(vision, 'request_read', side_effect=[first,second]):
            result = vision.augment(self.encoded, {})
        self.assertEqual(result, {'license_number':'12345678'})

    def test_agreed_name_fills_missing_local_name(self):
        fields = {'license_number':'12345678','policy_holder_name':'שם לדוגמה','amount':'999'}
        with patch.object(vision, 'request_read', return_value=fields):
            self.assertEqual(vision.augment(self.encoded, {'license_number':'12345678'}),
                             {'license_number':'12345678','policy_holder_name':'שם לדוגמה'})

    def test_different_vehicle_cannot_supply_name(self):
        fields = {'license_number':'87654321','policy_holder_name':'שם אחר'}
        local = {'license_number':'12345678','chassis_number':'1HGCM82633A004352'}
        with patch.object(vision, 'request_read', return_value=fields):
            self.assertEqual(vision.augment(self.encoded,local),local)

    def test_conflicting_name_is_not_silently_overwritten(self):
        fields = {'license_number':'12345678','policy_holder_name':'שם אחר'}
        with patch.object(vision, 'request_read', return_value=fields):
            result = vision.augment(self.encoded, {'license_number':'12345678','policy_holder_name':'שם לדוגמה'})
        self.assertNotIn('policy_holder_name',result)

    def test_invalid_identifiers_and_guessed_suffix_are_rejected(self):
        fields = {'license_number':'12345678','id_number':'111111111','chassis_number':'Z1HGCM82633A004352'}
        with patch.object(vision, 'request_read', return_value=fields):
            self.assertEqual(vision.augment(self.encoded,{}), {'license_number':'12345678'})

    def test_provider_failure_keeps_local_data(self):
        local = {'license_number':'12345678'}
        with patch.object(license_ocr,'_read_local_license',return_value=local), \
             patch.object(vision,'request_read',side_effect=TimeoutError('private body')):
            with self.assertLogs(level='WARNING') as logs:
                self.assertEqual(license_ocr.read_license(self.encoded),local)
        self.assertNotIn('private body',' '.join(logs.output))

    def test_provider_can_run_after_local_reader_failure(self):
        fields = {'license_number':'12345678','policy_holder_name':'שם לדוגמה'}
        with patch.object(license_ocr,'_read_local_license',side_effect=RuntimeError()), \
             patch.object(vision,'request_read',return_value=fields):
            self.assertEqual(license_ocr.read_license(self.encoded),fields)

    def test_no_anchor_no_personal_fields(self):
        with patch.object(vision,'request_read',return_value={'policy_holder_name':'שם לדוגמה'}):
            self.assertEqual(vision.augment(self.encoded,{}),{})

    def test_request_uses_fixed_destination_no_storage_and_strict_schema(self):
        response = {'status':'completed','output':[{'type':'message','content':[
            {'type':'output_text','text':json.dumps({'is_vehicle_license':True,'fields':{'license_number':'12345678'}})}]}]}
        class Reply:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self,limit): return json.dumps(response).encode()
        with patch.object(vision.urllib.request,'urlopen',return_value=Reply()) as call:
            self.assertEqual(vision.request_read(b'png','secret','gpt-4.1'),{'license_number':'12345678'})
        request = call.call_args.args[0]
        self.assertEqual(request.full_url,'https://api.openai.com/v1/responses')
        body = json.loads(request.data)
        self.assertIs(body['store'],False)
        self.assertTrue(body['text']['format']['strict'])
        self.assertNotIn('secret',request.data.decode())

    def test_oversized_input_rejected_before_provider(self):
        with patch.object(vision,'request_read') as request:
            with self.assertRaises(ValueError):
                vision.image_bytes(b'x'*(5*1024*1024+1))
            request.assert_not_called()


if __name__ == '__main__':
    unittest.main()
