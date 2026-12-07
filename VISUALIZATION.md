# Pulse profile visualizations

The original analysis PNGs are preserved in the website resource library, alongside source diagnostic images and original profile files. The historical plotting source could not be located in the project folder, relevant Desktop folders, or relevant Desktop archives. `visualize_pulsar.py` is a new reproducible visualizer, not the original generator of those archived images.

Install dependencies:

```sh
python -m pip install -r requirements.txt
```

Generate figures for all downloaded resources:

```sh
python visualize_pulsar.py docs/resources --output plots
```

Or pass individual `.bestprof` / `.bestprof.txt` files. The script reads numeric intensity data (column two for PRESTO profiles), preserves negative values, reads the first valid period header, and saves a PNG showing the folded profile, two rotations, Fourier power, and summary measurements. Folder structure is retained in the output to distinguish source variants.

The horizontal Fourier axis is harmonic number, not an independently measured observing frequency. A folded profile does not contain the complete original observation time series. A missing period is explicitly reported instead of guessed. Binary data and macOS resource-fork files are not supported.

Open `docs/resources.html` for the resource inventory and download links. Resource bytes are preserved; portable provenance and checksums are included in the resource manifest. The download library contains 40 original `.bestprof` files and eight byte-preserved `.bestprof.txt` copies, eight archived analysis figures, eight demonstration diagnostic figures, and 81 additional catalog image/PostScript files. The new visualizer has been run successfully on all 48 profile files; its generated verification plots are separate from the archived originals.
