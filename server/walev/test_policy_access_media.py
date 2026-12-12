import unittest
from unittest.mock import patch
import policy_access as access

class RestrictedMediaTests(unittest.TestCase):
    def test_pdf_only_route_passes_document_sender(self):
        text=lambda *a,**kw:None
        document=lambda *a,**kw:None
        download=lambda mid:'synthetic'
        with patch.object(access,'_credential',return_value='synthetic'),patch.object(access,'_uses_main_menu',return_value=False),patch('policy_flow.handle_policy_media',return_value=True) as media:
            self.assertTrue(access.handle_restricted_policy_message({'type':'image','image':{'id':'synthetic'}},'123',lambda p:False,text,document,download))
        self.assertIs(media.call_args.args[4],document)
        self.assertIs(media.call_args.args[2],download)
    def test_unauthorized_sender_cannot_reach_media_flow(self):
        with patch.object(access,'_credential',return_value=None),patch('policy_flow.handle_policy_media') as media:
            self.assertFalse(access.handle_restricted_policy_message({'type':'image','image':{}},'123',lambda p:False,lambda *a:None,lambda *a:None,lambda x:None))
        media.assert_not_called()

if __name__=='__main__':unittest.main()
