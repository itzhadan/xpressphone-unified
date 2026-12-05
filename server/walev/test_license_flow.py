import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import policy_flow as flow
from license_ocr import extract_fields

class InlineThread:
    def __init__(self,target,**kw): self.target=target
    def start(self): self.target()

class LicenseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.base=patch.object(flow,'BASE',Path(self.temp.name));self.base.start()
        salt=b'x'*16
        self.credential=salt.hex()+':'+hashlib.pbkdf2_hmac('sha256',b'pass',salt,600000).hex()
        self.env=patch.dict(os.environ,{'POLICY_USER_HASHES':json.dumps({'123':self.credential})});self.env.start()
        self.messages=[]
        self.send=lambda phone,text:self.messages.append(text)
    def tearDown(self): self.env.stop();self.base.stop();self.temp.cleanup()
    def say(self,text): return flow.handle_policy_text('123',text,self.send,lambda *a,**k:None)
    def state(self):
        with closing(flow.connect()) as c: row=c.execute('SELECT state FROM policy_state WHERE phone=?',('123',)).fetchone()
        return json.loads(row[0]) if row and row[0] else None
    def login(self): self.say('העלאת רישיון רכב');self.say('pass')
    def upload(self,fields):
        with patch('license_ocr.read_license',return_value=fields),patch.object(flow.threading,'Thread',InlineThread):
            return flow.handle_policy_media('123',{'id':'42'},lambda mid:'test',self.send)
    def test_complete_ocr_delivers_sample_without_confirmation(self):
        self.login()
        (flow.BASE/'template.png').touch();(flow.BASE/'Rubik-Medium.ttf').touch()
        fields={k:'דוגמה' for k,_ in flow.FIELDS if k not in ('amount','total_premium','secondary_agent_number')}
        with patch('license_ocr.read_license',return_value=fields),patch.object(flow.threading,'Thread',InlineThread),patch.object(flow,'deliver_sample') as deliver:
            flow.handle_policy_media('123',{'id':'42'},lambda mid:'test',self.send,lambda *a,**kw:None)
        deliver.assert_called_once()
        self.assertEqual(self.state()['step'],'license')
    def test_optional_blank_weight_does_not_block_complete_sample(self):
        self.login()
        (flow.BASE/'template.png').touch();(flow.BASE/'Rubik-Medium.ttf').touch()
        fields={k:'דוגמה' for k,_ in flow.FIELDS if k not in ('amount','total_premium','secondary_agent_number','vehicle_weight')}
        with patch('license_ocr.read_license',return_value=fields),patch.object(flow.threading,'Thread',InlineThread),patch.object(flow,'deliver_sample') as deliver:
            flow.handle_policy_media('123',{'id':'42'},lambda mid:'test',self.send,lambda *a,**kw:None)
        deliver.assert_called_once()
        self.assertEqual(deliver.call_args.args[1]['vehicle_weight'],'')
    def test_partial_ocr_never_delivers_automatically(self):
        self.login()
        with patch('license_ocr.read_license',return_value={'license_number':'12345678'}),patch.object(flow.threading,'Thread',InlineThread),patch.object(flow,'deliver_sample') as deliver:
            flow.handle_policy_media('123',{'id':'42'},lambda mid:'test',self.send,lambda *a,**kw:None)
        deliver.assert_not_called();self.assertEqual(self.state()['step'],'fields')
    def address_pending(self):
        self.login()
        fields={k:'דוגמה' for k,_ in flow.FIELDS if k not in ('policy_holder_address','amount','total_premium','secondary_agent_number')}
        self.upload(fields)
        self.assertEqual(flow.FIELDS[self.state()['index']][0],'policy_holder_address')
    def test_skip_and_confirm_command_is_never_saved_as_address(self):
        self.address_pending();self.say('דלג ואשר')
        self.assertEqual(self.state()['fields']['policy_holder_address'],'')
        self.assertEqual(self.state()['step'],'confirm')
        self.assertTrue(self.state()['source_review_shown'])
    def test_approval_while_address_missing_does_not_become_address(self):
        self.address_pending();before=self.state();self.say('מאשר')
        self.assertEqual(self.state(),before)
        self.assertIn('הפקודה לא נשמרה',self.messages[-1])
    def test_real_address_is_preserved(self):
        self.address_pending();self.say('רחוב לדוגמה 12 דירה 4')
        self.assertEqual(self.state()['fields']['policy_holder_address'],'רחוב לדוגמה 12 דירה 4')
    def test_manual_option_skips_fixed_amounts_and_requires_review(self):
        self.login();self.say('1')
        self.assertEqual(self.state()['step'],'fields')
        self.assertEqual(self.state()['index'],0)
        for key,label in flow.FIELDS:
            if key not in ('amount','total_premium','secondary_agent_number'):self.say('12345678' if key=='license_number' else 'דוגמה')
        state=self.state()
        self.assertEqual(state['step'],'confirm')
        self.assertEqual(state['fields']['amount'],'4799')
        self.assertEqual(state['fields']['total_premium'],'4799')
    def test_upload_option_keeps_media_ready(self):
        self.login();self.say('2')
        self.assertEqual(self.state()['step'],'license')
        self.upload({'license_number':'12345678'})
        self.assertEqual(self.state()['step'],'fields')
    def test_unverified_layout_cannot_supply_name_or_model(self):
        import israeli_license
        bogus={'policy_holder_name':'טקסט שגוי','manufacturer_model':'דגם שגוי'}
        with patch.object(israeli_license,'_read_form',return_value=bogus):
            self.assertEqual(israeli_license.read_form(None,'unused',Path('.')),{})
    def test_plate_without_vin_does_not_supply_personal_text(self):
        import israeli_license
        partial={'license_number':'12345678','policy_holder_name':'טקסט שגוי','manufacturer_model':'דגם שגוי','vehicle_type':'אופנוע'}
        with patch.object(israeli_license,'_read_form',return_value=partial):
            self.assertEqual(israeli_license.read_form(None,'unused',Path('.')),{'license_number':'12345678','vehicle_type':'אופנוע'})
    def test_optional_weight_and_preserved_license_type(self):
        self.login();self.upload({'license_number':'12345678','vehicle_type':'אופנוע'})
        self.assertEqual(self.state()['fields']['vehicle_type'],'אופנוע')
        self.assertEqual(self.state()['fields']['vehicle_weight'],'')
        self.upload({'license_number':'12345678','vehicle_weight':'1580','vehicle_type':'פרטי'})
        self.assertEqual(self.state()['fields']['vehicle_weight'],'1580')
        self.assertEqual(self.state()['fields']['vehicle_type'],'פרטי')
    def test_license_type_is_source_data_and_can_be_corrected(self):
        self.login();self.upload({'license_number':'12345678','vehicle_type':'אופנוע'})
        self.assertEqual(self.state()['source_fields']['vehicle_type'],'אופנוע')
        self.assertNotIn('הגדרת הטופס',next(x for x in flow.source_review(self.state()).splitlines() if x.startswith('סוג הרכב')))
        self.say('תקן סוג רכב')
        self.assertEqual(flow.FIELDS[self.state()['index']][0],'vehicle_type')
        self.say('רכב דוגמה')
        self.assertEqual(self.state()['fields']['vehicle_type'],'רכב דוגמה')

    def test_weight_requires_label_and_consistent_reads(self):
        from PIL import Image
        import israeli_license
        from types import SimpleNamespace
        sample=Image.new('RGB',(500,900),'white')
        with tempfile.TemporaryDirectory() as td, patch.object(israeli_license,'stripe_crop',return_value=sample), patch.object(israeli_license.subprocess,'run',return_value=SimpleNamespace(stdout='משקל כולל = 1580'.encode())):
            self.assertEqual(israeli_license.read_weight(sample,td,Path(td)),'1580')
    def test_tire_numbers_are_not_weight(self):
        from PIL import Image
        import israeli_license
        from types import SimpleNamespace
        sample=Image.new('RGB',(500,900),'white')
        with tempfile.TemporaryDirectory() as td, patch.object(israeli_license,'stripe_crop',return_value=sample), patch.object(israeli_license.subprocess,'run',return_value=SimpleNamespace(stdout='140/70R-12 65 P משקל כולל משקל עצמי'.encode())):
            self.assertIsNone(israeli_license.read_weight(sample,td,Path(td)))
    def test_login_remembered_after_session_ends(self):
        self.login();self.say('בטל');self.say('העלאת רישיון רכב')
        self.assertEqual(self.state()['step'],'license')
    def test_changed_code_invalidates_remembered_login(self):
        self.login();self.say('בטל')
        with patch.object(flow,'credentials',return_value={'123':self.credential+'changed'}):
            self.say('העלאת רישיון רכב')
            self.assertEqual(self.state()['step'],'code')
    def test_forget_requires_code_again(self):
        self.login();self.say('שכח התחברות');self.say('העלאת רישיון רכב')
        self.assertEqual(self.state()['step'],'code')
    def test_other_number_cannot_use_remembered_login(self):
        self.login()
        flow.handle_policy_text('456','העלאת רישיון רכב',self.send,lambda *a,**k:None)
        self.assertIn('מורשים',self.messages[-1])
    def test_authentication_before_media(self):
        self.say('העלאת רישיון רכב')
        with patch('license_ocr.read_license') as read:
            self.assertTrue(flow.handle_policy_media('123',{'id':'42'},lambda x:'',self.send));read.assert_not_called()
        self.assertEqual(self.state()['step'],'code')
    def test_fields_and_fixed_amount(self):
        self.login();self.upload({'license_number':'12345678','amount':'1','total_premium':'2'})
        state=self.state();self.assertEqual(state['fields']['amount'],'4799');self.assertEqual(state['fields']['total_premium'],'4799')
        self.assertEqual(flow.FIELDS[state['index']][0],'policy_holder_name')
    def test_review_required_and_corrections(self):
        self.login();self.upload({k:'test' for k,_ in flow.FIELDS})
        self.assertEqual(self.state()['step'],'confirm')
        self.say('תקן סכום');self.assertEqual(self.state()['fields']['amount'],'4799')
        self.say('תקן מספר רישוי');self.say('87654321')
        self.assertEqual(self.state()['step'],'confirm');self.assertEqual(self.state()['fields']['license_number'],'87654321')
    def test_partial_upload_prompts_for_only_missing_field(self):
        self.login()
        original = {key: 'test' for key, _ in flow.FIELDS if key != 'chassis_number'}
        self.upload(dict(original, chassis_number=' '))
        self.assertIn('נשאר להשלים פרט אחד בלבד', self.messages[-1])
        self.assertIn('שלח עכשיו רק את מספר שלדה', self.messages[-1])
        self.say('1HGCM82633A004352')
        self.assertEqual(self.state()['step'], 'confirm')
        self.assertEqual(self.state()['fields']['license_number'], original['license_number'])
        self.assertIn('כתוב אשר להפקה', self.messages[-1])

    def test_repeat_upload_starts_fresh(self):
        self.login();self.upload({'license_number':'12345678','chassis_number':'OLD'})
        self.upload({'license_number':'87654321'})
        self.assertNotIn('chassis_number',self.state()['fields'])
        self.assertNotIn('chassis_number',self.state()['source_fields'])
    def test_source_review_reports_manual_difference_without_overwriting_source(self):
        self.login();self.upload({k:'test' for k,_ in flow.FIELDS})
        self.say('תקן מספר רישוי');self.say('87654321')
        self.assertEqual(self.state()['source_fields']['license_number'],'test')
        self.assertIn('שונה מהקריאה במקור: test',self.messages[-1])
        self.assertIn('הגדרת הטופס; לא אימות מהרישיון',self.messages[-1])
        self.assertTrue(self.state()['source_review_shown'])
    def test_manual_fields_are_not_presented_as_verified(self):
        report=flow.source_review({'fields':{'license_number':'12345678'}})
        self.assertIn('לא אומת מול המקור',report)
        self.assertNotIn('תואם לערך שנקרא אוטומטית',report)
    def test_legacy_confirmation_displays_review_before_rendering(self):
        self.login();self.upload({k:'test' for k,_ in flow.FIELDS})
        state=self.state();state.pop('source_review_shown');state.pop('source_fields')
        with closing(flow.connect()) as c,c:
            c.execute('UPDATE policy_state SET state=? WHERE phone=?',(json.dumps(state),'123'))
        from unittest.mock import Mock
        send_document=Mock()
        flow.handle_policy_text('123','אשר',self.send,send_document)
        send_document.assert_not_called()
        self.assertEqual(self.state()['step'],'confirm')
        self.assertIn('לא אומת מול המקור',self.messages[-1])
    def test_cancellation_drops_ocr_result(self):
        self.login()
        def download(mid): self.say('בטל');return 'test'
        with patch('license_ocr.read_license',return_value={'license_number':'12345678'}),patch.object(flow.threading,'Thread',InlineThread):
            flow.handle_policy_media('123',{'id':'42'},download,self.send)
        self.assertIsNone(self.state());self.assertNotIn('פרטים שנקראו',self.messages[-1])
    def test_ambiguous_or_invalid_fields_omitted(self):
        got=extract_fields('מספר רישוי: 12345678\nמספר רישוי: 87654321\nמספר זהות: 111111111\nמספר שלדה: BAD\nנפח מנוע: 1598')
        self.assertEqual(got,{'engine_capacity':'1598'})
    def test_unreadable_license_continues_with_manual_questions(self):
        self.login();self.upload({})
        self.assertEqual(self.state()['step'],'fields')
        self.assertEqual(self.state()['index'],0)
        self.assertIn('בלי להעלות שוב',self.messages[-1])
        self.say('12345678')
        self.assertEqual(flow.FIELDS[self.state()['index']][0],'policy_holder_name')

    def test_ocr_exception_continues_manually(self):
        self.login()
        with patch('license_ocr.read_license',side_effect=RuntimeError('internal diagnostic')),patch.object(flow.threading,'Thread',InlineThread):
            flow.handle_policy_media('123',{'id':'42'},lambda mid:'test',self.send)
        self.assertEqual(self.state()['step'],'fields')
        self.assertNotIn('internal diagnostic',self.messages[-1])
        self.assertIn('מספר רישוי',self.messages[-1])

    def test_download_failure_continues_manually(self):
        self.login()
        with patch.object(flow.threading,'Thread',InlineThread):
            flow.handle_policy_media('123',{'id':'42'},lambda mid:(_ for _ in ()).throw(ConnectionError()),self.send)
        self.assertEqual(self.state()['step'],'fields')
        self.assertIn('להוריד',self.messages[-1])

    def test_unreadable_upload_can_finish_and_deliver_pdf(self):
        self.login();self.upload({})
        self.assertEqual(self.state()['step'],'fields')
        for _ in range(len(flow.FIELDS)):
            if self.state()['step']=='confirm':break
            self.say('12345678' if self.state()['index']==0 else 'דוגמה')
        self.assertEqual(self.state()['step'],'confirm')
        (flow.BASE/'template.png').touch()
        (flow.BASE/'Rubik-Medium.ttf').touch()
        from types import SimpleNamespace
        from unittest.mock import Mock
        sent=Mock(return_value=(200,'ok'))
        with patch.dict(sys.modules,{'policy_renderer':SimpleNamespace(render=lambda fields,base:b'%PDF-test')}):
            flow.handle_policy_text('123','אשר',self.send,sent)
        sent.assert_called_once()
        self.assertFalse(Path(sent.call_args.args[1]).exists())

if __name__=='__main__': unittest.main()
