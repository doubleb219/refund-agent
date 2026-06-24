// One-command setup: create the backend venv, install backend + storefront +
// admin deps, seed the DB.  Usage: npm run setup
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(fileURLToPath(import.meta.url), '..', '..');
const backend = resolve(root, 'backend');
const frontend = resolve(root, 'frontend');
const admin = resolve(root, 'admin');
const isWin = process.platform === 'win32';
const venvPy = resolve(backend, '.venv', isWin ? 'Scripts/python.exe' : 'bin/python');

function run(label, cmd, args, opts = {}) {
  console.log(`\n[setup] ${label}\n        > ${cmd} ${args.join(' ')}`);
  const r = spawnSync(cmd, args, { stdio: 'inherit', ...opts });
  if (r.status !== 0) {
    console.error(`[setup] FAILED: ${label}`);
    process.exit(r.status ?? 1);
  }
}

// 1) Backend virtualenv
if (!existsSync(venvPy)) {
  const basePython = isWin ? 'python' : 'python3';
  run('create backend venv', basePython, ['-m', 'venv', '.venv'], { cwd: backend });
}

// 2) Backend dependencies
run('install backend deps', venvPy, ['-m', 'pip', 'install', '--upgrade', 'pip', '--quiet'], { cwd: backend });
run('install backend requirements', venvPy, ['-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '-r', 'requirements.txt'], { cwd: backend });

// 3) Frontend (storefront) dependencies (shell:true so Windows resolves npm.cmd safely)
run('install storefront deps', 'npm', ['install'], { cwd: frontend, shell: true });

// 4) Admin dashboard dependencies
run('install admin deps', 'npm', ['install'], { cwd: admin, shell: true });

// 5) Seed the database
run('seed database', venvPy, ['-m', 'app.seed'], { cwd: backend });

console.log(
  '\n✅ Setup complete.\n' +
    '   Start everything with:  npm run dev\n' +
    '     • API        → http://localhost:8000\n' +
    '     • Storefront → http://localhost:5173  (login: any seeded email / demo1234)\n' +
    '     • Admin      → http://localhost:5174  (login: admin / admin1234)\n',
);
