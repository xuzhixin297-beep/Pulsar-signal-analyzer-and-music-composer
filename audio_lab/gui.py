"""Tk frontends. Worker threads communicate only through a polled queue."""
import queue
import threading
from pathlib import Path
from dataclasses import fields
from .converter import convert
from .composer import Clip, Project, load_manifest, save_project, load_project, export_mix, preview


def _shell(title):
    import tkinter as tk
    from tkinter import ttk, messagebox
    root = tk.Tk()
    root.title(title)
    root.geometry('920x700')
    status = tk.StringVar(value='Ready')
    ttk.Label(root, textvariable=status, wraplength=850).pack(side='bottom', fill='x', padx=12, pady=10)
    messages = queue.Queue()
    busy = [False]
    def work(function, done=None):
        if busy[0]:
            messagebox.showinfo('Working', 'Please wait for the current operation.')
            return
        busy[0] = True
        status.set('Working… You can continue viewing the form.')
        def run():
            try:
                messages.put((True, function(), done))
            except Exception as exc:
                messages.put((False, str(exc), None))
        threading.Thread(target=run, daemon=True).start()
    def poll():
        try:
            while True:
                ok, result, done = messages.get_nowait()
                busy[0] = False
                status.set(str(result) if ok else 'Operation failed; correct the inputs and retry.')
                if not ok:
                    messagebox.showerror('Audio tools', result)
                elif done:
                    done(result)
        except queue.Empty:
            pass
        timer[0] = root.after(100, poll)
    timer = [root.after(100, poll)]
    def cleanup(event):
        if event.widget is root and timer[0] is not None:
            root.after_cancel(timer[0])
            timer[0] = None
    root.bind('<Destroy>', cleanup, add='+')
    return root, status, work


def converter_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    root, status, work = _shell('Fourier Converter — harmonic spectral bands')
    ttk.Label(root, text='Split WAV audio into harmonic frequency bands and a reconstructing residual.', wraplength=850).pack(padx=12, pady=12)
    ttk.Label(root, text='This is not instrument separation. Blank f0 estimates one dominant spectral peak, suitable only as a monophonic starting guess.', wraplength=850).pack(padx=12, pady=8)
    form = ttk.Frame(root, padding=12)
    form.pack(fill='x')
    variables = {}
    for row, (key, label, default) in enumerate([('input','Input WAV',''),('output','Output folder',''),('f0','Fundamental Hz (blank = estimate)',''),('count','Harmonics','8'),('width','Band half-width Hz','10'),('fft','FFT size','4096')]):
        ttk.Label(form, text=label).grid(row=row, column=0, sticky='w', pady=6)
        var = variables[key] = tk.StringVar(value=default)
        ttk.Entry(form, textvariable=var, width=65).grid(row=row, column=1, sticky='ew')
        if key in ('input', 'output'):
            def choose(k=key, v=var):
                chosen = filedialog.askopenfilename(filetypes=[('WAV audio','*.wav')]) if k == 'input' else filedialog.askdirectory()
                if chosen:
                    v.set(chosen)
            ttk.Button(form, text='Browse…', command=choose).grid(row=row, column=2)
    def export():
        try:
            values = {k:v.get() for k,v in variables.items()}
            if not values['input'] or not values['output']:
                raise ValueError('Choose an input WAV and output folder')
            count = int(values['count'])
            targets = [Path(values['output']) / f'harmonic_{i:03d}.wav' for i in range(1, min(count,128)+1)] + [Path(values['output']) / 'manifest.json', Path(values['output']) / 'residual.wav']
            overwrite = any(p.exists() for p in targets)
            if overwrite and not messagebox.askyesno('Replace generated outputs?', 'One or more output names already exist. Replace these files? Choose a new folder to keep them.'):
                return
            args = (values['input'], values['output'], float(values['f0']) if values['f0'].strip() else None, count, float(values['width']), int(values['fft']), overwrite)
            work(lambda: convert(*args))
        except Exception as exc:
            messagebox.showerror('Check settings', str(exc))
    ttk.Button(root, text='Export float stems + manifest', command=export).pack(pady=15)
    root.mainloop()


