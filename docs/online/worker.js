'use strict';
// Scientific execution is isolated from the interface. Termination is cancellation.
const PYODIDE_ROOT = 'https://fastly.jsdelivr.net/pyodide/v0.27.7/full/';
let runtime;
function progress(id, message) { self.postMessage({ id, type: 'progress', message }); }
async function initialize(id) {
  progress(id, 'Loading Pyodide 0.27.7. The first run may take a minute…');
  importScripts(`${PYODIDE_ROOT}pyodide.js`);
  const py = await loadPyodide({ indexURL: PYODIDE_ROOT });
  progress(id, 'Loading NumPy, SciPy and Matplotlib…');
  await py.loadPackage(['numpy', 'scipy', 'matplotlib']);
  py.FS.mkdirTree('/lab/audio_lab');
  const sources = ['engine.py', 'audio_lab/__init__.py', 'audio_lab/converter.py', 'audio_lab/composer.py', 'visualize_pulsar.py'];
  await Promise.all(sources.map(async name => {
    const source = name === 'engine.py' ? 'engine.py' : `python/${name}`;
    const response = await fetch(new URL(source, self.location.href));
    if (!response.ok) throw new Error(`Could not load ${source} (${response.status}). Serve the complete docs folder over HTTP and try again.`);
    py.FS.writeFile(`/lab/${name}`, await response.text());
  }));
  await py.runPythonAsync("import sys, os\nsys.path.insert(0, '/lab')\nos.environ['MPLBACKEND'] = 'Agg'\nfrom engine import process");
  return py;
}
self.onmessage = async event => {
  const { id, request } = event.data;
  try {
    if (!runtime) runtime = initialize(id).catch(error => { runtime = null; throw error; });
    const py = await runtime;
    progress(id, 'Processing locally in the Python worker…');
    py.globals.set('browser_request_json', JSON.stringify(request));
    let result;
    try { result = await py.runPythonAsync('process(browser_request_json)'); }
    finally { py.globals.delete('browser_request_json'); }
    if (typeof result !== 'string') throw new Error('Python engine returned an invalid response.');
    self.postMessage({ id, type: 'result', result: JSON.parse(result) });
  } catch (error) {
    self.postMessage({ id, type: 'error', message: `${error.message || error}\nCheck your connection for the first runtime download, then retry. If the browser runs out of memory, use a shorter recording or fewer harmonics.` });
  }
};
