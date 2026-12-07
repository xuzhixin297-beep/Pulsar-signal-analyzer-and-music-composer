import os
import re
import tkinter as tk
from tkinter import filedialog
import numpy as np
from scipy.io import wavfile
from scipy.interpolate import interp1d


def generate_output_filename(file_path):
    """Generates an output WAV filename using the stem of the input file."""
    base_name = os.path.splitext(os.path.basename(file_path))[0]
    return f"{base_name}_4s.wav"


def parse_bestprof(file_path):
    """Self-adjusting parser for PRESTO .bestprof files."""
    profile = []
    period_sec = None

    with open(file_path, 'r') as f:
        for line in f:
            # Detect PRESTO period fields
            if period_sec is None and any(key in line for key in ['P_topo', 'P_bary', 'Period', 'Best-fit']):
                match = re.search(r'=\s*([\d.]+)', line)
                if match:
                    raw_val = float(match.group(1))
                    if '(ms)' in line or 'ms' in line.lower():
                        period_sec = raw_val / 1000.0
                    else:
                        period_sec = raw_val

            # Skip header comment lines
            if line.startswith('#'):
                continue

            # Read intensity values (Column 2)
            parts = line.strip().split()
            if len(parts) >= 2:
                try:
                    profile.append(float(parts[1]))
                except ValueError:
                    continue

    return np.array(profile), period_sec


def pulsar_to_wav(bestprof_path, output_wav="pulsar_4s.wav", duration=4.0, sample_rate=48000):
    """Converts pulsar profile directly to a 48kHz, 16-bit PCM WAV using ONLY raw file data."""
    profile, period_sec = parse_bestprof(bestprof_path)

    if len(profile) == 0:
        raise ValueError(f"No valid intensity profile found in '{bestprof_path}'")

    if period_sec is None or period_sec <= 0:
        period_sec = 0.1

    # Normalize raw profile intensity values directly to [-1.0, 1.0] audio range
    p_min, p_max = np.min(profile), np.max(profile)
    if p_max > p_min:
        norm_profile = (profile - p_min) / (p_max - p_min)
    else:
        norm_profile = np.ones_like(profile)
    audio_profile = (norm_profile * 2.0) - 1.0

    # Build exact 4-second timeline at 48000 Hz (192,000 samples)
    total_samples = int(sample_rate * duration)
    t = np.linspace(0, duration, total_samples, endpoint=False)
    phase = (t / period_sec) % 1.0

    # Direct interpolation of raw profile shape over the continuous phase timeline
    profile_x = np.linspace(0, 1, len(profile), endpoint=False)
    interp_func = interp1d(profile_x, audio_profile, kind='linear', fill_value='extrapolate')
    audio_signal = interp_func(phase)

    # Scale directly into 16-bit PCM integer range (-32768 to 32767)
    audio_pcm = (audio_signal * 32767).astype(np.int16)

    # Save output WAV file
    wavfile.write(output_wav, sample_rate, audio_pcm)
    print(f"Success! Generated pure data file '{output_wav}' (Period: {period_sec:.4f}s | 48kHz | 16-bit PCM).")


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()

    selected_file = filedialog.askopenfilename(
        title="Select a Pulsar .bestprof file",
        filetypes=[("Bestprof Files", "*.bestprof *.txt *.fil"), ("All Files", "*.*")]
    )

    if selected_file:
        output_filename = generate_output_filename(selected_file)
        pulsar_to_wav(selected_file, output_wav=output_filename)
    else:
        print("No file was selected.")