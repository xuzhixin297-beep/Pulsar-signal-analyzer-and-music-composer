"""WAV harmonic *spectral bands*, not instrument source separation."""
import json
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy import signal

MAX_AUDIO_BYTES = 256 * 1024 * 1024


def read_wav(path):
    """Return (rate, frames x channels float32); integer PCM uses its full scale."""
    rate, raw = wavfile.read(str(path), mmap=False)
    if raw.ndim not in (1, 2) or not raw.size or rate <= 0:
        raise ValueError('WAV must contain nonempty mono or multichannel audio')
    if raw.nbytes > MAX_AUDIO_BYTES:
        raise ValueError('Audio exceeds the 256 MiB decoded input limit')
    if raw.dtype == np.uint8:
        audio = (raw.astype(np.float32) - 128) / 128
    elif raw.dtype in (np.dtype('int16'), np.dtype('int32')):
        audio = raw.astype(np.float32) / float(2 ** (raw.dtype.itemsize * 8 - 1))
    elif np.issubdtype(raw.dtype, np.floating):
        audio = raw.astype(np.float32)
    else:
        raise ValueError('Supported WAV encodings: uint8, int16, int32 and float')
    if not np.isfinite(audio).all():
        raise ValueError('Audio contains nonfinite samples')
    return int(rate), audio.reshape(len(audio), -1)


def estimate_fundamental(audio, rate):
    """Dominant spectral peak in first 10 seconds; only a monophonic starting guess."""
    x = np.asarray(audio)
    if x.size == 0 or rate <= 0 or not np.isfinite(x).all():
        raise ValueError('Invalid audio or sample rate')
    if x.ndim == 2:
        x = x.mean(axis=1)
    x = x[:int(rate * 10)]
    if len(x) < 4 or np.max(np.abs(x)) == 0:
        raise ValueError('Cannot estimate a fundamental from silence or very short audio')
    spectrum = np.abs(np.fft.rfft((x - x.mean()) * np.hanning(len(x))))
    spectrum[0] = 0
    return float(np.fft.rfftfreq(len(x), 1 / rate)[np.argmax(spectrum)])


def convert(input_path, output_dir, f0=None, count=8, width=10.0, n_fft=4096, overwrite=False):
    """Export float32 harmonic stems plus residual and return manifest path.

    At most one channel's STFT and one stem are live at once. Overlapping
    triangular masks are normalized so their sum never exceeds one.
    """
    if isinstance(count, bool) or int(count) != count or not 1 <= count <= 128:
        raise ValueError('Harmonic count must be an integer from 1 to 128')
    if isinstance(n_fft, bool) or int(n_fft) != n_fft or not 32 <= n_fft <= 65536:
        raise ValueError('FFT size must be an integer from 32 to 65536')
    if not np.isfinite(width) or width <= 0:
        raise ValueError('Band half-width must be positive and finite')
    rate, audio = read_wav(input_path)
    estimated = f0 is None
    f0 = estimate_fundamental(audio, rate) if estimated else float(f0)
    if not np.isfinite(f0) or f0 <= 0 or count * f0 + width >= rate / 2:
        raise ValueError('All harmonic centers plus band half-width must be below Nyquist')
    count, n_fft = int(count), int(n_fft)
    if audio.shape[1] > 8:
        raise ValueError('Converter supports at most eight channels')
    # Short files still use a consistent window and exact output frame count.
    window = min(n_fft, len(audio))
    if window < 2:
        raise ValueError('At least two frames are required')
    hop = max(1, window // 4)
    frequencies = np.fft.rfftfreq(window, 1 / rate)
    weights = np.maximum(0, 1 - np.abs(frequencies[None, :] - f0 * np.arange(1, count + 1)[:, None]) / width)
    weights /= np.maximum(1, weights.sum(axis=0))
    if np.any(weights.max(axis=1) == 0):
        raise ValueError('A band contains no FFT bins; increase width or FFT size')
    output = Path(output_dir)
    targets = [output / f'harmonic_{i:03d}.wav' for i in range(1, count+1)] + [output / 'residual.wav', output / 'manifest.json']
    if any(p.resolve() == Path(input_path).resolve() for p in targets):
        raise ValueError('Output would overwrite the input WAV; choose another folder')
    if not overwrite and any(p.exists() for p in targets):
        raise ValueError('Output files already exist; choose another folder or explicitly enable overwrite')
    output.mkdir(parents=True, exist_ok=True)
    # Store channel STFTs on disk, avoiding a duration * channels * harmonics tensor.
    import tempfile
    residual = audio.copy()
    components = []
    with tempfile.TemporaryDirectory(prefix='audio-lab-') as tmp:
        for channel in range(audio.shape[1]):
            _, _, z = signal.stft(audio[:, channel], rate, nperseg=window, nfft=window,
                                   noverlap=window-hop, boundary='zeros', padded=True)
            np.save(Path(tmp) / f'{channel}.npy', z)
            del z
        for harmonic, mask in enumerate(weights, 1):
            stem = np.empty_like(audio)
            for channel in range(audio.shape[1]):
                z = np.load(Path(tmp) / f'{channel}.npy', mmap_mode='r')
                _, samples = signal.istft(z * mask[:, None], rate, nperseg=window, nfft=window,
                                         noverlap=window-hop, boundary=True)
                stem[:, channel] = samples[:len(audio)]
                del z
            residual -= stem
            name = f'harmonic_{harmonic:03d}.wav'
            wavfile.write(str(output / name), rate, stem)
            components.append({'label': f'Harmonic {harmonic} ({harmonic*f0:g} Hz)',
                               'path': name, 'fundamental_hz': f0,
                               'center_hz': harmonic*f0})
    wavfile.write(str(output / 'residual.wav'), rate, residual)
    components.append({'label': 'Residual', 'path': 'residual.wav', 'fundamental_hz': None})
    manifest = {'version': 1, 'method': 'STFT triangular harmonic spectral bands',
                'sample_rate': rate, 'frame_count': len(audio), 'channels': audio.shape[1],
                'fundamentals_hz': [f0], 'estimated_fundamental': estimated,
                'band_half_width_hz': width, 'fft_size': window, 'components': components}
    path = output / 'manifest.json'
    path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return path
