"""Test exact payload recovery, including the actual browser bootstrap code."""
import base64
import gzip
import json
import random
import subprocess
import unittest
import build_native as builder
from asset_codec import ALPHABET, encode, decode, browser_decoder
from asset_transform import pack, unpack, candidates, TRANSFORM, DIRECT_TRANSFORM, DIRECT_LIMIT, pack_direct


class AssetCodecTests(unittest.TestCase):
    def test_all_bytes_and_block_boundaries(self):
        rng = random.Random(481)
        for n in (0,1,4,5,19,31,32,33,64,65,256,36972):
            raw = rng.randbytes(n)
            for kind in ('base85','base122'):
                payload = encode(raw,kind)
                self.assertEqual(decode(payload,n,kind),raw)
                self.assertTrue(payload.isascii())
                self.assertFalse(any(c in payload for c in '\x00\n\r"\\'))
        self.assertEqual(len(ALPHABET),122)
        self.assertEqual(len(encode(bytes(36972),'base122')),42772)
        self.assertEqual(len(encode(bytes(36972),'base85')),46215)

    def test_bad_encoding_is_rejected(self):
        for bad in ('\0'+'a'*36,'a'*36,ALPHABET[-1]*37):
            with self.assertRaises(ValueError):
                decode(bad,32,'base122')
        # A full-size encoded block may not carry nonzero bytes beyond
        # the original declared payload.
        with self.assertRaises(ValueError):
            decode(encode(b'ab','base122'),1,'base122')

    def test_real_script_strings_and_gzip_bootstrap(self):
        css = 'body{color:#17252f} .test::after{content:"Δ"}'
        js = 'window.test="UPS ✓";'
        raw = (css+'\0'+js).encode()
        for transform, payload in [('none',raw),(TRANSFORM,pack(raw.decode(), ['body','color','window','UPS'])),(DIRECT_TRANSFORM,pack_direct(raw,['body','color','window','UPS']))]:
            self.assertEqual(unpack(payload,transform),raw)
            data = gzip.compress(payload,mtime=0)
            for kind in ('base85','base122'):
                encoded=encode(data,kind)
                # Raw external JS string literals, split at deliberately awkward
                # boundaries. No JSON re-escaping of packed source bytes.
                scripts='window.H910P_PACK="";'+''.join(
                    'window.H910P_PACK+="'+encoded[i:i+17]+'";'
                    for i in range(0,len(encoded),17))
                bootstrap='\n'.join(builder.browser_bootstrap(len(encoded),len(data),kind,transform))
                runner = (
                    'const vm=require("node:vm");const appended=[];'
                    'const main={};const document={querySelector:()=>main,'
                    'createElement:tag=>({tag}),head:{appendChild:e=>appended.push(e)},'
                    'getElementById:()=>main};main.appendChild=e=>appended.push(e);'
                    'const context={document,Blob,Response,DecompressionStream,TextDecoder,console};'
                    'context.window=context;'
                    'vm.runInNewContext('+json.dumps(scripts)+',context);'
                    'Promise.resolve(vm.runInNewContext('+json.dumps(bootstrap)+',context)).then(()=>{'
                    'console.log(JSON.stringify({css:appended.find(e=>e.tag==="style")?.textContent,'
                    'js:appended.find(e=>e.tag==="script")?.textContent,error:main.textContent||null}));'
                    '}).catch(e=>{console.error(e);process.exit(1)});'
                )
                result=json.loads(subprocess.check_output(['node','-e',runner],text=True))
                self.assertEqual(result,{'css':css,'js':js,'error':None})


    def test_dictionary_source_roundtrip_and_measured_savings(self):
        from unittest.mock import patch
        with patch.object(builder, "firmware_schema_source", return_value="window.U=window.U||{};U.oemCatalog=[];"):
            data=(builder.SRC/"ui.css").read_bytes()+b"\0"+builder.assemble_js(b"").encode("utf-8")
        opts=candidates(data)
        best,encoded=opts[0]
        self.assertIn(best,(TRANSFORM,DIRECT_TRANSFORM))
        self.assertEqual(unpack(encoded,best),data)
        self.assertLess(len(gzip.compress(encoded,mtime=0)),len(gzip.compress(data,mtime=0))-383)
        legacy=min(len(gzip.compress(d,compresslevel=9,mtime=0)) for k,d in opts if k==TRANSFORM)
        direct=min(len(gzip.compress(d,compresslevel=9,mtime=0)) for k,d in opts if k==DIRECT_TRANSFORM)
        self.assertLess(direct,legacy-500)

    def test_all_dictionary_token_values_and_unicode(self):
        words=[f"word{i:03d}!" for i in range(128)]
        source="Δ UPS ✓ "+ " ".join(words)+"\0end"
        encoded=pack(source,words)
        self.assertEqual(unpack(encoded,TRANSFORM),source.encode())
        with self.assertRaises(ValueError):
            unpack(b"hello\x02\x02\x01\x7f",TRANSFORM)

    def test_direct_dictionary_all_tokens_and_literal_bytes(self):
        entries=[f"word{i:03d}!" for i in range(DIRECT_LIMIT)]
        raw=b" ".join(w.encode() for w in entries)+b"\0"+bytes(range(256))
        self.assertEqual(unpack(pack_direct(raw,entries),DIRECT_TRANSFORM),raw)
        for body in (b"\xff",b"\x01",b"\x01\xff",b"\xffa"):
            with self.assertRaises(ValueError):
                unpack(b"word\x02\x02"+body,DIRECT_TRANSFORM)

    def test_direct_dictionary_second_bank_browser_restore(self):
        entries=[f"word{i:03d}!" for i in range(DIRECT_LIMIT)]
        text=" ".join(entries)+"\0Unicode: Δ ✓"
        source=pack_direct(text.encode(),entries)
        runner=r"""
const fs=require('node:fs'),vm=require('node:vm');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const ctx={raw:new Uint8Array(Buffer.from(input.data,'base64')),TextDecoder};
vm.runInNewContext(input.script,ctx);
process.stdout.write(ctx.code);
"""
        from asset_transform import browser_restore
        payload=json.dumps({'data':base64.b64encode(source).decode(),'script':'\n'.join(browser_restore(DIRECT_TRANSFORM))})
        result=subprocess.check_output(['node','-e',runner],input=payload,text=True)
        self.assertEqual(result,text)

    def test_every_alphabet_character_is_preserved_by_js(self):
        # JS lexical parsing of every allowed control and printable character.
        program='const vm=require("node:vm");const ctx={};ctx.window=ctx;vm.runInNewContext('
        program+=json.dumps('window.H910P_PACK="'+ALPHABET+'";')+',ctx);console.log(JSON.stringify([...ctx.H910P_PACK].map(c=>c.charCodeAt(0))));'
        actual=json.loads(subprocess.check_output(['node','-e',program],text=True))
        self.assertEqual(actual,list(map(ord,ALPHABET)))

if __name__=='__main__':
    unittest.main()
