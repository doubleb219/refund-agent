// Cross-platform runner for the backend Python venv.
// Usage: node tools/py.mjs <args...>   (runs in ./backend with the venv interpreter)
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(fileURLToPath(import.meta.url), '..', '..');
const backend = resolve(root, 'backend');
const isWin = process.platform === 'win32';
const venvPy = resolve(backend, '.venv', isWin ? 'Scripts/python.exe' : 'bin/python');

if (!existsSync(venvPy)) {
  console.error('\n[py] backend virtualenv not found. Run "npm run setup" first.\n');
  process.exit(1);
}

const res = spawnSync(venvPy, process.argv.slice(2), { cwd: backend, stdio: 'inherit' });
process.exit(res.status ?? 1);
