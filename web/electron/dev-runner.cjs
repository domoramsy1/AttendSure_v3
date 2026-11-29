// AttendSure Desktop - Development Runner (Starts Vite + Electron Together)
// File: D:\AttendSure_V3\web\electron\dev-runner.cjs

'use strict';

const http = require('http');
const path = require('path');
const { spawn } = require('child_process');

const DEV_URL = 'http://127.0.0.1:5173';
const ELECTRON_DEV_URL = 'http://localhost:5173';
const WEB_ROOT = path.resolve(__dirname, '..');
const NPX_CMD = process.platform === 'win32' ? 'npx.cmd' : 'npx';
const IS_PREVIEW_MODE = process.argv.includes('--preview');

function buildCleanElectronEnv(extraEnv = {}) {
  const env = { ...process.env, ...extraEnv };
  // Clear ELECTRON_RUN_AS_NODE when launched from Electron-based IDE terminals
  delete env.ELECTRON_RUN_AS_NODE;
  return env;
}

function waitForViteServer(url, timeoutMs = 45000) {
  const startedAt = Date.now();
  return new Promise((resolve, reject) => {
    const attempt = () => {
      const req = http.get(url, (res) => {
        res.resume();
        resolve();
      });
      req.on('error', () => {
        if (Date.now() - startedAt >= timeoutMs) {
          reject(new Error(`Timed out waiting for Vite dev server at ${url}`));
          return;
        }
        setTimeout(attempt, 350);
      });
      req.setTimeout(2000, () => {
        req.destroy();
      });
    };
    attempt();
  });
}

function stopChild(child) {
  if (!child || child.killed) return;
  if (process.platform === 'win32' && child.pid) {
    spawn('taskkill', ['/pid', String(child.pid), '/T', '/F'], { stdio: 'ignore' });
  } else {
    child.kill('SIGTERM');
  }
}

async function main() {
  if (IS_PREVIEW_MODE) {
    const previewProc = spawn(NPX_CMD, ['electron', '.'], {
      cwd: WEB_ROOT,
      stdio: 'inherit',
      shell: process.platform === 'win32',
      env: buildCleanElectronEnv(),
    });
    previewProc.on('exit', (code) => {
      process.exit(code || 0);
    });
    return;
  }

  const viteProc = spawn(NPX_CMD, ['vite', '--port', '5173', '--strictPort'], {
    cwd: WEB_ROOT,
    stdio: 'inherit',
    shell: process.platform === 'win32',
  });

  let electronProc = null;
  let shuttingDown = false;

  const cleanup = (code = 0) => {
    if (shuttingDown) return;
    shuttingDown = true;
    stopChild(electronProc);
    stopChild(viteProc);
    process.exit(code);
  };

  process.on('SIGINT', () => cleanup(0));
  process.on('SIGTERM', () => cleanup(0));

  viteProc.on('exit', (code) => {
    if (!shuttingDown) {
      cleanup(code || 0);
    }
  });

  try {
    await waitForViteServer(DEV_URL);
  } catch (err) {
    console.error(err.message);
    cleanup(1);
    return;
  }

  electronProc = spawn(NPX_CMD, ['electron', '.'], {
    cwd: WEB_ROOT,
    stdio: 'inherit',
    shell: process.platform === 'win32',
    env: buildCleanElectronEnv({ ELECTRON_DEV_URL }),
  });

  electronProc.on('exit', (code) => {
    cleanup(code || 0);
  });
}

void main();
