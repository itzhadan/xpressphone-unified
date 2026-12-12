import unittest
from reportlab.pdfbase.pdfmetrics import stringWidth
from policy_renderer import display_text, fitted_size

class RendererLayoutTests(unittest.TestCase):
    def test_mixed_hebrew_keeps_english_model_and_numbers_readable(self):
        self.assertIn('YARIS',display_text('יצרן לדוגמה YARIS'))
        self.assertIn('1234567',display_text('רחוב לדוגמה 123 דירה 4 עיר 1234567'))
        self.assertNotIn('7654321',display_text('רחוב לדוגמה 123 דירה 4 עיר 1234567'))

    def test_long_text_fits_narrow_cell_without_truncation(self):
        text='A long manufacturer and model name ' * 4
        size=fitted_size(text,'Helvetica',75.7)
        self.assertGreater(size,0)
        self.assertLess(size,8)
        self.assertLessEqual(stringWidth(text,'Helvetica',size),75.70001)

    def test_short_values_keep_normal_font_size(self):
        self.assertEqual(fitted_size('1300','Helvetica',60),8)
        self.assertEqual(fitted_size('','Helvetica',60),8)

    def test_invalid_cell_does_not_produce_infinite_font_size(self):
        with self.assertRaises(ValueError):fitted_size('text','Helvetica',0)

if __name__=='__main__':unittest.main()
