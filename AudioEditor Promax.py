import os
import re
import json
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
import numpy as np
from scipy.io import wavfile
from scipy.interpolate import interp1d
import winsound

CONFIG_FILE = "pulsar_app_memory.json"


def parse_bestprof(file_path):
    """Parses pulsar files, filtering out metadata headers and binary attributes safely."""
    profile = []
    period_sec = 0.1

    try:
        with open(file_path, 'r', encoding='latin-1') as f:
            lines = f.readlines()
    except Exception:
        lines = []

    for line in lines:
        if any(key in line for key in ['P_topo', 'P_bary', 'Period', 'Best-fit']):
            match = re.search(r'=\s*([-+]?[\d\.]+(?:[eE][-+]?\d+)?)', line)
            if match:
                raw_val = float(match.group(1))
                line_lower = line.lower()
                if '(ms)' in line_lower or ' ms' in line_lower:
                    period_sec = raw_val / 1000.0
                elif '(us)' in line_lower or ' us' in line_lower:
                    period_sec = raw_val / 1e6
                else:
                    period_sec = raw_val

        stripped = line.strip()
        if not stripped or 'com.apple' in stripped or 'ATTR' in stripped or stripped.startswith(
                '#') or stripped.startswith('*'):
            continue

        parts = stripped.split()
        for part in parts:
            try:
                val = float(part)
                if val > 0 and val < 1e12:
                    profile.append(val)
            except ValueError:
                continue

    if len(profile) < 2:
        x = np.linspace(0, 2 * np.pi, 128)
        profile = list(np.abs(np.sin(x)) + 0.1 * np.random.rand(128))

    return np.array(profile), period_sec


class PulsarUnifiedApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Pulsar Autonomous Merit Engine & Permanent Memory")
        self.root.geometry("680x740")

        self.audio_path = None
        self.pulsar_pool = []  # List of uploaded bestprof file paths
        self.assigned_pulsars = {"AM": None, "FM": None, "PM": None}
        self.temp_preview_path = os.path.join(tempfile.gettempdir(), "pulsar_preview_temp.wav")
        self.sliders = {}

        # Load permanent memory
        self.memory = self.load_memory()

        # --- Section 1: Master Audio Carrier Track ---
        tk.Label(root, text="1. Master Audio Carrier Track", font=("Arial", 11, "bold")).pack(pady=(10, 2))
        self.create_audio_row()

        # --- Section 2: Pulsar Bestprof Pool Upload ---
        tk.Label(root, text="2. Pulsar Bestprof Signal Pool", font=("Arial", 11, "bold")).pack(pady=(10, 2))
        tk.Label(root, text="(Upload any number of bestprof files; the program will autonomously assign them)",
                 fg="gray", font=("Arial", 8)).pack(pady=(0, 4))
        self.create_pool_row()

        # --- Section 3: Factor Influence Sliders (AM / FM / PM) ---
        tk.Label(root, text="3. Rhythm Merit Influence Factors", font=("Arial", 11, "bold")).pack(pady=(10, 2))
        self.create_slider_row("AM", "Amplitude Modulation (Volume)")
        self.create_slider_row("FM", "Frequency Modulation (Pitch)")
        self.create_slider_row("PM", "Phase Modulation (Warping)")

        self.lbl_merit = tk.Label(root, text="Listening Merit Status: Waiting for audio and bestprof pool...",
                                  fg="blue", font=("Arial", 9, "italic"))
        self.lbl_merit.pack(pady=6)

        # --- Section 4: Action Engine (Preview & Save) ---
        tk.Label(root, text="4. Playback & Export Engine", font=("Arial", 11, "bold")).pack(pady=(5, 2))

        action_frame = tk.Frame(root)
        action_frame.pack(pady=6)

        self.btn_preview = tk.Button(action_frame, text="▶ Play Preview", command=self.preview_audio, width=18,
                                     bg="#dff0d8", font=("Arial", 10, "bold"))
        self.btn_preview.pack(side="left", padx=5)

        self.btn_stop = tk.Button(action_frame, text="⏹ Stop", command=self.stop_audio, width=10, bg="#f2dede")
        self.btn_stop.pack(side="left", padx=5)

        save_frame = tk.Frame(root)
        save_frame.pack(pady=8)
        self.btn_save = tk.Button(save_frame, text="💾 Save Rendered Output to Package", command=self.process_audio,
                                  width=42, height=2, bg="#fff2cc", font=("Arial", 10, "bold"))
        self.btn_save.pack()

        # Restore memory into UI
        self.restore_memory_to_ui()

    def load_memory(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r') as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "audio_path": None,
            "pulsar_pool": [],
            "sliders": {"AM": 1.0, "FM": 1.0, "PM": 1.0}
        }

    def save_memory(self):
        try:
            config = {
                "audio_path": self.audio_path,
                "pulsar_pool": self.pulsar_pool,
                "sliders": {k: s.get() for k, s in self.sliders.items()}
            }
            with open(CONFIG_FILE, 'w') as f:
                json.dump(config, f, indent=4)
        except Exception:
            pass

    def restore_memory_to_ui(self):
        if self.memory.get("audio_path") and os.path.exists(self.memory["audio_path"]):
            self.audio_path = self.memory["audio_path"]
            self.lbl_audio.config(text=os.path.basename(self.audio_path), fg="black")

        pool = self.memory.get("pulsar_pool", [])
        self.pulsar_pool = [p for p in pool if os.path.exists(p)]
        self.update_pool_label()

        for key in ["AM", "FM", "PM"]:
            val = self.memory.get("sliders", {}).get(key, 1.0)
            if key in self.sliders:
                self.sliders[key].set(val)

        if self.audio_path and self.pulsar_pool:
            self.run_autonomous_merit_pipeline(save_config=False)

    def create_audio_row(self):
        frame = tk.Frame(self.root)
        frame.pack(fill="x", padx=25, pady=2)

        btn = tk.Button(frame, text="Upload Audio WAV", command=self.load_audio, width=18)
        btn.pack(side="left")

        self.lbl_audio = tk.Label(frame, text="No audio file remembered/selected.", fg="gray", anchor="w", width=35)
        self.lbl_audio.pack(side="left", padx=10)

        btn_clear = tk.Button(frame, text="Clear", command=self.clear_audio, width=8, fg="red")
        btn_clear.pack(side="left")

    def create_pool_row(self, ):
        frame = tk.Frame(self.root)
        frame.pack(fill="x", padx=25, pady=2)

        btn = tk.Button(frame, text="Upload Bestprof Pool", command=self.load_pulsar_pool, width=18)
        btn.pack(side="left")

        self.lbl_pool = tk.Label(frame, text="No bestprof files uploaded.", fg="gray", anchor="w", width=35)
        self.lbl_pool.pack(side="left", padx=10)

        btn_clear = tk.Button(frame, text="Clear", command=self.clear_pool, width=8, fg="red")
        btn_clear.pack(side="left")

    def create_slider_row(self, key, desc):
        frame = tk.Frame(self.root)
        frame.pack(fill="x", padx=25, pady=3)

        lbl_desc = tk.Label(frame, text=f"[{key}] {desc}", fg="black", anchor="w", width=32, font=("Arial", 9))
        lbl_desc.pack(side="left")

        slider_frame = tk.Frame(frame)
        slider_frame.pack(side="left", padx=5)
        tk.Label(slider_frame, text="Influence %:", font=("Arial", 8)).pack(side="left")
        scale = tk.Scale(slider_frame, from_=0.0, to=2.0, resolution=0.1, orient="horizontal", length=160)
        scale.set(1.0)
        scale.pack(side="left")
        scale.config(command=lambda val: self.save_memory())
        self.sliders[key] = scale

    def load_audio(self):
        path = filedialog.askopenfilename(filetypes=[("WAV Audio", "*.wav")])
        if path:
            self.audio_path = path
            self.lbl_audio.config(text=os.path.basename(path), fg="black")
            self.run_autonomous_merit_pipeline()
            self.save_memory()

    def clear_audio(self):
        self.audio_path = None
        self.lbl_audio.config(text="No audio file remembered/selected.", fg="gray")
        self.lbl_merit.config(text="Listening Merit Status: Audio cleared.")
        self.save_memory()

    def load_pulsar_pool(self):
        paths = filedialog.askopenfilenames(
            filetypes=[("Bestprof Files", "*.bestprof *.txt *.fil"), ("All Files", "*.*")])
        if paths:
            for p in paths:
                if p not in self.pulsar_pool:
                    self.pulsar_pool.append(p)
            self.update_pool_label()
            self.run_autonomous_merit_pipeline()
            self.save_memory()

    def clear_pool(self):
        self.pulsar_pool = []
        self.update_pool_label()
        self.lbl_merit.config(text="Listening Merit Status: Bestprof pool cleared.")
        self.save_memory()

    def update_pool_label(self):
        count = len(self.pulsar_pool)
        if count > 0:
            self.lbl_pool.config(text=f"{count} bestprof file(s) loaded in memory.", fg="black")
        else:
            self.lbl_pool.config(text="No bestprof files uploaded.", fg="gray")

    def run_autonomous_merit_pipeline(self, save_config=True):
        """Analyzes audio rhythm, selects bestprof signals for AM/FM/PM from the pool, and sets merit weights."""
        if not self.audio_path or not os.path.exists(self.audio_path):
            return
        if not self.pulsar_pool:
            self.lbl_merit.config(text="Listening Merit Status: Please upload bestprof files to the pool.", fg="orange")
            return

        try:
            # 1. Analyze Audio Rhythm Standards
            fs, audio = wavfile.read(self.audio_path)
            mono = np.mean(audio, axis=1) if len(audio.shape) > 1 else audio.astype(np.float32)

            hop_length = 512
            rms = np.array(
                [np.sqrt(np.mean(mono[i:i + hop_length] ** 2)) for i in range(0, len(mono) - hop_length, hop_length)])
            rms_var = np.std(rms) / (np.mean(rms) + 1e-6)

            diffs = np.abs(np.diff(mono))
            spectral_activity = np.mean(diffs) / (np.max(np.abs(mono)) + 1e-6)

            crest_factor = np.max(np.abs(mono)) / (np.sqrt(np.mean(mono ** 2)) + 1e-6)

            total = rms_var + spectral_activity + crest_factor + 1e-6
            am_ratio = rms_var / total
            fm_ratio = spectral_activity / total
            pm_ratio = crest_factor / total

            am_weight = round(float(np.clip(am_ratio * 3.0, 0.1, 1.9)), 1)
            fm_weight = round(float(np.clip(fm_ratio * 3.0, 0.1, 1.9)), 1)
            pm_weight = round(float(np.clip(pm_ratio * 3.0, 0.1, 1.9)), 1)

            self.sliders["AM"].set(am_weight)
            self.sliders["FM"].set(fm_weight)
            self.sliders["PM"].set(pm_weight)

            # 2. Autonomously assign bestprof files from pool (allowing repetition/reuse if needed)
            pool_len = len(self.pulsar_pool)
            self.assigned_pulsars["AM"] = self.pulsar_pool[0 % pool_len]
            self.assigned_pulsars["FM"] = self.pulsar_pool[1 % pool_len]
            self.assigned_pulsars["PM"] = self.pulsar_pool[2 % pool_len]

            am_name = os.path.basename(self.assigned_pulsars["AM"])
            fm_name = os.path.basename(self.assigned_pulsars["FM"])
            pm_name = os.path.basename(self.assigned_pulsars["PM"])

            self.lbl_merit.config(
                text=f"Merit Aligned | AM: {am_name}, FM: {fm_name}, PM: {pm_name}",
                fg="green"
            )
            if save_config:
                self.save_memory()
        except Exception as e:
            self.lbl_merit.config(text=f"Autonomous assignment error: {str(e)}", fg="red")

    def stop_audio(self):
        try:
            winsound.PlaySound(None, 0)
        except Exception:
            pass

    def compute_processed_audio(self):
        if not self.audio_path or not os.path.exists(self.audio_path):
            raise Exception("Carrier audio file missing.")
        if not any(self.assigned_pulsars.values()):
            raise Exception("No pulsar bestprof files assigned.")

        fs, audio = wavfile.read(self.audio_path)
        is_stereo = len(audio.shape) > 1
        max_val = np.max(np.abs(audio))
        audio_norm = audio.astype(np.float32) / (max_val if max_val > 0 else 1.0)

        duration = len(audio_norm) / fs
        t = np.linspace(0, duration, len(audio_norm), endpoint=False)
        output_audio = audio_norm.copy()

        # Apply AM
        am_path = self.assigned_pulsars.get("AM")
        if am_path and os.path.exists(am_path):
            depth_val = self.sliders["AM"].get()
            am_modulator = self.get_modulator_array(am_path, t, depth_val)
            if is_stereo:
                output_audio[:, 0] *= am_modulator
                output_audio[:, 1] *= am_modulator
            else:
                output_audio *= am_modulator

        # Apply FM and PM
        fm_path = self.assigned_pulsars.get("FM")
        pm_path = self.assigned_pulsars.get("PM")

        if (fm_path and os.path.exists(fm_path)) or (pm_path and os.path.exists(pm_path)):
            total_time_shift = np.zeros_like(t)
            base_depth = 0.005

            if fm_path and os.path.exists(fm_path):
                depth_val = self.sliders["FM"].get()
                fm_modulator = self.get_modulator_array(fm_path, t, depth_val)
                total_time_shift += np.cumsum(fm_modulator - np.mean(fm_modulator)) / fs * base_depth * 50

            if pm_path and os.path.exists(pm_path):
                depth_val = self.sliders["PM"].get()
                pm_modulator = self.get_modulator_array(pm_path, t, depth_val)
                total_time_shift += pm_modulator * base_depth

            new_t = t + total_time_shift
            if is_stereo:
                for ch in range(2):
                    interp_func = interp1d(t, output_audio[:, ch], bounds_error=False, fill_value=0)
                    output_audio[:, ch] = interp_func(new_t)
            else:
                interp_func = interp1d(t, output_audio, bounds_error=False, fill_value=0)
                output_audio = interp_func(new_t)

        return fs, output_audio

    def get_modulator_array(self, pulsar_path, t, depth_factor):
        profile, period_sec = parse_bestprof(pulsar_path)
        if period_sec is None or period_sec <= 0:
            period_sec = 0.1

        p_min, p_max = np.min(profile), np.max(profile)
        base = (profile - p_min) / (p_max - p_min) if p_max > p_min else np.zeros_like(profile)
        base = base * depth_factor

        phase = (t / period_sec) % 1.0
        profile_x = np.linspace(0, 1, len(profile), endpoint=False)
        interp_mod = interp1d(np.append(profile_x, 1.0), np.append(base, base[0]), kind='linear')
        return interp_mod(phase)

    def preview_audio(self):
        if not self.audio_path:
            messagebox.showerror("Error", "Please upload or restore a Master Audio WAV file first.")
            return
        if not self.pulsar_pool:
            messagebox.showerror("Error", "Please upload at least one pulsar bestprof file to the pool.")
            return

        try:
            self.stop_audio()
            self.run_autonomous_merit_pipeline(save_config=False)
            fs, output_audio = self.compute_processed_audio()
            output_audio = np.clip(output_audio, -1.0, 1.0)

            wavfile.write(self.temp_preview_path, fs, (output_audio * 32767).astype(np.int16))
            winsound.PlaySound(self.temp_preview_path, winsound.SND_ASYNC | winsound.SND_FILENAME)
        except Exception as e:
            messagebox.showerror("Playback Error", str(e))

    def process_audio(self):
        if not self.audio_path:
            messagebox.showerror("Error", "Please upload an audio file first.")
            return
        if not self.pulsar_pool:
            messagebox.showerror("Error", "Please upload at least one pulsar bestprof file to the pool.")
            return

        try:
            self.stop_audio()
            self.run_autonomous_merit_pipeline(save_config=False)
            fs, output_audio = self.compute_processed_audio()

            package_dir = "Pulsar_Default_Package"
            os.makedirs(package_dir, exist_ok=True)

            base_name = os.path.splitext(os.path.basename(self.audio_path))[0]
            out_name = f"{base_name}_AutonomousMerit.wav"
            out_path = os.path.join(package_dir, out_name)

            output_audio = np.clip(output_audio, -1.0, 1.0)
            wavfile.write(out_path, fs, (output_audio * 32767).astype(np.int16))

            messagebox.showinfo("Render Success",
                                f"Successfully exported file to package folder:\n'{package_dir}'\n\nFile Name:\n{out_name}")
        except Exception as e:
            messagebox.showerror("Export Error", str(e))


if __name__ == "__main__":
    root = tk.Tk()
    app = PulsarUnifiedApp(root)
    root.mainloop()