"""Software regression tests for Figshare metadata and checksum enforcement."""
import hashlib, pathlib, tempfile, unittest
from unittest.mock import patch
import extension_2025 as x

class FigshareDownload(unittest.TestCase):
 def run_case(self, fields, *, invalid_bytes=False):
  with tempfile.TemporaryDirectory() as t:
   raw=pathlib.Path(t)
   content=b'software-only fixture\n'
   md5=hashlib.md5(content).hexdigest()
   target=raw/'eaglei_outages_2025.csv'
   target.write_bytes(b'bad' if invalid_bytes else content)
   f={'name':target.name,'computed_md5':md5,**fields}
   x.dump(raw/'figshare_24237376_v4.json',{'files':[f]})
   with patch.object(x,'RAW',raw),patch.object(x.d,'fetch',return_value={'metadata':True}),patch.object(x,'source_path',return_value=(target,{'file':True})) as get:
    manifest=[]
    result=x.later_outage(2025,manifest)
    self.assertEqual(result,target)
    self.assertEqual(get.call_args.args[0]['url'],fields.get('download_url') or fields.get('downloadUrl'))
    self.assertEqual(get.call_args.args[0]['publisher_md5'],md5)
    self.assertEqual(len(manifest),2)
 def test_official_snake_case(self):
  self.run_case({'download_url':'https://ndownloader.figshare.com/files/123'})
 def test_legacy_camel_case(self):
  self.run_case({'downloadUrl':'https://ndownloader.figshare.com/files/123'})
 def test_missing_url_fails_explicitly(self):
  with self.assertRaisesRegex(RuntimeError,'download URL'):
   self.run_case({})
 def test_invalid_url_fails_explicitly(self):
  with self.assertRaisesRegex(RuntimeError,'download URL'):
   self.run_case({'download_url':'http://example.invalid/file'})
 def test_checksum_mismatch_fails(self):
  with self.assertRaisesRegex(RuntimeError,'MD5 mismatch'):
   self.run_case({'download_url':'https://ndownloader.figshare.com/files/123'},invalid_bytes=True)
