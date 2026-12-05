"""Synthetic cases: no customer photographs or identifiers are stored here."""
import base64
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
import license_sparse as sparse
import license_ocr

VIN='1HGCM82633A004352'
PLATE='12345678'

def word(text,x,y,w=80,h=20):
    return dict(text=text,x=x,y=y,w=w,h=h,conf=95)

WORDS=[word('רישיון',500,100,100,40),word('רכב',400,100),
       word(PLATE,800,170),word(VIN,200,300,200),
       word('12345678-2',200,220),word('בעלים',900,210,60),
       word('אדם',840,210,50),word('לדוגמה',750,210,80)]

class SparseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.image=Image.new('RGB',(1200,1800),'white')

    def read(self,words=WORDS,repeat=None,first=None):
        def confirm(image,box,directory,data,expression,language='heb+eng',padding=5,deadline=None):
            for w in words:
                if box==sparse._box(w) and expression.fullmatch(w['text']):return w['text']
            return None
        with patch.object(sparse,'_words',return_value=words), \
             patch.object(sparse,'_repeat',side_effect=repeat or confirm), \
             patch.object(sparse,'_ocr',return_value='אדם לדוגמה'):
            return sparse.read_sparse(self.image,self.temp.name,Path('/missing'),first=first)

    def test_confirmed_fields_are_retained(self):
        fields=self.read()
        self.assertEqual(fields,dict(license_number=PLATE,chassis_number=VIN,
                                    id_number='123456782',policy_holder_name='אדם לדוגמה'))

    def test_missing_title_cannot_fill_any_fields(self):
        self.assertEqual(self.read(WORDS[2:]),{})

    def test_unconfirmed_plate_cannot_fill_name_or_identity(self):
        self.assertEqual(self.read(repeat=lambda *a,**k:None),{})

    def test_failed_vin_only_omits_vin(self):
        def confirm(image,box,directory,data,expression,language='heb+eng',padding=5,deadline=None):
            if box==sparse._box(WORDS[3]):return None
            return next((w['text'] for w in WORDS if box==sparse._box(w) and expression.fullmatch(w['text'])),None)
        fields=self.read(repeat=confirm)
        self.assertNotIn('chassis_number',fields)
        self.assertEqual(fields['policy_holder_name'],'אדם לדוגמה')
        self.assertEqual(fields['id_number'],'123456782')

    def test_different_vehicle_cannot_augment_existing_result(self):
        self.assertEqual(self.read(first={'license_number':'87654321'}),{})

    def test_timeout_does_not_raise(self):
        with patch.object(sparse,'_words',side_effect=subprocess.TimeoutExpired('tesseract',8)):
            self.assertEqual(sparse.read_sparse(self.image,self.temp.name,Path('/missing')), {})

    def test_bad_identity_checksum_is_omitted(self):
        words=[dict(w,text='12345678-1') if w['text']=='12345678-2' else w for w in WORDS]
        self.assertNotIn('id_number',self.read(words))

    def test_engine_confidence_is_not_a_substitute_for_second_read(self):
        with patch.object(sparse,'_ocr',side_effect=[PLATE,'87654321',PLATE,'87654321']):
            self.assertIsNone(sparse._repeat(self.image,(10,10,120,40),self.temp.name,Path('/missing'),sparse.re.compile(r'\d{8}')))

    def test_existing_plate_cannot_anchor_unverified_different_image(self):
        self.assertEqual(self.read(repeat=lambda *a,**k:None,first={'license_number':PLATE}),{})

    def test_custom_model_directory_does_not_require_a_tsv_config_file(self):
        from types import SimpleNamespace
        with patch.object(sparse.subprocess,'run',return_value=SimpleNamespace(stdout=b'')) as process:
            sparse._ocr(self.image,self.temp.name,Path(self.temp.name),tsv=True)
        command=process.call_args.args[0]
        self.assertIn('--tessdata-dir',command)
        self.assertIn('tessedit_create_tsv=1',command)
        self.assertNotIn('tsv',command)

    def test_optional_runtime_is_scoped_to_this_reader(self):
        from types import SimpleNamespace
        root=Path(self.temp.name)
        binary=root/'ocr_runtime'/'bin'/'tesseract'
        binary.parent.mkdir(parents=True)
        binary.touch()
        with patch.object(sparse,'__file__',str(root/'license_sparse.py')), \
             patch.object(sparse.subprocess,'run',return_value=SimpleNamespace(stdout=b'')) as process:
            sparse._ocr(self.image,self.temp.name,root,tsv=True)
        self.assertEqual(process.call_args.args[0][0],str(binary))

    def test_two_verified_plates_are_ambiguous(self):
        words=WORDS+[word('87654321',1000,170)]
        self.assertEqual(self.read(words),{})

    def test_expired_deadline_does_not_start_another_process(self):
        with patch.object(sparse.time,'monotonic',return_value=2), \
             patch.object(sparse.subprocess,'run') as process:
            with self.assertRaises(subprocess.TimeoutExpired):
                sparse._ocr(self.image,self.temp.name,Path('/missing'),deadline=1)
        process.assert_not_called()

    def test_late_reader_failure_keeps_already_confirmed_fields(self):
        with patch.object(sparse,'_words',return_value=WORDS), \
             patch.object(sparse,'_repeat',side_effect=[PLATE,subprocess.TimeoutExpired('tesseract',8)]):
            fields=sparse.read_sparse(self.image,self.temp.name,Path('/missing'))
        self.assertEqual(fields,{'license_number':PLATE})

