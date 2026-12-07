"""Portable clip arrangements with deterministic stereo rendering."""
from dataclasses import dataclass, asdict, field
from pathlib import Path
import json
import math
import os
import numpy as np
from scipy import signal
from scipy.io import wavfile
from .converter import read_wav

MAX_RENDER_BYTES = 256 * 1024 * 1024


@dataclass
class Clip:
    component: int = 0
    start: float = 0
    duration: float = 1
    offset: float = 0
    gain: float = 1
    semitones: float = 0
    pan: float = 0
    loop: bool = False
    reverse: bool = False
    fade_in: float = 0
    fade_out: float = 0


@dataclass
class Project:
    manifest: str
    sample_rate: int = 44100
    clips: list = field(default_factory=list)


def load_manifest(path):
    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('components'), list) or not data['components']:
        raise ValueError('Invalid or unsupported manifest')
    if (not isinstance(data.get('sample_rate'), int) or isinstance(data.get('sample_rate'), bool)
            or data['sample_rate'] <= 0 or not isinstance(data.get('frame_count'), int)
            or data['frame_count'] <= 0 or not isinstance(data.get('channels'), int)
            or not 1 <= data['channels'] <= 8):
        raise ValueError('Invalid manifest audio dimensions')
    for item in data['components']:
        if not isinstance(item, dict):
            raise ValueError('Manifest components must be objects')
        if not isinstance(item.get('label'), str) or not isinstance(item.get('path'), str):
            raise ValueError('Each component requires a label and path')
        if Path(item['path']).is_absolute():
            raise ValueError('Manifest component paths must be relative')
        item['resolved_path'] = str((path.parent / item['path']).resolve())
    return data


def _validate_clip(clip, count):
    for key in ('start', 'duration', 'offset', 'gain', 'semitones', 'pan', 'fade_in', 'fade_out'):
        if not isinstance(getattr(clip, key), (int, float)) or not math.isfinite(getattr(clip, key)):
            raise ValueError(f'{key} must be finite')
    if not isinstance(clip.component, int) or isinstance(clip.component, bool) or not 0 <= clip.component < count:
        raise ValueError('Invalid component index')
    if clip.start < 0 or clip.duration <= 0 or clip.offset < 0 or clip.gain < 0:
        raise ValueError('Start/offset/gain must be nonnegative and duration positive')
    if not -1 <= clip.pan <= 1 or not -48 <= clip.semitones <= 48:
        raise ValueError('Pan must be -1..1; semitones must be -48..48')
    if min(clip.fade_in, clip.fade_out) < 0 or clip.fade_in + clip.fade_out > clip.duration:
        raise ValueError('Fades must be nonnegative and fit within duration')
    if not isinstance(clip.loop, bool) or not isinstance(clip.reverse, bool):
        raise ValueError('Loop/reverse must be booleans')


