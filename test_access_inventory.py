import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / 'tools'))
from inspect_live_access import candidate_pages, inspect_page

class AccessInventoryTests(unittest.TestCase):
    def test_read_only_candidates_and_value_redaction(self):
        self.assertEqual(candidate_pages(['/set_acc.htm','/Help/hlpacce.htm','/logout.htm','/reset_access.htm','/ups_cont.htm']), ['/set_acc.htm'])
        inventory = inspect_page('<form action="/Forms/manager_1" method="post"><input name="ManagerPassword" type="password" value="not-for-output" maxlength="10"></form>')
        self.assertEqual(inventory['forms'][0]['fields'][0]['name'],'ManagerPassword')
        self.assertNotIn('not-for-output',json.dumps(inventory))
        self.assertEqual(inventory['forms'][0]['action'],'/Forms/manager_1')
