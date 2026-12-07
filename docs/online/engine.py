"""Browser/Pyodide entry point: process(request_json: str) -> str.

Request: {operation, files:[{name,data_base64}], params:{...}}. Names are
unique relative POSIX paths. Response: {ok,files:[{name,mime,data_base64}],
summary,error?}. All processing is local; each request's temporary files vanish.
Canonical audio_lab and visualize_pulsar must be importable in the virtual FS.
Operations/params:
 visualize: profile?; sonify: profile?, mode=second_round|legacy,
 duration=4, sample_rate=48000; convert_audio: audio?, sample_rate?;
 modulate: audio?, mode=editor|pro|promax, assignments={AM:name,FM:name,PM:name},
 pool=[name], depths={AM:1,FM:1,PM:1}, optimize=false (Pro), true (Promax);
 fourier: audio?, f0?, count=8, width=10, n_fft=4096;
 compose: manifest=manifest.json, project? (object or uploaded JSON filename),
 clips=[audio_lab.composer.Clip fields], sample_rate=44100.
Browser decodes compressed audio into WAV before convert_audio/modulate/fourier.
"""
import base64
import json
import math
from pathlib import Path, PurePosixPath
import re
import tempfile

import numpy as np
from scipy.io import wavfile
from scipy.interpolate import interp1d
from scipy.signal import resample_poly

MAX_INPUT = 64 * 1024 * 1024
MAX_OUTPUT = 128 * 1024 * 1024
MAX_DURATION = 120
MAX_FRAMES = 6_000_000


