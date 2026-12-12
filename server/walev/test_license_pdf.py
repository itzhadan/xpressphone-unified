"""Synthetic layout fixtures; no customer PDFs or extracted customer values."""
import base64
from types import SimpleNamespace
import subprocess
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import license_ocr
from license_pdf import NS, parse_license_words, read_pdf_license


def synthetic_xml():
    root = ET.Element('{%s}html' % NS['x'])
    page = ET.SubElement(root, '{%s}page' % NS['x'], width='595', height='842')

    def word(x, y, right, text):
        node = ET.SubElement(page, '{%s}word' % NS['x'],
                             xMin=str(x), yMin=str(y), xMax=str(right), yMax=str(y+12))
        node.text = text

    for item in [
        (483,62,530,'12345678'), (151,123,273,'1HGCM82633A004352'),
        (392,123,435,'05/2020'), (438,123,467,'שיבכל'), (471,123,493,'הילע'),
        (496,123,519,'דעומ'), (197,650,278,'12345678-27-8'),
        (531,75,549,'םדא'), (497,75,527,'המגודל'),
        (377,673,394,'םדא'), (342,673,372,'המגודל'),
        (176,75,241,'12345678-2'),
        (530,86,549,'בוחר'), (489,86,520,'המגודה'), (465,86,480,'10'),
        (430,86,460,'הריד'), (410,86,420,'2'), (380,86,400,'ריע'),
        (335,86,375,'המגודל'), (285,86,325,'12345'), (260,703,294,'12345'),
        (498,328,524,'ןרצי'), (476,328,490,'המגוד'), (475,345,520,'MODEL-1'),
        (397,147,424,'1598'), (508,183,535,'1580'), (387,62,404,'M1'),
        (360,62,380,'בכר'), (325,62,350,'המגוד'),
    ]:
        word(*item)
    return root


class DigitalLicenseTests(unittest.TestCase):
    def test_reads_supported_layout_and_hebrew_order(self):
        fields = parse_license_words(ET.tostring(synthetic_xml()))
        expected = {
            'license_number':'12345678', 'chassis_number':'1HGCM82633A004352',
            'registration_date':'05/2020', 'policy_holder_name':'אדם לדוגמה',
            'policy_holder_address':'רחוב הדוגמה 10 דירה 2 עיר לדוגמה 12345',
            'manufacturer_model':'יצרן דוגמה MODEL-1', 'id_number':'123456782',
            'engine_capacity':'1598', 'vehicle_weight':'1580',
            'vehicle_type_category':'M1', 'vehicle_type':'רכב דוגמה',
        }
        self.assertEqual(fields, expected)

    def test_logical_hebrew_word_order_is_also_supported(self):
        root = synthetic_xml()
        for word in root.findall('.//x:word',NS):
            if any('\u05d0' <= char <= '\u05ea' for char in word.text):
                word.text = word.text[::-1]
        fields = parse_license_words(ET.tostring(root))
        self.assertEqual(fields['policy_holder_name'],'אדם לדוגמה')
        self.assertIn('רחוב הדוגמה', fields['policy_holder_address'])

    def test_conflicting_coupon_rejects_layout(self):
        root = synthetic_xml()
        next(w for w in root.findall('.//x:word',NS) if w.text=='12345678-27-8').text='99999999-27-8'
        self.assertEqual(parse_license_words(ET.tostring(root)), {})

    def test_conflicting_name_is_not_used(self):
        root = synthetic_xml()
        next(w for w in root.findall('.//x:word',NS) if w.text=='םדא' and float(w.get('yMin'))>600).text='רחא'
        fields = parse_license_words(ET.tostring(root))
        self.assertNotIn('policy_holder_name', fields)
        self.assertEqual(fields['license_number'],'12345678')

    def test_invalid_id_checksum_is_not_used(self):
        root = synthetic_xml()
        next(w for w in root.findall('.//x:word',NS) if w.text=='12345678-2').text='111111111'
        self.assertNotIn('id_number',parse_license_words(ET.tostring(root)))

    def test_digital_path_skips_image_ocr(self):
        raw = b'%PDF-synthetic-test'
        result = SimpleNamespace(stdout=ET.tostring(synthetic_xml()))
        with patch('license_pdf.subprocess.run',return_value=result), \
             patch('israeli_license.read_form',side_effect=AssertionError('OCR should not run')):
            fields = license_ocr.read_license(base64.b64encode(raw).decode())
        self.assertEqual(fields['license_number'],'12345678')

    def test_missing_extractor_and_timeout_return_to_image_path(self):
        for error in [FileNotFoundError(),subprocess.TimeoutExpired('pdftotext',20)]:
            with self.subTest(error=type(error).__name__), patch('license_pdf.subprocess.run',side_effect=error):
                self.assertEqual(read_pdf_license(b'%PDF-test'),{})

    def test_scanned_or_unrecognized_pdf_has_no_embedded_values(self):
        root = ET.Element('{%s}html' % NS['x'])
        ET.SubElement(root,'{%s}page' % NS['x'],width='595',height='842')
        self.assertEqual(parse_license_words(ET.tostring(root)),{})


if __name__=='__main__':
    unittest.main()
