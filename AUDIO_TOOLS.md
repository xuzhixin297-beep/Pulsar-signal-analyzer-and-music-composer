# Fourier Converter and Harmonic Composer

Two local, free Python tools for exploring audio and composing with spectral stems. They use NumPy, SciPy, tkinter and the standard library. No account, network service or paid model is required. Use audio you are permitted to process.

These tools extract **harmonic spectral frequency bands**, not separate instruments, voices or independent musical sources. A fixed fundamental works best for a sustained tone. A changing melody or polyphonic mix can place several sources in the same band, or move a note outside it. The optional automatic estimate is simply the strongest spectral peak in the first ten seconds; it can choose an overtone and is not a polyphonic transcription algorithm.

## Start

For a fresh download, open PowerShell in this repository and create a local environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install numpy scipy
python '.\Fourier Converter.py'
python '.\Harmonic Composer.py'
```

Python's standard Windows installer includes tkinter. If PowerShell activation is restricted, run `.\.venv\Scripts\python.exe` directly instead of `python`. On Linux, install your distribution's tkinter package if needed. This checkout also has an existing parent environment, so local maintainers can substitute `..\.venv\Scripts\python.exe`.

Omitting positional arguments opens a tkinter GUI. `--help` describes CLI mode. On other systems use a Python environment with numpy/scipy and tkinter installed; winsound is imported only when Windows preview is requested.

## Split a WAV

Choose an input WAV, an output folder, fundamental frequency in Hz, harmonic count and band half-width in Hz. Leave fundamental blank for the limited estimate described above. Export runs on a worker thread, with result/error delivery through a queue polled by tkinter; large exports do not block the form. Wait for completion before closing the app.

```powershell
python '.\Fourier Converter.py' '.\docs\audio\pulsar-music-piece.wav' '.\my-stems' --f0 100 --count 8 --width 12 --fft-size 4096
```

All harmonic centers plus half-width must lie strictly below Nyquist (half the sample rate). FFT size controls frequency resolution: increase it when a narrow band contains no FFT bin. Overlapping triangular masks are normalized to sum to no more than one. Triangular weights attenuate off-center FFT bins, so band stems need not retain a sinusoid's complete original amplitude; the missing energy remains in the residual.

Outputs are float32 WAV files named `harmonic_001.wav`, etc., plus `residual.wav` and `manifest.json`. Float stems preserve relative levels, including peaks above 1. Do not normalize individual stems if you intend to reconstruct the original. The sum of all stems plus residual reproduces the decoded input within floating-point rounding. WAV PCM uint8 is centered at 128; int16/int32 are divided by their signed full-scale range (including 24-bit WAV decoded by SciPy as left-justified int32). Mono and stereo are supported; conversion permits up to eight channels, while the composer accepts mono/stereo.

The manifest records relative component paths, labels, sample rate, channels, frame count, fundamental and band parameters. Keep the manifest and stem files together. Existing output names are rejected by default. CLI `--overwrite` explicitly permits replacing them; the GUI asks first. The input file itself may never be a generated output target. Failed/interrupted exports can leave partial files; use a fresh folder for retries or explicitly overwrite after checking it.

## Arrange and compose

1. Load the converter manifest, choose a component and enter clip values.
2. Add clips. Select a clip to populate its editable values, then click **Update selected**. **Remove selected** deletes the clip from the arrangement.
3. Set start/duration/source offset in seconds, linear gain, semitones, pan (-1 left to +1 right), optional loop/reverse, and fade lengths in seconds. Clips may overlap.
4. Preview on Windows, or export a stereo int16 WAV. The **Stop** button stops Windows preview playback. Export and preview rendering run off the UI thread.
5. Save a JSON project to continue later. Paths to the manifest are relative to the project file; move the complete folder tree together for portability.

Semitone shifting uses anti-aliased polyphase resampling and changes playback speed and source length, like tape speed; it does **not** independently preserve tempo. Duration limits the timeline clip. A nonlooping source that finishes early leaves silence. Loop repeats the segment from source offset to source end; reverse reverses that segment first. Fades apply to the audible clip segment. Offset is measured in original source seconds. Center pan preserves stereo, and pan attenuates the opposite channel (it does not spatially relocate an existing hard-panned channel). Output sample rate can be 8000–192000 Hz. Sample rounding can move boundaries by one frame.

The renderer sums clips at their relative gains and applies **one common peak scale** only when required to prevent clipping. Quiet mixes are not boosted. The returned export report includes peak before scaling, scale, and frame count. This protects peaks, not perceived loudness. Windows preview writes a temporary WAV, using the same export behavior; it is an optional convenience rather than a waveform/timeline editor.

Render a saved project headlessly:

```powershell
python '.\Harmonic Composer.py' '.\my-song.json' '.\my-song.wav'
```

Python API:

```python
from audio_lab import convert, Clip, Project, save_project, export_mix
manifest = convert('tone.wav', 'stems', f0=220, count=6, width=12)
project = Project(str(manifest), sample_rate=44100, clips=[
    Clip(component=0, start=0, duration=2, semitones=0, fade_out=.05),
    Clip(component=1, start=1, duration=2, gain=.5, semitones=7, loop=True),
])
save_project(project, 'song.json')
print(export_mix(project, 'song.wav'))
```

## Original example and checks

The example synthesizes a three-harmonic tone, exports stems and creates a short arrangement (no downloaded source):

```powershell
python '.\examples\audio_lab_demo.py' '.\audio-lab-demo'
python -m unittest discover -s tests -p test_audio_lab.py -v
```

Tests cover harmonic isolation, sum/residual reconstruction, stereo uint8, int16/int32 scale, odd FFT size, invalid settings, collisions, resampling/pitch, duration/loop/offset/reverse/fades, overlap/peak scaling, relative-path round-trip, and reading the repository's real WAV when present.

## Practical limits

Input decoding is limited to 256 MiB, but the SciPy read happens before this decoded-size guard; do not use untrusted giant WAVs as a memory stress test. STFTs are held one channel at a time and staged to temporary disk, avoiding a full duration × channel × harmonic tensor. Each harmonic is reconstructed/exported sequentially; runtime and disk consumption grow with count. A roughly 62-second stereo recording is an intended use case. Temporary disk space for STFT data and output space for every float stem are required. The whole decoded audio, residual, current stem and one channel transform still reside in memory; this is not a streaming processor.

Stereo mix output is limited to 256 MiB (about 380 seconds at 88.2 kHz), with additional working memory needed for a source, resampling and loop indexing. Extreme clip counts and very long source tails can be expensive. Nonfinite audio/settings, empty audio, out-of-range clips, invalid source offsets and mismatched manifest component dimensions are rejected. Loading a manifest/project reads local files; inspect paths before opening material from someone else. GUI visual interaction and audio device playback require a desktop and speakers and are separate from headless numerical tests.
