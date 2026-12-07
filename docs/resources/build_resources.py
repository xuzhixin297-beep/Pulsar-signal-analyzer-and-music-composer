"""Assemble byte-preserved public resources from the local research sources.
Run only on the original author's Windows machine. No scientific data is regenerated.
"""
from pathlib import Path
import hashlib, html, json, zipfile
from urllib.parse import quote, unquote
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parent
DESKTOP = Path.home() / 'Desktop'
WORKSPACE = ROOT.parents[2]
records = []
seen = {}
def portable(source):
    return source.replace(str(DESKTOP), 'Desktop').replace(str(WORKSPACE), 'workspace').replace('\\', '/')
def add(data, category, name, source):
    source = portable(source)
    digest = hashlib.sha256(data).hexdigest()
    key = (category, digest, Path(name).suffix.lower())
    if key in seen:
        seen[key]['sources'].append(source)
        return
    dest = ROOT / category / name
    if dest.exists() and dest.read_bytes() != data:
        dest = dest.with_name(dest.stem + '-' + digest[:10] + dest.suffix)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    entry = {'path': dest.relative_to(ROOT).as_posix(), 'bytes': len(data), 'sha256': digest, 'sources': [source]}
    seen[key] = entry
    records.append(entry)

def original(path, category):
    add(path.read_bytes(), category, path.name, str(path))

for folder in [DESKTOP/'import.test', DESKTOP/'CS + Astrophysics Pulsar Signal Music'/'test']:
    for path in sorted(folder.iterdir()):
        if path.is_file() and not path.name.startswith('._'):
            if '.bestprof' in path.name:
                original(path, 'profiles')
            elif path.suffix.lower() in ('.png', '.jpg', '.jpeg'):
                original(path, 'images/observations')
for path in sorted((WORKSPACE/'Generated Diagram').glob('*.png')):
    original(path, 'images/analysis')
for path in sorted((DESKTOP/'GCs').rglob('*')):
    if path.is_file() and path.suffix.lower() in ('.png', '.jpg', '.jpeg', '.ps') and not path.name.startswith('._'):
        original(path, 'images/catalog')
archive_audit = []
for path in [DESKTOP/'tune.zip', DESKTOP/'Generated Diagram.zip', DESKTOP/'Pulsar Audio.zip', DESKTOP/'GCs'/'M15J'/'M15J+(2).zip']:
    with zipfile.ZipFile(path) as archive:
        archive_audit.append({'archive': portable(str(path)), 'entries': len(archive.infolist()), 'python_entries': [i.filename for i in archive.infolist() if i.filename.endswith('.py')], 'profile_entries': sum('.bestprof' in i.filename and not any(p.startswith('._') or p == '__MACOSX' for p in Path(i.filename).parts) for i in archive.infolist())})
        for info in archive.infolist():
            if info.is_dir() or any(p.startswith('._') or p == '__MACOSX' for p in Path(info.filename).parts):
                continue
            name = Path(info.filename).name
            if '.bestprof' in name:
                add(archive.read(info), 'profiles', name, str(path) + '::' + info.filename)
            elif path.name == 'Generated Diagram.zip' and name.endswith('.png'):
                add(archive.read(info), 'images/analysis', name, str(path) + '::' + info.filename)
            elif path.name == 'M15J+(2).zip' and Path(name).suffix.lower() in ('.png', '.jpg', '.jpeg', '.ps'):
                add(archive.read(info), 'images/catalog', name, str(path) + '::' + info.filename)
