import { spawnSync } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
export const PROJECT_ROOT = path.resolve(__dirname, "..", "..");
export const BACKEND_DIR = path.join(PROJECT_ROOT, "backend");
export const FRONTEND_DIR = path.join(PROJECT_ROOT, "frontend");
export const VENV_DIR = path.join(BACKEND_DIR, ".venv");
export const REQUIREMENTS_PATH = path.join(BACKEND_DIR, "requirements.txt");
export const VITE_BIN = path.join(FRONTEND_DIR, "node_modules", "vite", "bin", "vite.js");
export const SYNTHETIC_SAMPLE = path.join(PROJECT_ROOT, "data", "synthetic", "bank_format_a.csv");
export const SYNTHETIC_SCRIPT = path.join(PROJECT_ROOT, "scripts", "generate_synthetic.py");

export const HOST = "127.0.0.1";
export const BACKEND_PORT = 8000;
export const FRONTEND_PORT = 5173;
export const MIN_NODE_MAJOR = 18;
export const MIN_PYTHON_VERSION = [3, 11];

export const IS_WIN = process.platform === "win32";

export function checkNodeVersion() {
  const raw = process.versions.node || "0.0.0";
  const major = Number.parseInt(raw.split(".")[0], 10);
  if (Number.isNaN(major) || major < MIN_NODE_MAJOR) {
    console.error(`[finpulse] ERROR: Node.js ${MIN_NODE_MAJOR}+ is required (found v${raw}).`);
    console.error("[finpulse] Install a current LTS version of Node.js and retry.");
    process.exit(1);
  }
}

export function findVenvPython() {
  const candidates = IS_WIN
    ? [path.join(VENV_DIR, "Scripts", "python.exe")]
    : [path.join(VENV_DIR, "bin", "python"), path.join(VENV_DIR, "bin", "python3")];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return null;
}

function parsePythonVersion(command, baseArgs = []) {
  try {
    const res = spawnSync(
      command,
      [...baseArgs, "-c", "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}')"],
      { encoding: "utf8", timeout: 5000, windowsHide: true }
    );
    if (res.status !== 0 || !res.stdout) return null;
    const match = res.stdout.trim().match(/^(\d+)\.(\d+)\.(\d+)$/);
    if (!match) return null;
    return {
      command,
      args: baseArgs,
      major: Number.parseInt(match[1], 10),
      minor: Number.parseInt(match[2], 10),
      version: match[0],
    };
  } catch {
    return null;
  }
}

function windowsFallbackPythons() {
  if (!IS_WIN) return [];
  const results = [];
  const roots = [
    process.env.LOCALAPPDATA ? path.join(process.env.LOCALAPPDATA, "Programs", "Python") : null,
    process.env.ProgramFiles ? path.join(process.env.ProgramFiles) : null,
  ].filter(Boolean);

  for (const root of roots) {
    if (!fs.existsSync(root)) continue;
    let entries = [];
    try {
      entries = fs.readdirSync(root);
    } catch {
      continue;
    }
    for (const entry of entries) {
      if (!/^Python3\d+/i.test(entry)) continue;
      const exe = path.join(root, entry, "python.exe");
      if (fs.existsSync(exe)) results.push(exe);
    }
  }
  return results.sort().reverse();
}

export function findSystemPython() {
  const candidates = IS_WIN
    ? [
        { command: "py", args: ["-3"] },
        { command: "python", args: [] },
        { command: "python3", args: [] },
        ...windowsFallbackPythons().map((exe) => ({ command: exe, args: [] })),
      ]
    : [
        { command: "python3", args: [] },
        { command: "python", args: [] },
      ];

  let tooOld = null;
  for (const cand of candidates) {
    const info = parsePythonVersion(cand.command, cand.args);
    if (!info) continue;
    const [reqMaj, reqMin] = MIN_PYTHON_VERSION;
    if (info.major > reqMaj || (info.major === reqMaj && info.minor >= reqMin)) {
      return info;
    }
    if (!tooOld) tooOld = info;
  }
  return { error: tooOld ? "too_old" : "missing", found: tooOld };
}

export function checkPythonModule(pythonExe, moduleName) {
  const res = spawnSync(pythonExe, ["-c", `import ${moduleName}`], {
    stdio: "ignore",
    timeout: 8000,
    windowsHide: true,
  });
  return res.status === 0;
}

export function checkPortAvailable(host, port) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.once("error", (err) => {
      if (err && err.code === "EADDRINUSE") {
        resolve({ available: false, reason: "in_use" });
      } else {
        resolve({ available: false, reason: err?.code || "error" });
      }
    });
    server.once("listening", () => {
      server.close(() => resolve({ available: true, reason: null }));
    });
    server.listen(port, host);
  });
}

export function printBusyPortHelp(serviceName, port) {
  console.error(`[finpulse] ERROR: Port ${port} (${serviceName}) is already in use on ${HOST}.`);
  console.error(`[finpulse] Stop the existing process using port ${port}, then run \`npm run dev\` again.`);
  if (IS_WIN) {
    console.error(`[finpulse] PowerShell: Get-NetTCPConnection -LocalPort ${port} | Select-Object OwningProcess`);
    console.error("[finpulse] PowerShell: Stop-Process -Id <PID> -Force");
    console.error(`[finpulse] CMD       : netstat -ano | findstr :${port}  (then: taskkill /PID <PID> /F)`);
  } else {
    console.error(`[finpulse] macOS/Linux: lsof -i :${port}  (then: kill <PID>)`);
  }
}

export function killProcessTree(child) {
  if (!child || child.exitCode !== null || child.killed) return;
  const pid = child.pid;
  if (!pid) return;

  if (IS_WIN) {
    spawnSync("taskkill", ["/PID", String(pid), "/T", "/F"], {
      stdio: "ignore",
      windowsHide: true,
    });
    return;
  }

  try {
    process.kill(-pid, "SIGTERM");
  } catch {
    try {
      child.kill("SIGTERM");
    } catch {
      // process already gone
    }
  }
}
