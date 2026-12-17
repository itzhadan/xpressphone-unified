import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import urllib.error
import configure_policy_google as setup


class GoogleSetupTests(unittest.TestCase):
    def test_validated_key_preserves_other_settings_and_private_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path=root/'bot_secrets.json'
            path.write_text(json.dumps({'GEMINI_API_KEY':'old-test-key','OTHER':'preserve'}))
            response=SimpleNamespace(status=200)
            class Reply:
                def __enter__(self):return response
                def __exit__(self,*args):pass
            with patch.object(setup,'ROOT',root),patch.object(setup.getpass,'getpass',return_value='synthetic-test-key'),patch.object(setup.urllib.request,'urlopen',return_value=Reply()):
                setup.gemini()
            self.assertEqual(json.loads(path.read_text()),{'GEMINI_API_KEY':'synthetic-test-key','OTHER':'preserve'})
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            backup=list((root/'.credential_backups').iterdir())
            self.assertEqual(len(backup),1)
            self.assertEqual(json.loads(backup[0].read_text())['GEMINI_API_KEY'],'old-test-key')

    def test_rejected_key_cannot_overwrite_existing_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path=root/'bot_secrets.json';path.write_text('{"OTHER":"keep"}')
            with patch.object(setup,'ROOT',root),patch.object(setup.getpass,'getpass',return_value='synthetic-test-key'),patch.object(setup.urllib.request,'urlopen',side_effect=urllib.error.HTTPError('https://google',401,'denied',{},None)):
                with self.assertRaises(urllib.error.HTTPError):setup.gemini()
            self.assertEqual(path.read_text(),'{"OTHER":"keep"}')
            self.assertFalse((root/'.credential_backups').exists())