original(DESKTOP/'gemini-code-1788260289651.py', 'source-fragments')
counts = {cat: sum(r['path'].startswith(cat+'/') for r in records) for cat in ['profiles','images/analysis','images/observations','images/catalog','source-fragments']}
manifest = {'preservation': 'Original file bytes and original filename extensions preserved. Equal bytes deduplicated within category and extension; all occurrences retained as provenance. Different extensions retained even when byte-identical. AppleDouble metadata excluded.', 'counts': counts, 'original_visualizer': 'Not recovered in bounded Desktop/workspace search. Pynote 01-04 are beginner notes; 05 is empty. Desktop gemini-code is a parser fragment, not a visualizer. No plotting dependencies can be established from recovered original code.', 'archive_audit': archive_audit, 'resources': records}
(ROOT/'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
for filename, prefixes in [('original-profiles.zip', ['profiles/']), ('original-images.zip', ['images/']), ('all-original-resources.zip', ['profiles/','images/','source-fragments/'])]:
    with zipfile.ZipFile(ROOT/filename, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.write(ROOT/'manifest.json', 'manifest.json')
        for r in records:
            if any(r['path'].startswith(p) for p in prefixes):
                archive.write(ROOT/r['path'], r['path'])

def link(path, label, download=False):
    return '<a href="resources/'+quote(path, safe='/')+'"'+(' download' if download else '')+'>'+html.escape(label)+'</a>'
parts = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Pulsar original resources</title><style>body{font:16px/1.6 system-ui,sans-serif;max-width:1100px;margin:auto;padding:24px;color:#172638;background:#f6f8fc}a{color:#064da1;overflow-wrap:anywhere}a:focus-visible{outline:3px solid #ad4400;outline-offset:3px}h1,h2{line-height:1.2}nav,section{margin:24px 0;padding:20px;background:white;border:1px solid #d7dfeb;border-radius:10px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:20px}figure{margin:0}img{width:100%;height:auto;background:#fff}figcaption{font-size:14px}li{margin:8px 0}</style><body><header><a href="index.html">Back to the pulsar audio lab</a><h1>Original pulsar resources</h1><p>Download the preserved PRESTO profiles and research images. Original filenames, extensions and bytes are retained; macOS AppleDouble metadata is excluded.</p></header><nav aria-label="Downloads"><h2>Downloads</h2><ul>']
for name in ['original-profiles.zip','original-images.zip','all-original-resources.zip','manifest.json']:
    parts.append('<li>'+link(name,name,True)+'</li>')
parts.append('</ul></nav><section><h2>Provenance and code status</h2><p>'+html.escape(manifest['original_visualizer'])+'</p><p>Sources: Desktop import.test; Desktop CS + Astrophysics Pulsar Signal Music/test; Desktop tune.zip; workspace Generated Diagram; Desktop Generated Diagram.zip; Desktop GCs and its M15J archive. The manifest records every copied file, source location, byte count and SHA-256.</p><p>Equal content is deduplicated within each category and filename extension; original .bestprof.txt files are retained alongside .bestprof originals. Additional occurrences are recorded in the manifest. No source files were modified.</p><p>A <a href="https://github.com/xuzhixin297-beep/Pulsar-signal-analyzer-and-music-composer/blob/main/visualize_pulsar.py">new reproducible visualization tool</a> and <a href="https://github.com/xuzhixin297-beep/Pulsar-signal-analyzer-and-music-composer/blob/main/VISUALIZATION.md">usage guide</a> are available in the repository. This new tool uses NumPy and Matplotlib; it is not the recovered original figure generator.</p><p>Related parser fragment: '+link('source-fragments/gemini-code-1788260289651.py','download original fragment',True)+'. This fragment references NumPy (np) and re without importing them and is not a standalone plotting program.</p></section>')
for category, title in [('profiles','Original profiles'),('images/analysis','Generated analysis images'),('images/observations','Original demonstration observation images'),('images/catalog','Original globular-cluster catalog images and PostScript')]:
    items = [r for r in records if r['path'].startswith(category+'/')]
    parts.append('<section><h2>'+title+' ('+str(len(items))+')</h2>')
    if category == 'profiles':
        parts.append('<ul>')
        for r in items:
            parts.append('<li>'+link(r['path'],Path(r['path']).name,True)+' — '+str(r['bytes'])+' bytes</li>')
        parts.append('</ul>')
    else:
        parts.append('<div class="grid">')
        for r in items:
            name = Path(r['path']).name
            parts.append('<figure>')
            if not name.endswith('.ps'):
                parts.append('<a href="resources/'+quote(r['path'],safe='/')+'"><img loading="lazy" src="resources/'+quote(r['path'],safe='/')+'" alt="'+html.escape(name,quote=True)+'"></a>')
            parts.append('<figcaption>'+link(r['path'],name,True)+'</figcaption></figure>')
        parts.append('</div>')
    parts.append('</section>')
parts.append('<footer><p>These are archived research artifacts. Publication provenance is limited to the supplied local files; no new scientific validation is claimed.</p></footer></body></html>')
page = ROOT.parent/'resources.html'
page.write_text('\n'.join(parts)+'\n',encoding='utf-8')
# Verify every raw artifact and ZIP entry against the source-derived manifest.
for r in records:
    assert hashlib.sha256((ROOT/r['path']).read_bytes()).hexdigest() == r['sha256']
for filename in ['original-profiles.zip','original-images.zip','all-original-resources.zip']:
    with zipfile.ZipFile(ROOT/filename) as archive:
        assert archive.testzip() is None
        for r in records:
            if r['path'] in archive.namelist():
                assert hashlib.sha256(archive.read(r['path'])).hexdigest() == r['sha256']
class Links(HTMLParser):
    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ('href','src') and value and not value.startswith(('https:', 'http:', '#')):
                assert (page.parent/unquote(value)).is_file(), value
Links().feed(page.read_text(encoding='utf-8'))
print(json.dumps({'counts': counts, 'total_preserved_files': len(records), 'source_occurrences': sum(len(r['sources']) for r in records), 'checks': 'all artifact hashes, zip CRC/content hashes and local HTML links passed', 'archives': archive_audit}, indent=2))