def render(project):
    """Return unnormalized stereo float32 mix. Pitch uses tape-speed resampling.

    Duration is a timeline limit: nonlooping sources end naturally and leave
    silence; loops repeat the source segment from offset to its end.
    """
    if not isinstance(project.sample_rate, int) or not 8000 <= project.sample_rate <= 192000:
        raise ValueError('Output sample rate must be an integer from 8000 to 192000')
    manifest = load_manifest(project.manifest)
    if not project.clips:
        raise ValueError('Add at least one clip')
    for clip in project.clips:
        _validate_clip(clip, len(manifest['components']))
    rate = project.sample_rate
    frames = int(math.ceil(max(c.start + c.duration for c in project.clips) * rate))
    if frames * 2 * 4 > MAX_RENDER_BYTES:
        raise ValueError('Mix exceeds the 256 MiB stereo render limit')
    mix = np.zeros((frames, 2), dtype=np.float32)
    for clip in project.clips:
        source_rate, source = read_wav(manifest['components'][clip.component]['resolved_path'])
        if source_rate != manifest['sample_rate'] or len(source) != manifest['frame_count'] or source.shape[1] != manifest.get('channels'):
            raise ValueError('Component dimensions do not match the manifest')
        if source.shape[1] not in (1, 2):
            raise ValueError('Composer supports mono or stereo components')
        offset = int(round(clip.offset * source_rate))
        if offset >= len(source):
            raise ValueError('Source offset must be before source end')
        source = source[offset:]
        if clip.reverse:
            source = source[::-1]
        # Rational polyphase resampling provides anti-aliasing for pitch/rate changes.
        from fractions import Fraction
        ratio = Fraction(rate / (source_rate * 2 ** (clip.semitones / 12))).limit_denominator(1000)
        source = signal.resample_poly(source, ratio.numerator, ratio.denominator, axis=0)
        size = max(1, int(round(clip.duration * rate)))
        if clip.loop:
            indices = np.arange(size) % len(source)
            part = source[indices].copy()
        else:
            part = source[:size].copy()
        if part.shape[1] == 1:
            part = np.repeat(part, 2, axis=1)
        # Balance pan preserves stereo at center and attenuates the opposite side.
        part[:, 0] *= clip.gain * min(1, 1-clip.pan)
        part[:, 1] *= clip.gain * min(1, 1+clip.pan)
        for seconds, reverse in ((clip.fade_in, False), (clip.fade_out, True)):
            n = min(len(part), int(round(seconds * rate)))
            if n:
                ramp = np.linspace(0, 1, n, dtype=np.float32)
                if reverse:
                    part[-n:] *= ramp[::-1, None]
                else:
                    part[:n] *= ramp[:, None]
        begin = int(round(clip.start * rate))
        length = min(len(part), len(mix)-begin)
        mix[begin:begin+length] += part[:length]
    if not np.isfinite(mix).all():
        raise ValueError('Mix overflow: reduce gains')
    return mix


def export_mix(project, path):
    target = Path(path).resolve()
    manifest = load_manifest(project.manifest)
    protected = [Path(project.manifest).resolve()] + [Path(c['resolved_path']) for c in manifest['components']]
    if target in protected:
        raise ValueError('Mix output must not overwrite the manifest or source components')
    mix = render(project)
    peak = float(np.max(np.abs(mix)))
    scale = 0.999 / peak if peak > 0.999 else 1.0
    wavfile.write(str(path), project.sample_rate, np.round(np.clip(mix * scale, -1, 1) * 32767).astype(np.int16))
    return {'peak_before_scaling': peak, 'scale': scale, 'frames': len(mix)}


def save_project(project, path):
    path = Path(path).resolve()
    manifest = load_manifest(project.manifest)
    if path == Path(project.manifest).resolve() or any(path == Path(c['resolved_path']) for c in manifest['components']):
        raise ValueError('Project output must not overwrite the manifest or source components')
    data = {'version': 1, 'manifest': os.path.relpath(Path(project.manifest).resolve(), path.parent),
            'sample_rate': project.sample_rate, 'clips': [asdict(c) for c in project.clips]}
    path.write_text(json.dumps(data, indent=2), encoding='utf-8')


def load_project(path):
    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding='utf-8'))
    if (not isinstance(data, dict) or data.get('version') != 1
            or not isinstance(data.get('manifest'), str) or Path(data['manifest']).is_absolute()
            or not isinstance(data.get('clips'), list) or 'sample_rate' not in data):
        raise ValueError('Invalid project version or nonrelative manifest path')
    try:
        clips = [Clip(**c) for c in data['clips']]
    except TypeError as exc:
        raise ValueError('Invalid project clip fields') from exc
    project = Project(str((path.parent / data['manifest']).resolve()), data['sample_rate'], clips)
    manifest = load_manifest(project.manifest)
    for clip in project.clips:
        _validate_clip(clip, len(manifest['components']))
    if not isinstance(project.sample_rate, int) or not 8000 <= project.sample_rate <= 192000:
        raise ValueError('Invalid project sample rate')
    return project


def preview(project):
    """Windows-only asynchronous playback; import remains safe on other systems."""
    try:
        import winsound
    except ImportError as exc:
        raise RuntimeError('Preview is available only on Windows; export a WAV to listen elsewhere') from exc
    import tempfile
    path = Path(tempfile.gettempdir()) / 'audio_lab_preview.wav'
    export_mix(project, path)
    winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
