"""Exercise actual deploy shell flow with a simulated delayed reboot, without network."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

class DeployWaitTests(unittest.TestCase):
    def test_delayed_reboot_and_fresh_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('deploy', 'dist', 'mock', 'build'):
                (root / name).mkdir()
            shutil.copyfile(Path(__file__).parent / 'deploy/deploy.sh', root / 'deploy/deploy.sh')
            (root / 'deploy/deploy.env').write_text(
                'NMC_HOST=192.168.0.91\nNMC_USER=admin\nDELL_ZIP=unused.zip\n'
                'DELL_ZIP_SHA256=unused\nMAX_IMAGE_BYTES=1517029\n')
            binary = root / 'dist/test.bin'
            binary.write_bytes(b'fixture')
            (root / 'dist/.last').write_text(str(binary) + '\n')
            (root / 'dist/test.bin.sha256').write_text(hashlib.sha256(b'fixture').hexdigest() + '  test.bin\n')
            def mock(name, script):
                file = root / 'mock' / name
                file.write_text('#!/usr/bin/env python3\n' + script)
                file.chmod(0o755)
            mock('curl', """
import os, sys
from pathlib import Path
args = sys.argv[1:]
root = Path(os.environ['FIXTURE'])
url = args[-1]
if '/Forms/app_upload_1' in url:
    p = root/'uploads'
    p.write_text(str(int(p.read_text()) + 1) if p.exists() else '1')
    print('HTTP Status: 302')
    sys.exit(0)
out = Path(args[args.index('-o')+1])
if url.endswith('/app_upload.htm'):
    if '-H' not in args:
        print('401', end=''); sys.exit(0)
    if out == Path('/dev/null'):
        print('200', end=''); sys.exit(0)
    p = root/'attempt'
    n = int(p.read_text())+1 if p.exists() else 1
    p.write_text(str(n))
    out.write_text('status')
    print('200', end=''); sys.exit(0)
n = int((root/'attempt').read_text())
if n == 2 and url.endswith('/asset.js'):
    print('000', end=''); sys.exit(28)
out.write_text('new' if n >= 3 else 'old')
print('200', end='')
""")
            mock('docker', """
import os, sys
from pathlib import Path
args = sys.argv[1:]
root = Path(os.environ['FIXTURE'])
if 'plan' in args:
    print('/default.htm\\n/asset.js')
elif 'compare' in args:
    folder = root / args[-1].removeprefix('/work/')
    p = root/'compared'
    with p.open('a') as f:
        f.write(str(folder)+'\\n')
    assert (folder/'default.htm').is_file()
    assert (folder/'asset.js').is_file()
    sys.exit(0 if all((folder/x).read_text()=='new' for x in ('default.htm','asset.js')) else 1)
else:
    sys.exit(2)
""")
            mock('sleep', 'pass\n')
            env = dict(os.environ, PATH=str(root/'mock')+os.pathsep+os.environ['PATH'], FIXTURE=str(root))
            result = subprocess.run(['bash', str(root/'deploy/deploy.sh'), 'flash'],
                                    input='admin\nfixture-password\n\n', text=True,
                                    capture_output=True, env=env, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            self.assertEqual((root/'uploads').read_text(), '1')
            self.assertEqual((root/'attempt').read_text(), '3')
            compared = (root/'compared').read_text().splitlines()
            self.assertEqual(len(compared), 2)
            self.assertNotEqual(compared[0], compared[1])
            self.assertIn('capture interrupted', result.stdout)
            self.assertIn('Live UI matches', result.stdout)

if __name__ == '__main__':
    unittest.main()