def composer_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    root, status, work = _shell('Harmonic Composer — free clip arrangement')
    state = {'project': None, 'manifest': None}
    bar = ttk.Frame(root, padding=8)
    bar.pack(fill='x')
    component = ttk.Combobox(root, state='readonly', width=85)
    component.pack(fill='x', padx=12, pady=6)
    listing = tk.Listbox(root, height=9, exportselection=False)
    listing.pack(fill='both', expand=True, padx=12)
    form = ttk.Frame(root, padding=12)
    form.pack(fill='x')
    variables = {}
    for i, (key,label,default) in enumerate([('start','Start s','0'),('duration','Duration s','1'),('offset','Source offset s','0'),('gain','Gain','1'),('semitones','Semitones','0'),('pan','Pan -1..1','0'),('fade_in','Fade in s','0'),('fade_out','Fade out s','0')]):
        row, col = divmod(i, 4)
        ttk.Label(form, text=label).grid(row=row*2, column=col, sticky='w')
        variables[key] = tk.StringVar(value=default)
        ttk.Entry(form, textvariable=variables[key], width=18).grid(row=row*2+1,column=col,padx=4,pady=4)
    loop, reverse = tk.BooleanVar(), tk.BooleanVar()
    ttk.Checkbutton(form,text='Loop',variable=loop).grid(row=4,column=0)
    ttk.Checkbutton(form,text='Reverse',variable=reverse).grid(row=4,column=1)
    rate = tk.StringVar(value='44100')
    ttk.Label(form,text='Output sample rate').grid(row=4,column=2)
    ttk.Entry(form,textvariable=rate,width=18).grid(row=4,column=3)
    def error_guard(fn):
        def wrapped():
            try:
                fn()
            except Exception as exc:
                messagebox.showerror('Audio tools',str(exc))
        return wrapped
    def refresh():
        project = state['project']
        listing.delete(0,'end')
        if project:
            for c in project.clips:
                listing.insert('end', f"{state['manifest']['components'][c.component]['label']} | start {c.start:g}s | duration {c.duration:g}s | gain {c.gain:g} | pitch {c.semitones:g}")
    def install(project):
        manifest = load_manifest(project.manifest)
        state.update(project=project,manifest=manifest)
        component['values'] = [c['label'] for c in manifest['components']]
        component.current(0)
        rate.set(str(project.sample_rate))
        status.set(f'Loaded {project.manifest}')
        refresh()
    def open_manifest():
        path = filedialog.askopenfilename(filetypes=[('Manifest JSON','*.json')])
        if path:
            install(Project(path,load_manifest(path)['sample_rate']))
    def open_project():
        path = filedialog.askopenfilename(filetypes=[('Project JSON','*.json')])
        if path:
            install(load_project(path))
    def snapshot():
        if not state['project']:
            raise ValueError('Load a manifest or project first')
        return Project(state['project'].manifest,int(rate.get()),[Clip(**vars(c)) for c in state['project'].clips])
    def save():
        project = snapshot()
        path = filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Project JSON','*.json')])
        if path:
            save_project(project,path)
            status.set(f'Saved {path}')
    for label, fn in [('Load manifest',open_manifest),('Load project',open_project),('Save project',save)]:
        ttk.Button(bar,text=label,command=error_guard(fn)).pack(side='left',padx=4)
    def clip_value():
        if not state['project'] or component.current() < 0:
            raise ValueError('Load a manifest and choose a component')
        clip = Clip(component=component.current(),**{k:float(v.get()) for k,v in variables.items()},loop=loop.get(),reverse=reverse.get())
        from .composer import _validate_clip
        _validate_clip(clip,len(state['manifest']['components']))
        return clip
    def add():
        clip = clip_value()
        state['project'].clips.append(clip)
        refresh()
    def update():
        if not listing.curselection():
            raise ValueError('Select a clip to update')
        state['project'].clips[listing.curselection()[0]] = clip_value()
        refresh()
    def remove():
        if listing.curselection():
            del state['project'].clips[listing.curselection()[0]]
            refresh()
    def select(event):
        if listing.curselection():
            c = state['project'].clips[listing.curselection()[0]]
            component.current(c.component)
            for k,v in variables.items():
                v.set(str(getattr(c,k)))
            loop.set(c.loop)
            reverse.set(c.reverse)
    listing.bind('<<ListboxSelect>>',select)
    actions = ttk.Frame(root,padding=10)
    actions.pack(fill='x')
    def export():
        project = snapshot()
        path = filedialog.asksaveasfilename(defaultextension='.wav',filetypes=[('WAV audio','*.wav')])
        if path:
            work(lambda: export_mix(project,path))
    def play():
        project = snapshot()
        work(lambda: preview(project))
    def stop():
        try:
            import winsound
        except ImportError as exc:
            raise RuntimeError('Preview is available only on Windows') from exc
        winsound.PlaySound(None,0)
        status.set('Preview stopped')
    for label,fn in [('Add clip',add),('Update selected',update),('Remove selected',remove),('Preview (Windows)',play),('Stop',stop),('Export WAV',export)]:
        ttk.Button(actions,text=label,command=error_guard(fn)).pack(side='left',padx=4)
    ttk.Label(root,text='Pitch changes playback speed and source length. Nonlooping clips stop at source end. Center pan preserves stereo; overlaps share one export peak scale.',wraplength=850).pack(padx=12,pady=8)
    root.mainloop()
