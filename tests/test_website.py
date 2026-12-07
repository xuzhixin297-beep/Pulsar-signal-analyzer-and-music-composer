"""Check that published local links and downloadable archives remain usable."""
import unittest
import zipfile
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class WebsiteTests(unittest.TestCase):
    def test_local_links_exist(self):
        pages = list((ROOT / 'docs').rglob('*.html'))
        self.assertGreaterEqual(len(pages), 2)
        for page in pages:
            refs = []
            class Links(HTMLParser):
                def handle_starttag(self, tag, attrs):
                    refs.extend(value for key, value in attrs
                                if key in ('href', 'src') and value)
            Links().feed(page.read_text(encoding='utf-8'))
            for ref in refs:
                parsed = urlsplit(ref)
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                with self.subTest(page=page.name, link=ref):
                    target = page.parent / unquote(parsed.path)
                    if target.is_dir():
                        target = target / 'index.html'
                    self.assertTrue(target.is_file())

    def test_resource_manifest_integrity(self):
        root = ROOT / 'docs' / 'resources'
        manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
        for item in manifest['resources']:
            with self.subTest(resource=item['path']):
                data = (root / item['path']).read_bytes()
                self.assertEqual(len(data), item['bytes'])
                self.assertEqual(hashlib.sha256(data).hexdigest(), item['sha256'])

    def test_resource_archives(self):
        archives = list((ROOT / 'docs' / 'resources').rglob('*.zip'))
        self.assertTrue(archives)
        for archive in archives:
            with self.subTest(archive=archive.name), zipfile.ZipFile(archive) as z:
                self.assertTrue(z.namelist())
                self.assertIsNone(z.testzip())
                self.assertFalse(any('__MACOSX' in p or Path(p).name.startswith('._')
                                     for p in z.namelist()))


if __name__ == '__main__':
    unittest.main()
