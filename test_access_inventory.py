import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / 'tools'))
from inspect_live_access import candidate_pages, inspect_page

class AccessInventoryTests(unittest.TestCase):
    def test_read_only_candidates_and_value_redaction(self):
        self.assertEqual(candidate_pages(['/set_acc.htm','/pas_mgr.htm','/Help/hlpacce.htm','/logout.htm','/reset_access.htm','/ups_cont.htm']), ['/pas_mgr.htm','/set_acc.htm'])
        inventory = inspect_page('<form action="/Forms/manager_1" method="post"><input name="ManagerPassword" type="password" value="not-for-output" maxlength="10"></form>')
        self.assertEqual(inventory['forms'][0]['fields'][0]['name'],'ManagerPassword')
        self.assertNotIn('not-for-output',json.dumps(inventory))
        self.assertEqual(inventory['forms'][0]['action'],'/Forms/manager_1')

    def test_negotiated_auth_and_stop_on_rejection(self):
        import io
        import tempfile
        from contextlib import redirect_stdout
        from types import SimpleNamespace
        from unittest.mock import patch
        import inspect_live_access as m
        paths = ['/app_upload.htm','/pas_mgr.htm','/set_sys.htm']
        records = [{'url':p,'items':[]} for p in paths]
        calls = []
        def curl(args, **kwargs):
            calls.append(args[-1])
            self.assertIn('--anyauth', args)
            self.assertNotIn('fixture-secret',' '.join(args))
            config = Path(args[args.index('--config')+1])
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)
            self.assertIn('fixture-secret',config.read_text())
            headers = Path(args[args.index('--dump-header')+1])
            headers.write_text('HTTP/1.0 401 Unauthorized\nWWW-Authenticate: Digest realm="fixture", nonce="hidden-nonce"\n')
            code = b'200' if args[-1].endswith('/app_upload.htm') else b'401'
            return SimpleNamespace(stdout=b'<html>fixture</html>\n'+code,returncode=0)
        with tempfile.TemporaryDirectory() as tmp:
            archive=Path(tmp)/'factory.zip';archive.write_bytes(b'fixture')
            output=io.StringIO()
            with patch.object(sys,'argv',['inspect_live_access',str(archive),'192.168.0.91']), patch.object(m,'sha256',return_value=m.FACTORY_SHA), patch.object(m,'load_zip',return_value=('',b'fixture')), patch.object(m,'read_image',return_value=SimpleNamespace(unpacked=b'fixture')), patch.object(m,'discover',return_value=(0,records)), patch.object(m,'extract',return_value=''), patch('builtins.input',return_value='admin'), patch.object(m.getpass,'getpass',return_value='fixture-secret'), patch.object(m.subprocess,'run',side_effect=curl), redirect_stdout(output):
                self.assertEqual(m.main(),0)
            self.assertEqual(calls,['http://192.168.0.91/app_upload.htm','http://192.168.0.91/pas_mgr.htm'])
            self.assertIn('Digest',output.getvalue())
            self.assertNotIn('hidden-nonce',output.getvalue())
            self.assertNotIn('fixture-secret',output.getvalue())
