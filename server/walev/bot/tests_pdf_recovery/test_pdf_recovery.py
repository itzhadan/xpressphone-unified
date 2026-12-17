import base64
import copy
import subprocess
import sys
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch
from pathlib import Path
import license_ocr as o
from license_pdf import parse_license_words, NS
from license_pdf_layout import chassis, parse_page
from test_pdf_legacy import synthetic_xml


class PDFRecoveryTests(unittest.TestCase):
    def test_printed_separators_are_not_missing_vin_characters(self):
        root=synthetic_xml()
        next(w for w in root.findall('.//x:word',NS) if w.text=='1HGCM82633A004352').text='1HG*CM8263*3A004352'
        self.assertEqual(parse_license_words(ET.tostring(root))['chassis_number'],'1HGCM82633A004352')
        for masked in ('1HG******3A004352','*1HGCM82633A004352','1HGCM82633A00435I','1HG-CM8263-3A004352'):
            self.assertIsNone(chassis(masked))

    def test_proportionally_scaled_pages_keep_text(self):
        root=synthetic_xml();page=root.find('.//x:page',NS)
        page.set('width','1190');page.set('height','1684')
        for w in page.findall('.//x:word',NS):
            for k in ('xMin','xMax','yMin','yMax'):w.set(k,str(float(w.get(k))*2))
        self.assertEqual(len(parse_license_words(ET.tostring(root))),11)

    def test_different_license_pages_are_rejected(self):
        root=synthetic_xml();page=copy.deepcopy(root.find('.//x:page',NS))
        for w in page.findall('.//x:word',NS):
            if w.text=='12345678':w.text='87654321'
            if w.text=='12345678-27-8':w.text='87654321-27-8'
        root.append(page)
        self.assertEqual(parse_license_words(ET.tostring(root)),{})

    def test_complete_digital_pdf_with_optional_blank_weight_never_calls_cloud(self):
        text=parse_license_words(ET.tostring(synthetic_xml()));text.pop('vehicle_weight')
        fail=SimpleNamespace(augment=lambda *args: self.fail('Complete digital PDF must not call external backup'))
        with patch('license_pdf.read_pdf_license',return_value=text),patch.dict(sys.modules,{'license_vision':fail,'license_backup':fail,'license_google':fail}):
            self.assertEqual(o.read_license(base64.b64encode(b'%PDF-test').decode()),text)

    def test_partial_text_is_completed_by_same_vehicle_raster(self):
        text={'license_number':'12345678','chassis_number':'1HGCM82633A004352'}
        with patch('license_pdf.read_pdf_license',return_value=text),patch.object(o.subprocess,'run') as raster,patch.object(o,'_read_raster_license',return_value={'license_number':'12345678','id_number':'123456782'}) as reader,patch.object(Path,'read_bytes',return_value=b'png'):
            result=o._read_local_license(base64.b64encode(b'%PDF-test').decode())
        self.assertEqual(result,{**text,'id_number':'123456782'})
        self.assertTrue(raster.called);self.assertTrue(reader.called)

    def test_partial_text_survives_raster_timeout(self):
        text={'license_number':'12345678','chassis_number':'1HGCM82633A004352'}
        with patch('license_pdf.read_pdf_license',return_value=text),patch.object(o.subprocess,'run',side_effect=subprocess.TimeoutExpired('pdftoppm',30)):
            self.assertEqual(o._read_local_license(base64.b64encode(b'%PDF-test').decode()),text)

    def test_wrong_vehicle_cannot_complete_embedded_text(self):
        text={'license_number':'12345678','chassis_number':'1HGCM82633A004352'}
        self.assertEqual(o._merge_pdf_fields(text,{'license_number':'87654321','policy_holder_name':'אדם אחר'}),text)


class SemanticLayoutTests(unittest.TestCase):
    def page(self):
        # Deliberately displaced from the old fixed grid and on a non-A4 page.
        root=ET.Element('{%s}html'%NS['x']);p=ET.SubElement(root,'{%s}page'%NS['x'],width='900',height='1200')
        def w(x,y,text,width=40):
            n=ET.SubElement(p,'{%s}word'%NS['x'],xMin=str(x),yMin=str(y),xMax=str(x+width),yMax=str(y+12));n.text=text
        for x,y,t,wide in [(730,70,'רישיון',50),(675,70,'רכב',40),(760,100,'מספר',30),(720,100,'רכב',30),(720,120,'12345678',80),
              (760,145,'בעלים',40),(700,145,'אדם',30),(640,145,'לדוגמה',50),
              (350,145,'זהות',30),(245,145,'12345678-2',90),
              (600,190,'שלדה',40),(380,190,'1HG*CM8263*3A004352',200),
              (580,260,'נפח',30),(530,260,'1598',40),
              (770,290,'כולל',30),(705,290,'1580',45),
              (700,225,'לכביש',40),(630,225,'05/2020',60),
              (610,120,'M1',20),(570,120,'רכב',30),(520,120,'דוגמה',40),
              (770,165,'מען',30),(715,165,'רחוב',40),(655,165,'הדוגמה',50),(620,165,'10',25),(575,165,'דירה',35),(550,165,'2',15),(510,165,'עיר',30),(445,165,'לדוגמה',50),(385,165,'12345',45),(680,600,'תוצר',40),(620,600,'יצרן',40),(555,600,'דוגמה',50),(680,625,'מסחרי',40),(600,625,'MODEL',60),(555,625,'X',20),(400,850,'12345678-27-8',100),(500,920,'12345',45),(700,890,'אדם',30),(640,890,'לדוגמה',50)]:w(x,y,t,wide)
        return root,p

    def test_displaced_labelled_fields_and_coupon(self):
        root,p=self.page();result=parse_license_words(ET.tostring(root))
        self.assertEqual(result,{'license_number':'12345678','chassis_number':'1HGCM82633A004352','id_number':'123456782','policy_holder_name':'אדם לדוגמה','engine_capacity':'1598','vehicle_weight':'1580','registration_date':'05/2020','vehicle_type_category':'M1','vehicle_type':'רכב דוגמה','policy_holder_address':'רחוב הדוגמה 10 דירה 2 עיר לדוגמה 12345','manufacturer_model':'יצרן דוגמה X MODEL'})

    def test_missing_identity_or_conflicting_coupon_blocks_personal_fields(self):
        for target in ('1HG*CM8263*3A004352','12345678-27-8'):
            root,p=self.page()
            next(n for n in p.findall('.//x:word',NS) if n.text==target).text='invalid'
            self.assertEqual(parse_page(p,NS),{})

