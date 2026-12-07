"""Plot PRESTO text pulse profiles and their Fourier spectra.

Usage: python visualize_pulsar.py docs/resources/profiles --output plots
This is a new reproducible visualizer; it did not generate the archived figures.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import re
import numpy as np

NUMBER = r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'


def read_profile(path):
    """Read intensity column 2 (or one-column intensities), preserving signs."""
    values = []
    period = None
    for line in Path(path).read_text(encoding='utf-8-sig', errors='replace').splitlines():
        stripped = line.strip()
        if stripped.startswith('#'):
            if period is None and re.search(r'\b(?:P_topo|P_bary|Period)\b', stripped):
                match = re.search(r'=\s*(' + NUMBER + r')', stripped)
                if match:
                    value = float(match.group(1))
                    unit = re.search(r'\((ms|us|s)\)', stripped, re.I)
                    scale = {'ms': .001, 'us': .000001, 's': 1}.get(unit.group(1).lower() if unit else 's', 1)
                    if np.isfinite(value) and value > 0:
                        period = value * scale
            continue
        parts = stripped.split()
        if not parts:
            continue
        try:
            # PRESTO data columns: bin index, intensity. Ignore nonnumeric metadata.
            if len(parts) >= 2:
                float(parts[0])
            value = float(parts[1] if len(parts) >= 2 else parts[0])
        except ValueError:
            continue
        if not np.isfinite(value):
            raise ValueError(f'Nonfinite intensity in {path}')
        values.append(value)
    if len(values) < 2:
        raise ValueError(f'At least two text profile bins required: {path}')
    return np.asarray(values, dtype=float), period


def plot_profile(path, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    profile, period = read_profile(path)
    centered = profile - profile.mean()
    harmonics = np.fft.rfftfreq(len(profile), d=1 / len(profile))
    power = np.abs(np.fft.rfft(centered)) ** 2
    phase = np.arange(len(profile)) / len(profile)
    fig, axes = plt.subplots(2, 2, figsize=(12, 7), constrained_layout=True)
    fig.suptitle(Path(path).name)
    axes[0, 0].plot(phase, profile)
    axes[0, 0].set(xlabel='Rotation phase', ylabel='Intensity (source units)', title='Folded pulse profile')
    axes[0, 1].plot(np.r_[phase, phase + 1], np.tile(centered, 2))
    axes[0, 1].set(xlabel='Rotation phase', ylabel='Mean-subtracted intensity', title='Two rotations')
    axes[1, 0].plot(harmonics[1:], power[1:])
    axes[1, 0].set(xlabel='Harmonic number', ylabel='Fourier power (unnormalized)', title='Profile Fourier spectrum')
    axes[1, 1].axis('off')
    info = [f'Profile bins: {len(profile)}', f'Mean: {profile.mean():.6g}', f'Standard deviation: {profile.std():.6g}']
    if period:
        info += [f'Header period: {period:.9g} s', f'Rotation frequency: {1 / period:.6g} Hz']
    else:
        info += ['No valid period found; phase and harmonic axes only.']
    info += ['', 'These plots describe a folded profile.', 'They do not reconstruct the original observation time series.']
    axes[1, 1].text(.03, .95, '\n'.join(info), va='top', transform=axes[1, 1].transAxes)
    for ax in axes.flat[:3]:
        ax.grid(alpha=.2)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=150)
    plt.close(fig)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', nargs='+', type=Path)
    parser.add_argument('--output', type=Path, default=Path('plots'))
    args = parser.parse_args()
    paths = []
    for item in args.inputs:
        paths.extend(sorted(p for p in item.rglob('*') if p.is_file() and (p.name.endswith('.bestprof') or p.name.endswith('.bestprof.txt'))) if item.is_dir() else [item])
    if not paths:
        parser.error('No .bestprof or .bestprof.txt files found')
    # Preserve relative source structure to avoid collisions between profile versions.
    try:
        common = Path(__import__('os').path.commonpath([str(p.resolve().parent) for p in paths]))
    except ValueError:
        parser.error('Inputs must be on the same drive; process separate drives in separate runs')
    for path in paths:
        relative = path.resolve().relative_to(common)
        destination = args.output / relative.parent / (relative.name + '_analysis.png')
        try:
            print(plot_profile(path, destination))
        except (ValueError, OSError) as exc:
            parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    main()
