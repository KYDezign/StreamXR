from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
from hashlib import sha256
import zipfile

from tools import scope_migrate as migration


class RestoreCheck(unittest.TestCase):
    def test_isolated_restore_no_overwrite_and_invalid_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp).resolve()
            example=b'example'
            key=sha256(b'd:/projects/example').hexdigest()
            digest=sha256(example).hexdigest()
            name='knowledge/figma_ref/test.md'
            with zipfile.ZipFile(d/'sources.zip','w') as stream:
                stream.writestr(name,example)
            h=sha256((d/'sources.zip').read_bytes()).hexdigest()
            (d/'sources.sha256').write_text(h)
            metadata={'project_key':key,'candidate_root':'D:/Projects/Example',
                      'status':'pending_review','active':False,
                      'files':{name:{'size':len(example),'sha256':digest}}}
            (d/'manifest.json').write_text(json.dumps(metadata))
            out=d/'copy'
            with self.assertRaises(ValueError):
                migration.restore(d,out,'0'*64)
            migration.restore(d,None,h)
            self.assertFalse(out.exists())
            with patch.object(migration,'ROOT',d):
                with self.assertRaises(ValueError):
                    migration.restore(d,out,h)
            migration.restore(d,out,h)
            restored=out/'projects'/key/'knowledge'
            self.assertEqual((restored/'objects'/digest).read_bytes(),example)
            self.assertEqual(json.loads((restored/'manifest.json').read_text('utf8'))['projectKey'],key)
            self.assertFalse(json.loads((out/'receipt.json').read_text())['active'])
            with self.assertRaises(ValueError):
                migration.restore(d,out,h)