class IntegrationTests(unittest.TestCase):
    def test_new_reader_augments_partial_form_and_skips_unneeded_recovery(self):
        image=Image.new('RGB',(1200,1800),'white');body=io.BytesIO();image.save(body,format='PNG')
        fields=dict(license_number=PLATE,chassis_number=VIN,id_number='123456782',policy_holder_name='אדם לדוגמה')
        with patch('israeli_license.read_form',return_value={'license_number':PLATE}), \
             patch.object(sparse,'read_sparse',return_value=fields), \
             patch('license_preprocess.recover_form') as recovery:
            actual=license_ocr._read_local_license(base64.b64encode(body.getvalue()).decode())
        self.assertEqual(actual,fields)
        recovery.assert_not_called()

    def test_optional_reader_failure_preserves_previously_read_fields(self):
        image=Image.new('RGB',(1200,1800),'white');body=io.BytesIO();image.save(body,format='PNG')
        first={'license_number':PLATE,'vehicle_type':'פרטי'}
        with patch('israeli_license.read_form',return_value=first.copy()), \
             patch.object(sparse,'read_sparse',side_effect=subprocess.TimeoutExpired('tesseract',8)), \
             patch('license_preprocess.recover_form',side_effect=lambda image,directory,data,first,reader:first):
            self.assertEqual(license_ocr._read_local_license(base64.b64encode(body.getvalue()).decode()),first)


class ResolutionRecoveryTests(unittest.TestCase):
    def test_empty_first_pass_retries_at_another_resolution(self):
        fields=dict(license_number=PLATE,chassis_number=VIN,
                    id_number='123456782',policy_holder_name='אדם לדוגמה')
        with patch.object(sparse,'read_sparse',side_effect=[{},fields]) as reader:
            result=license_ocr._spatial_recovery(Image.new('RGB',(1200,1800)), '.', Path('.'), {})
        self.assertEqual(result,fields)
        self.assertEqual(reader.call_args_list[1].args[0].size,(1020,1530))

    def test_retry_from_different_vehicle_does_not_mix_people(self):
        first={'license_number':PLATE,'id_number':'123456782'}
        other={'license_number':'87654321','policy_holder_name':'אחר לדוגמה'}
        with patch.object(sparse,'read_sparse',side_effect=[{},other,{}]):
            result=license_ocr._spatial_recovery(Image.new('RGB',(1200,1800)),'.',Path('.'),first.copy())
        self.assertEqual(result,first)

    def test_failure_of_primary_engine_does_not_block_spatial_reader(self):
        raw=io.BytesIO(); Image.new('RGB',(1200,1800)).save(raw,format='PNG')
        fields=dict(license_number=PLATE,chassis_number=VIN,
                    id_number='123456782',policy_holder_name='אדם לדוגמה')
        with patch('israeli_license.read_form',side_effect=subprocess.CalledProcessError(1,'tesseract')), \
             patch.object(sparse,'read_sparse',return_value=fields):
            result=license_ocr._read_local_license(base64.b64encode(raw.getvalue()).decode())
        self.assertEqual(result,fields)

    def test_diagnostic_messages_do_not_contain_extracted_values(self):
        fields=dict(license_number=PLATE,chassis_number=VIN,
                    id_number='123456782',policy_holder_name='אדם לדוגמה')
        with patch.object(sparse,'read_sparse',return_value=fields),self.assertLogs(level='WARNING') as log:
            license_ocr._spatial_recovery(Image.new('RGB',(1200,1800)),'.',Path('.'),{})
        self.assertFalse(any(value in '\n'.join(log.output) for value in fields.values()))

    def test_third_resolution_can_recover_whatsapp_sampling_failure(self):
        fields=dict(license_number=PLATE,chassis_number=VIN,
                    id_number='123456782',policy_holder_name='אדם לדוגמה')
        with patch.object(sparse,'read_sparse',side_effect=[{}, {}, fields]) as reader:
            result=license_ocr._spatial_recovery(Image.new('RGB',(1200,1800)),'.',Path('.'),{})
        self.assertEqual(result,fields)
        self.assertEqual(reader.call_args_list[2].args[0].size,(900,1350))

if __name__=='__main__':unittest.main()
