"""Offline capacity regression for the fixed-size RomPager landing page."""
import re
import json
import subprocess
import unittest
from unittest.mock import patch
import build_native as b
from native_entry import parse_entry_paths


class CapacityTests(unittest.TestCase):
    def test_exact_selection_beats_largest_first(self):
        long = '/html/synoptic/long_name.js'
        short = ['/a.js', '/b.js']
        budget = sum(len(b.script_tag(n)) for n in short)
        self.assertLessEqual(len(b.script_tag(long)), budget)
        # Largest individual resource cannot fit alongside either short one.
        self.assertEqual(set(b.select_payload_resources([(long, 110), (short[0], 80), (short[1], 80)], 150, budget)), set(short))

    def test_no_over_budget_selection(self):
        self.assertIsNone(b.select_payload_resources([('/a.js', 10), ('/b.js', 10)], 20, len(b.script_tag('/a.js'))))

    def test_real_payload_size_fits_compact_parser_order(self):
        blob = bytearray()
        resources = {}
        for name in b.RESOURCE_NAMES:
            off = len(blob)
            length = 4096 if name == b.BOOTSTRAP_RESOURCE else 2600
            blob.extend(b' ' * length + b'\0')
            resources[name] = {'url':name, 'terminated':True, 'items':[{'type':1,'offset':off}]}
        data = 'a'*46215
        packed = b.distribute(data, resources, bytes(blob), 36972)
        paths = list(packed)[1:] + [b.BOOTSTRAP_RESOURCE]
        html = b.index_page(paths)
        self.assertIn('document.write(',html)
        self.assertLessEqual(len(html.encode('ascii')),672)
        self.assertEqual(parse_entry_paths(html),paths)
        self.assertEqual(''.join(re.findall(r'window\.H910P_PACK\+="([^"]+)";',''.join(x for vals in packed.values() for x in vals))),data)
        # Execute the actual inline manifest in Node, recording the parser
        # writes. Validate output paths and ensure precisely one synchronous write.
        js = html.split('<script>',1)[1].rsplit('</script>',1)[0]
        program = 'let writes=[];global.document={write:s=>writes.push(s)};'+js+';console.log(JSON.stringify(writes))'
        writes = json.loads(subprocess.check_output(['node','-e',program],text=True))
        self.assertEqual(len(writes),1)
        self.assertEqual(re.findall(r'<script src=([^>]+)></script>',writes[0]),paths)
        self.assertNotIn('async',writes[0])
        with self.assertRaises(ValueError):
            parse_entry_paths(html.replace('document.write','document.writeln'))

    def test_fallback_is_static_and_preserves_exact_data(self):
        boot = '/Help/hlpnetw.htm'
        names = [boot, '/a.js', '/b.js']
        retired = ['/retired.js', '/mixed.js', '/alias.js']
        all_names = names + retired
        blob = bytearray()
        resources = {}
        for name in all_names:
            if name == '/alias.js':
                resources[name] = {'url':name, 'terminated':True, 'items':resources['/a.js']['items']}
                continue
            off = len(blob)
            length = 4096 if name == boot else 1500 if name == '/retired.js' else 100
            blob.extend(b' ' * length + b'\0')
            resources[name] = {'url':name,'terminated':True,'items':[{'type':2 if name == '/mixed.js' else 1,'offset':off}]}
        data = 'a'*1000
        with patch.object(b,'RESOURCE_NAMES',names),patch.object(b,'RETIRED_SYNOPTIC',retired):
            packed=b.distribute(data,resources,bytes(blob),800)
            self.assertIn('/retired.js',packed)
            self.assertNotIn('/mixed.js',packed)
            self.assertNotIn('/alias.js',packed)
            html=b.index_page(list(packed)[1:]+[boot])
            self.assertLessEqual(len(html.encode('ascii')),672)
            self.assertEqual(''.join(re.findall(r'window\.H910P_PACK\+="([^"]+)";',''.join(x for vals in packed.values() for x in vals))),data)


if __name__ == '__main__':
    unittest.main()