def _number(value, low, high, label, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high or (integer and int(value) != value):
        raise ValueError(f'{label} must be {low}..{high}' + (' (integer)' if integer else ''))
    return int(value) if integer else float(value)


def _safe_name(name):
    if not isinstance(name, str) or not name or len(name) > 240 or '\\' in name or ':' in name or '\x00' in name:
        raise ValueError('Invalid file name')
    p = PurePosixPath(name)
    if p.is_absolute() or any(part in ('..', '.') for part in name.split('/')) or '' in name.split('/'):
        raise ValueError('File paths must be safe relative POSIX paths')
    return name


def _audio(path):
    from audio_lab.converter import read_wav
    rate, audio = read_wav(path)
    _number(rate, 8000, 192000, 'Sample rate', True)
    if len(audio) > MAX_FRAMES or len(audio) / rate > MAX_DURATION or audio.shape[1] > 2:
        raise ValueError('Browser audio limit: 120 seconds, 6 million frames, mono/stereo')
    return rate, audio


def _profile(path, editor=False, legacy=False):
    # These parsers intentionally preserve the historical scripts' differing semantics.
    values, period = [], None
    for line in path.read_text(encoding='latin-1').splitlines():
        if (editor or period is None) and any(k in line for k in ('P_topo', 'P_bary', 'Period', 'Best-fit')):
            match = re.search(r'=\s*([\d.]+)' if legacy else r'=\s*([-+]?[\d.]+(?:[eE][-+]?\d+)?)', line)
            if match:
                period = float(match.group(1))
                lower = line.lower()
                if ('ms' in lower if legacy else '(ms)' in lower or ' ms' in lower):
                    period /= 1000
                elif not legacy and ('(us)' in lower or ' us' in lower):
                    period /= 1e6
        stripped = line.strip()
        if editor:
            if not stripped or any(k in stripped for k in ('com.apple', 'ATTR')) or stripped.startswith(('#', '*')):
                continue
            for part in stripped.split():
                try:
                    val = float(part)
                    if 0 < val < 1e12:
                        values.append(val)
                except ValueError:
                    pass
        elif not line.startswith('#'):
            parts = stripped.split()
            if len(parts) >= 2:
                try:
                    values.append(float(parts[1]))
                except ValueError:
                    pass
    if len(values) < 2 or not np.isfinite(values).all():
        # Desktop editors silently invent random data here; reject invalid scientific input.
        raise ValueError('At least two finite profile bins are required')
    if len(values) > 1_000_000:
        raise ValueError('Profile exceeds one million bins')
    return np.asarray(values), period if period and math.isfinite(period) and period > 0 else .1


def _pcm(path, rate, audio):
    wavfile.write(str(path), rate, (np.clip(audio, -1, 1) * 32767).astype(np.int16))


def _merit(audio):
    mono = audio.mean(axis=1) if audio.ndim == 2 else audio.astype(np.float32)
    rms = np.array([np.sqrt(np.mean(mono[i:i+512] ** 2)) for i in range(0, len(mono)-512, 512)])
    # Short browser previews have no desktop RMS windows: use their whole signal.
    if not len(rms):
        rms = np.array([np.sqrt(np.mean(mono ** 2))])
    a = np.std(rms) / (np.mean(rms) + 1e-6)
    f = np.mean(np.abs(np.diff(mono))) / (np.max(np.abs(mono)) + 1e-6) if len(mono) > 1 else 0
    p = np.max(np.abs(mono)) / (np.sqrt(np.mean(mono ** 2)) + 1e-6)
    total = a + f + p + 1e-6
    return {k: round(float(np.clip(v / total * 3, .1, 1.9)), 1) for k, v in zip(('AM', 'FM', 'PM'), (a, f, p))}


def _run(op, paths, p, out):
    def select(key, suffix):
        name = p.get(key)
        if name is None:
            name = next((n for n in paths if n.lower().endswith(suffix)), None)
        if name not in paths:
            raise ValueError(f'Upload a valid {key} file')
        return paths[name]

    if op == 'visualize':
        from visualize_pulsar import plot_profile, read_profile
        source = select('profile', ('.bestprof', '.txt'))
        profile, period = read_profile(source)
        if len(profile) > 1_000_000:
            raise ValueError('Profile exceeds one million bins')
        plot_profile(source, out / (source.name + '_analysis.png'))
        return {'bins': len(profile), 'period_seconds': period}
    if op == 'sonify':
        source = select('profile', ('.bestprof', '.txt'))
        mode = p.get('mode', 'second_round')
        if mode not in ('legacy', 'second_round'):
            raise ValueError('Sonify mode must be legacy or second_round')
        rate = _number(p.get('sample_rate', 48000), 8000, 192000, 'Sample rate', True)
        duration = _number(p.get('duration', 4), .001, MAX_DURATION, 'Duration')
        frames = int(rate * duration)
        if frames > MAX_FRAMES:
            raise ValueError('Render exceeds six million frames')
        profile, period = _profile(source, legacy=mode == 'legacy')
        lo, hi = profile.min(), profile.max()
        shape = ((profile-lo)/(hi-lo) if hi > lo else np.ones_like(profile)) * 2-1
        x = np.linspace(0, 1, len(shape), endpoint=False)
        if mode == 'second_round':
            x, shape = np.append(x, 1), np.append(shape, shape[0])
        phase = (np.linspace(0, duration, frames, endpoint=False) / period) % 1
        result = interp1d(x, shape, fill_value='extrapolate')(phase)
        # Legacy extrapolation/int16 conversion intentionally matches source wraparound.
        wavfile.write(str(out / (source.stem + '_4s.wav')), rate, (result * 32767).astype(np.int16))
        return {'sample_rate': rate, 'frames': frames, 'period_seconds': period, 'mode': mode}
    if op in ('convert_audio', 'modulate', 'fourier'):
        source = select('audio', ('.wav',))
        rate, audio = _audio(source)
    if op == 'convert_audio':
        target = _number(p.get('sample_rate', rate), 8000, 192000, 'Sample rate', True)
        if math.ceil(len(audio) * target / rate) > MAX_FRAMES:
            raise ValueError('Resampled audio exceeds six million frames')
        destination = out / (source.stem + '_converted.wav')
        if target == rate:
            destination.write_bytes(source.read_bytes())
        else:
            divisor = math.gcd(target, rate)
            _pcm(destination, target, resample_poly(audio, target//divisor, rate//divisor, axis=0))
        return {'sample_rate': target, 'duration': len(audio)/rate, 'browser_decoded': True}
    if op == 'modulate':
        mode = p.get('mode', 'editor')
        if mode not in ('editor', 'pro', 'promax'):
            raise ValueError('Modulate mode must be editor, pro or promax')
        assignments = dict(p.get('assignments', {}))
        if any(k not in ('AM', 'FM', 'PM') for k in assignments):
            raise ValueError('Assignments support AM, FM and PM')
        if mode == 'promax':
            pool = p.get('pool') or [n for n in paths if n.lower().endswith(('.bestprof', '.txt'))]
            if not isinstance(pool, list) or not pool:
                raise ValueError('Promax requires a bestprof pool')
            assignments = {k: pool[i % len(pool)] for i, k in enumerate(('AM', 'FM', 'PM'))}
        if not assignments or any(v not in paths for v in assignments.values()):
            raise ValueError('Assign at least one uploaded profile')
        depths = {k: _number(p.get('depths', {}).get(k, 1), 0, 2, k + ' depth') for k in ('AM', 'FM', 'PM')}
        if mode == 'promax' or (mode == 'pro' and p.get('optimize', False)):
            # Preserve desktop merit metrics computed on the source PCM values.
            _, raw = wavfile.read(str(source))
            depths = _merit(raw)
        peak = np.max(np.abs(audio))
        normalized = audio / (peak if peak > 0 else 1)
        t = np.linspace(0, len(audio)/rate, len(audio), endpoint=False)
        mods = {}
        for key, name in assignments.items():
            profile, period = _profile(paths[name], editor=True)
            lo, hi = profile.min(), profile.max()
            base = ((profile-lo)/(hi-lo) if hi > lo else np.zeros_like(profile)) * depths[key]
            x = np.append(np.linspace(0, 1, len(profile), endpoint=False), 1)
            mods[key] = interp1d(x, np.append(base, base[0]))((t/period) % 1)
        result = normalized.copy()
        if 'AM' in mods:
            result *= mods['AM'][:, None]
        shift = np.zeros_like(t)
        if 'FM' in mods:
            shift += np.cumsum(mods['FM']-mods['FM'].mean()) / rate * .005 * 50
        if 'PM' in mods:
            shift += mods['PM'] * .005
        if 'FM' in mods or 'PM' in mods:
            for ch in range(result.shape[1]):
                result[:, ch] = interp1d(t, result[:, ch], bounds_error=False, fill_value=0)(t+shift)
        tag = 'AutonomousMerit' if mode == 'promax' else ('MeritFit_' if mode == 'pro' else 'Processed_') + '_'.join(assignments)
        _pcm(out / (source.stem + '_' + tag + '.wav'), rate, result)
        return {'sample_rate': rate, 'frames': len(result), 'mode': mode, 'assignments': assignments, 'depths': depths}
    if op == 'fourier':
        from audio_lab.converter import convert
        count = _number(p.get('count', 8), 1, 128, 'Harmonic count', True)
        if (count+1) * audio.nbytes > MAX_OUTPUT-65536:
            raise ValueError('Harmonic exports exceed 128 MiB')
        convert(source, out, f0=p.get('f0'), count=count, width=p.get('width', 10), n_fft=p.get('n_fft', 4096))
        return json.loads((out/'manifest.json').read_text())
    if op == 'compose':
        from audio_lab.composer import Clip, Project, export_mix
        manifest_name = p.get('manifest', 'manifest.json')
        project = p.get('project', {})
        if isinstance(project, str):
            if project not in paths:
                raise ValueError('Project file is missing')
            project_path = paths[project]
            project = json.loads(project_path.read_text())
            manifest_name = _safe_name(str(PurePosixPath(p['project']).parent / project.get('manifest', manifest_name)))
            project = dict(project, manifest=manifest_name)
        if not isinstance(project, dict):
            raise ValueError('Project must be an object or uploaded filename')
        manifest_name = project.get('manifest', manifest_name)
        if manifest_name not in paths:
            raise ValueError('Upload the manifest and all referenced stems')
        manifest_path = paths[manifest_name]
        manifest = json.loads(manifest_path.read_text())
        for component in manifest.get('components', []):
            component_name = _safe_name(str(PurePosixPath(manifest_name).parent / _safe_name(component.get('path'))))
            if component_name not in paths:
                raise ValueError('Missing manifest component: ' + component_name)
            _audio(paths[component_name])
        clips = project.get('clips', p.get('clips', []))
        if not isinstance(clips, list) or not 1 <= len(clips) <= 256:
            raise ValueError('Provide 1..256 clips')
        rate = _number(project.get('sample_rate', p.get('sample_rate', 44100)), 8000, 192000, 'Sample rate', True)
        for clip in clips:
            start = _number(clip.get('start', 0), 0, MAX_DURATION, 'Clip start')
            duration = _number(clip.get('duration', 1), .001, MAX_DURATION, 'Clip duration')
            if start+duration > MAX_DURATION or math.ceil((start+duration)*rate) > MAX_FRAMES:
                raise ValueError('Composition exceeds browser duration/frame limit')
        arrangement = Project(str(manifest_path), rate, [Clip(**c) for c in clips])
        summary = export_mix(arrangement, out/'composition.wav')
        # Keep project portable with the uploaded manifest name rather than temp paths.
        data = {'version': 1, 'manifest': manifest_name, 'sample_rate': rate, 'clips': clips}
        (out/'project.json').write_text(json.dumps(data, indent=2))
        return summary
    raise ValueError('Unknown operation: ' + str(op))


def process(request_json: str) -> str:
    """Return structured errors (including validation errors), never UI calls."""
    try:
        if not isinstance(request_json, str) or len(request_json) > MAX_INPUT * 4 // 3 + 2_000_000:
            raise ValueError('Request exceeds the 64 MiB input limit')
        request = json.loads(request_json)
        if not isinstance(request, dict) or not isinstance(request.get('params', {}), dict):
            raise ValueError('Request and params must be objects')
        files = request.get('files', [])
        if not isinstance(files, list) or not 1 <= len(files) <= 128:
            raise ValueError('Upload 1..128 files')
        with tempfile.TemporaryDirectory(prefix='pulsar-online-') as directory:
            root = Path(directory)
            incoming, outgoing = root/'input', root/'output'
            outgoing.mkdir()
            paths, total = {}, 0
            for item in files:
                name = _safe_name(item['name'])
                if name in paths:
                    raise ValueError('Duplicate file name: ' + name)
                encoded = item['data_base64']
                if not isinstance(encoded, str) or len(encoded) > MAX_INPUT * 4 // 3 + 4:
                    raise ValueError('Input exceeds 64 MiB')
                data = base64.b64decode(encoded, validate=True)
                total += len(data)
                if total > MAX_INPUT:
                    raise ValueError('Combined inputs exceed 64 MiB')
                destination = incoming/name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
                paths[name] = destination
            summary = _run(request.get('operation'), paths, request.get('params', {}), outgoing)
            results, total = [], 0
            for path in sorted(outgoing.rglob('*')):
                if path.is_file():
                    total += path.stat().st_size
                    if total > MAX_OUTPUT:
                        raise ValueError('Combined outputs exceed 128 MiB')
                    mime = {'.wav': 'audio/wav', '.png': 'image/png', '.json': 'application/json'}.get(path.suffix, 'application/octet-stream')
                    results.append({'name': path.relative_to(outgoing).as_posix(), 'mime': mime, 'data_base64': base64.b64encode(path.read_bytes()).decode('ascii')})
            return json.dumps({'ok': True, 'files': results, 'summary': summary}, allow_nan=False)
    except Exception as exc:
        return json.dumps({'ok': False, 'files': [], 'summary': {}, 'error': str(exc) or type(exc).__name__})
