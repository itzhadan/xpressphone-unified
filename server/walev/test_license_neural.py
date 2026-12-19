import json,subprocess,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
import license_neural as n

class NeuralTests(unittest.TestCase):
    def test_postal_code_below_owner_row_is_not_a_plate(self):
        words=[{'text':'מספר','bbox':[680,481,742,505]},
               {'text':'רכב','bbox':[631,487,671,511]},
               {'text':'123456','bbox':[648,506,727,531]},
               {'text':'7654321','bbox':[650,571,730,601]}]
        self.assertEqual([w['text'] for w in n._plate_cells(words)],['123456'])

    def test_clipped_plate_requires_two_pixel_reads_and_matching_prefix(self):
        words=[{'text':'מספר','bbox':[900,100,970,130]},
               {'text':'רכב','bbox':[800,100,880,130]},
               {'text':'123456','bbox':[820,145,950,170]}]
        for reads,expected in [(['1234567','1234567'],{'license_number':'1234567'}),
                               (['1234567','1234568'],{}),
                               (['7654321','7654321'],{})]:
            with patch('license_sparse._repeat',return_value=None),patch('license_sparse._ocr',side_effect=reads):
                self.assertEqual(n.verified_fields(Image.new('RGB',(1200,1800)),words,'.',Path('.')),expected)

    def test_repeated_caption_glyphs_do_not_modify_plate_digits(self):
        words=[{'text':'מספספר','bbox':[900,100,970,130]},
               {'text':'ררכב','bbox':[800,100,880,130]},
               {'text':'12121212','bbox':[820,145,950,170]}]
        self.assertEqual([v['text'] for v in n._plate_cells(words)],['12121212'])
        words[0]['text']='מסך'
        self.assertEqual(list(n._plate_cells(words)),[])
    def test_verified_local_vin_requires_matching_plate_and_owner_id(self):
        words=[{'text':'מספר','bbox':[900,100,970,130]},
               {'text':'רכב','bbox':[800,100,880,130]},
               {'text':'12345678','bbox':[820,145,950,170]},
               {'text':'123456782','bbox':[400,250,550,280]}]
        ref={'license_number':'12345678','id_number':'123456782','chassis_number':'1HGCM82633A004352'}
        for plate,accepted in [('12345678',True),('87654321',False)]:
            with patch('license_sparse._repeat',side_effect=['12345678','123456782']),patch('license_details.read_details',return_value={'policy_holder_address':'רחוב לדוגמה 12'}) as detail:
                result=n.verified_fields(Image.new('RGB',(1200,1800)),words,'.',Path('.'),reference={**ref,'license_number':plate})
            self.assertEqual('policy_holder_address' in result,accepted)
            self.assertEqual(detail.called,accepted)
    def test_other_vehicle_cannot_supply_personal_data(self):
        local={'license_number':'12345678','id_number':'123456782'}
        self.assertEqual(n.merge(local,{'license_number':'87654321','policy_holder_name':'אדם אחר'}),local)

    def test_full_maker_can_complete_model_only_reading(self):
        old={'license_number':'12345678','manufacturer_model':'MODEL'}
        full={'license_number':'12345678','manufacturer_model':'MAKE COUNTRY MODEL'}
        self.assertEqual(n.merge(old,full),full)
        self.assertEqual(n.merge(full,old),full)
    def test_conflicting_name_is_omitted(self):
        self.assertEqual(n.merge({'license_number':'12345678','policy_holder_name':'אדם לדוגמה'},
                                 {'license_number':'12345678','policy_holder_name':'שם אחר'}),
                         {'license_number':'12345678'})

    def test_missing_fields_can_be_completed_without_reset(self):
        local={'license_number':'12345678','engine_capacity':'1300'}
        self.assertEqual(n.merge(local,{'license_number':'12345678','policy_holder_name':'אדם לדוגמה'}),
                         {**local,'policy_holder_name':'אדם לדוגמה'})

    def test_caption_without_verified_number_cannot_fill_fields(self):
        with patch('license_sparse._repeat',return_value='87654321'):
            self.assertEqual(n.verified_fields(Image.new('RGB',(1200,1800)),[
                {'text':'מספר','bbox':[900,100,970,130]},
                {'text':'רכב','bbox':[800,100,880,130]},
                {'text':'12345678','bbox':[820,145,950,170]}],'.',Path('.')), {})

    def test_missing_runtime_is_noop(self):
        local={'license_number':'12345678'}
        self.assertIs(n.read_neural(None,'.',Path('.'),local,runtime='/missing'),local)

    def run_process(self,effect=None,output=None):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        root=Path(temp.name); (root/'python').touch(); (root/'charset_v2f.txt').touch()
        local={'license_number':'12345678'}
        with patch.object(n.subprocess,'run',side_effect=effect,
                          return_value=SimpleNamespace(stdout=json.dumps(output).encode())) as proc:
            result=n.read_neural(Image.new('RGB',(1200,1800)),root,root,local,
                                 runtime=root/'python',models=root)
        return result,local,proc

    def test_timed_out_engine_keeps_confirmed_fields(self):
        result,local,proc=self.run_process(effect=subprocess.TimeoutExpired('worker',180))
        self.assertEqual(result,local)
        self.assertEqual(proc.call_args.kwargs['timeout'],180)
        self.assertEqual(proc.call_args.kwargs['env']['HF_HUB_OFFLINE'],'1')

    def test_invalid_coordinates_keep_confirmed_fields(self):
        result,local,_=self.run_process(output={'angle':0,'words':[{'text':'אדם','bbox':[-1,5,10,20]}]})
        self.assertEqual(result,local)

    def test_invalid_rotation_keeps_confirmed_fields(self):
        result,local,_=self.run_process(output={'angle':45,'words':[]})
        self.assertEqual(result,local)

    def test_late_verification_timeout_retains_verified_plate(self):
        words=[{'text':'מספר','bbox':[900,100,970,130]},
               {'text':'רכב','bbox':[800,100,880,130]},
               {'text':'12345678','bbox':[820,145,950,170]},
               {'text':'1HGCM82633A004352','bbox':[300,250,700,280]}]
        with patch('license_sparse._repeat',side_effect=['12345678',subprocess.TimeoutExpired('ocr',8)]):
            fields=n.verified_fields(Image.new('RGB',(1200,1800)),words,'.',Path('.'))
        self.assertEqual(fields,{'license_number':'12345678'})

class OriginalResolutionTests(unittest.TestCase):
    def test_neural_reader_receives_original_pixels(self):
        import io,base64,license_ocr
        raw=io.BytesIO();Image.new('RGB',(4032,3024)).save(raw,format='PNG')
        core=dict(license_number='12345678',chassis_number='1HGCM82633A004352',
                  id_number='123456782',policy_holder_name='אדם לדוגמה')
        with patch('israeli_license.read_form',return_value={}), \
             patch.object(license_ocr,'_spatial_recovery',return_value={}), \
             patch.object(n,'read_neural',return_value=core) as reader:
            result=license_ocr._read_local_license(base64.b64encode(raw.getvalue()).decode())
        self.assertEqual(result,core)
        self.assertEqual(reader.call_args.args[0].size,(4032,3024))

if __name__=='__main__':unittest.main()
