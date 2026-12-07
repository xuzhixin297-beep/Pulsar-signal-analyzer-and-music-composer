# Online pulsar lab

Open the existing site and choose **Open the online pulsar lab**. Direct URL:
https://www.anteimudane.com/Pulsar-signal-analyzer-and-music-composer/online/

The lab runs scientific Python through Pyodide 0.27.7 in a Web Worker. NumPy, SciPy and Matplotlib are downloaded on first use from the pinned runtime CDN. Processing files remain in the browser; no audio/profile upload service or server is involved. Internet is required for the initial runtime and source downloads. Use a current desktop Chrome, Edge, Firefox or Safari with WebAssembly and Web Audio support. Large jobs require substantial memory; begin with short clips.

## Program coverage

- `visualize_pulsar.py`: profile and Fourier visualization, downloadable PNG.
- `BestprofToWav Transformer.py` and `Second Round Trial Code.py`: selectable historical sonification mappings, WAV preview/download.
- `MP3toWAV Convertor.py`: browser audio decoding to 16-bit WAV. Supported codecs and output sample rate follow the browser decoder instead of desktop FFmpeg.
- `AudioEditor.py`, `AudioEditor Pro.py`, `AudioEditor Promax.py`: selectable editor modes, manual AM/FM/PM pulse-profile assignments, influence depths, Pro merit weighting and Promax pooled assignment, processed WAV preview/download.
- `Fourier Converter.py`: canonical harmonic-band processor, float32 stems, residual and manifest downloads.
- `Harmonic Composer.py`: canonical clip renderer with start/duration/source offset, gain, semitones, pan, loop, reverse and fades, stereo WAV and portable browser project downloads. Converter results can transfer directly to the composer.

These are browser interfaces to the processing workflows; Tkinter windows and Windows playback are replaced with web forms, native audio previews and download links. Repository tests, source fragments, resource assembly scripts and development utilities are not end-user applications. Historical malformed-profile random-data fallback is intentionally rejected with a visible error online. Browser project JSON embeds audio and differs from desktop relative-file project JSON; downloaded converter manifests/stems remain compatible with the desktop composer.

## Use

1. Choose a tool. Visualization and sonification provide bundled pulse profiles, while audio tools offer the existing music piece as a demo.
2. Select local files and parameters. For modulation, select `.bestprof` pulse profiles as sources and an audio recording as the carrier.
3. Run. First use loads Python and the scientific packages. Progress and errors appear below the form; Cancel terminates the worker and retains inputs for retry.
4. Preview the output and download the files you want. Fourier exports include a manifest and residual; keep the stems together. Save a portable browser composition project to preserve its source audio and clips.

Browser limits: 32 MiB per selected file, 64 MiB combined inputs, 128 MiB generated outputs, up to 120 seconds/6 million frames for processed audio, mono/stereo. The desktop tools support larger workloads. Harmonic decomposition is spectral band extraction, not instrument separation; pitch shifting changes playback speed. Audio quality and scientific meaning remain subject to each original algorithm's limitations.

## Maintain and verify

Canonical reusable processors live in the root `audio_lab` package and `visualize_pulsar.py`. The site needs copies under `docs/online/python` because GitHub Pages only publishes `docs`. Update them using:

```sh
python scripts/sync_online_sources.py
python scripts/sync_online_sources.py --check
python -m unittest discover -s tests -v
node --check docs/online/app.js
node --check docs/online/worker.js
```

CI checks source synchronization, Python workflows, local website links and JavaScript syntax. Serve the complete `docs` directory over HTTP for local development; opening the HTML directly with `file://` cannot run the worker correctly. No new hosting service or build step is required for GitHub Pages.
