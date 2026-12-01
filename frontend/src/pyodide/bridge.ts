/**
 * Read-only GitHub Pages demo: runs Hasty Web's real Python query code in
 * Pyodide (WebAssembly) against an in-memory SQLite database loaded from a
 * fictional Haste backup. Nothing is uploaded or persisted.
 */

const PYODIDE_CDN = 'https://cdn.jsdelivr.net/pyodide/v0.27.5/full/';

declare global {
  interface Window {
    loadPyodide?: (opts: { indexURL: string }) => Promise<PyodideInstance>;
  }
}

interface PyodideInstance {
  loadPackage: (pkgs: string | string[]) => Promise<void>;
  runPythonAsync: (code: string) => Promise<unknown>;
  globals: { set: (name: string, val: unknown) => void };
  FS: {
    mkdirTree: (path: string) => void;
    writeFile: (path: string, data: Uint8Array | string) => void;
  };
}

let pyodidePromise: Promise<PyodideInstance> | null = null;
let rpcQueue: Promise<unknown> = Promise.resolve();

function loadScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    if (window.loadPyodide) {
      resolve();
      return;
    }
    const s = document.createElement('script');
    s.src = src;
    s.async = true;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error('Failed to load the Pyodide runtime from its CDN.'));
    document.head.appendChild(s);
  });
}

async function fetchOk(url: string): Promise<Response> {
  const res = await fetch(url, { cache: 'no-cache' });
  if (!res.ok) throw new Error(`Failed to load ${url} (${res.status})`);
  return res;
}

function getPyodide(): Promise<PyodideInstance> {
  if (pyodidePromise) return pyodidePromise;
  pyodidePromise = (async () => {
    const base = new URL('pyodide/', document.baseURI).href;
    await loadScript(`${PYODIDE_CDN}pyodide.js`);
    if (!window.loadPyodide) throw new Error('Pyodide loader unavailable.');

    const [py, zipRes, routerRes, backupRes] = await Promise.all([
      window.loadPyodide({ indexURL: PYODIDE_CDN }),
      fetchOk(`${base}hasty-py.zip`),
      fetchOk(`${base}demo_router.py`),
      fetchOk(`${base}demo-backup.json`),
    ]);
    await py.loadPackage(['sqlite3']);

    py.FS.mkdirTree('/hasty_py');
    py.FS.writeFile('/hasty_py/hasty-py.zip', new Uint8Array(await zipRes.arrayBuffer()));
    py.FS.writeFile('/hasty_py/demo_router.py', await routerRes.text());
    py.globals.set('_hasty_backup', await backupRes.text());
    await py.runPythonAsync(`
import sys, zipfile
with zipfile.ZipFile('/hasty_py/hasty-py.zip') as zf:
    zf.extractall('/hasty_py')
if '/hasty_py' not in sys.path:
    sys.path.insert(0, '/hasty_py')
import demo_router
demo_router.init_db(_hasty_backup)
del _hasty_backup
`);
    return py;
  })();
  pyodidePromise.catch(() => {
    pyodidePromise = null;
  });
  return pyodidePromise;
}

export function pyodideRpc<T>(method: string, params: object = {}): Promise<T> {
  const task = async () => {
    const py = await getPyodide();
    py.globals.set('_hasty_method', method);
    py.globals.set('_hasty_params', JSON.stringify(params));
    const raw = (await py.runPythonAsync(
      'demo_router.handle_rpc(_hasty_method, _hasty_params)',
    )) as string;
    const parsed = JSON.parse(raw) as { ok: boolean; data?: T; error?: string };
    if (!parsed.ok) throw new Error(parsed.error || 'Demo request failed.');
    return parsed.data as T;
  };
  const next = rpcQueue.then(task, task);
  rpcQueue = next.catch(() => undefined);
  return next;
}

export async function downloadDemoCsv(params: object): Promise<void> {
  const text = await pyodideRpc<string>('exportCsv', params);
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = 'hasty-export.csv';
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 5000);
}
