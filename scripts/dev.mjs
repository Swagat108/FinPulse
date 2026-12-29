import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import readline from "node:readline";
import {
  BACKEND_DIR,
  BACKEND_PORT,
  FRONTEND_DIR,
  FRONTEND_PORT,
  HOST,
  IS_WIN,
  PROJECT_ROOT,
  VITE_BIN,
  checkNodeVersion,
  checkPortAvailable,
  checkPythonModule,
  findVenvPython,
  killProcessTree,
  printBusyPortHelp,
} from "./lib/env.mjs";

const useColor = Boolean(process.stdout.isTTY) && !process.env.NO_COLOR;
const paint = (code, text) => (useColor ? `\x1b[${code}m${text}\x1b[0m` : text);
const TAG_BACKEND = paint("36", "[backend ]");
const TAG_FRONTEND = paint("32", "[frontend]");
const TAG_MAIN = paint("34", "[finpulse]");

function pipeWithLabel(stream, tag, outStream) {
  if (!stream) return;
  const rl = readline.createInterface({ input: stream, crlfDelay: Infinity });
  rl.on("line", (line) => {
    outStream.write(`${tag} ${line}\n`);
  });
}

function waitForBackend(host, port, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  return new Promise((resolve) => {
    const attempt = () => {
      const req = http.get({ host, port, path: "/api/health", timeout: 1000 }, (res) => {
        res.resume();
        if (res.statusCode && res.statusCode >= 200 && res.statusCode < 500) {
          resolve(true);
          return;
        }
        retry();
      });
      req.on("error", retry);
      req.on("timeout", () => {
        req.destroy();
        retry();
      });
    };
    const retry = () => {
      if (Date.now() >= deadline) {
        resolve(false);
        return;
      }
      setTimeout(attempt, 250);
    };
    attempt();
  });
}

async function main() {
  checkNodeVersion();

  // 1. Verify setup has been run
  const venvPython = findVenvPython();
  if (!venvPython) {
    console.error(`${TAG_MAIN} ERROR: Python virtual environment not found at backend/.venv.`);
    console.error(`${TAG_MAIN} Run \`npm run setup\` from the project root first, then retry \`npm run dev\`.`);
    process.exit(1);
  }

  if (!checkPythonModule(venvPython, "fastapi") || !checkPythonModule(venvPython, "uvicorn")) {
    console.error(`${TAG_MAIN} ERROR: Backend dependencies (fastapi/uvicorn) are missing inside backend/.venv.`);
    console.error(`${TAG_MAIN} Run \`npm run setup\` from the project root to install requirements.`);
    process.exit(1);
  }

  if (!fs.existsSync(VITE_BIN)) {
    console.error(`${TAG_MAIN} ERROR: Frontend dependencies are missing (Vite not found in frontend/node_modules).`);
    console.error(`${TAG_MAIN} Run \`npm run setup\` from the project root first, then retry \`npm run dev\`.`);
    process.exit(1);
  }

  // 2. Ensure ports 8000 and 5173 are free on 127.0.0.1
  const [backPort, frontPort] = await Promise.all([
    checkPortAvailable(HOST, BACKEND_PORT),
    checkPortAvailable(HOST, FRONTEND_PORT),
  ]);
  if (!backPort.available) {
    printBusyPortHelp("FastAPI backend", BACKEND_PORT);
    process.exit(1);
  }
  if (!frontPort.available) {
    printBusyPortHelp("Vite frontend", FRONTEND_PORT);
    process.exit(1);
  }

  console.log(`${TAG_MAIN} Starting FinPulse locally (bound strictly to ${HOST})...`);
  console.log(`${TAG_MAIN} Dashboard : http://${HOST}:${FRONTEND_PORT}`);
  console.log(`${TAG_MAIN} API Docs  : http://${HOST}:${BACKEND_PORT}/docs`);
  console.log(`${TAG_MAIN} SQLite DB : auto-created if missing (existing data is never overwritten).`);
  console.log(`${TAG_MAIN} Ollama    : optional (app starts cleanly without it; Assistant tab reports unavailable).`);
  console.log(`${TAG_MAIN} Press Ctrl+C to stop both servers.\n`);

  const spawnOpts = {
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
    detached: !IS_WIN, // separate process group on macOS/Linux for clean group shutdown
  };

  // Start FastAPI via venv Python directly (no manual activation required)
  const backendProc = spawn(
    venvPython,
    [
      "-u",
      "-m",
      "uvicorn",
      "app.main:app",
      "--app-dir",
      BACKEND_DIR,
      "--host",
      HOST,
      "--port",
      String(BACKEND_PORT),
    ],
    {
      ...spawnOpts,
      cwd: PROJECT_ROOT,
      env: { ...process.env, PYTHONUNBUFFERED: "1" },
    }
  );

  pipeWithLabel(backendProc.stdout, TAG_BACKEND, process.stdout);
  pipeWithLabel(backendProc.stderr, TAG_BACKEND, process.stderr);

  let frontendProc = null;
  let shuttingDown = false;
  const shutdown = (reason, exitCode = 0) => {
    if (shuttingDown) return;
    shuttingDown = true;
    console.log(`\n${TAG_MAIN} ${reason} — stopping backend and frontend...`);
    killProcessTree(backendProc);
    killProcessTree(frontendProc);
    // Give streams a brief beat to flush before exiting cleanly
    setTimeout(() => process.exit(exitCode), 250);
  };

  // Windows Ctrl+C reliability
  if (IS_WIN && process.stdin.isTTY) {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    rl.on("SIGINT", () => shutdown("Received Ctrl+C", 0));
  }

  process.on("SIGINT", () => shutdown("Received Ctrl+C", 0));
  process.on("SIGTERM", () => shutdown("Received SIGTERM", 0));
  process.on("SIGHUP", () => shutdown("Received SIGHUP", 0));

  backendProc.on("error", (err) => {
    console.error(`${TAG_BACKEND} ERROR: Failed to start backend: ${err.message}`);
    shutdown("Backend failed to start", 1);
  });

  backendProc.on("exit", (code, signal) => {
    if (shuttingDown) return;
    console.error(`${TAG_BACKEND} Exited unexpectedly (code=${code}, signal=${signal}).`);
    shutdown("Backend stopped", code && code !== 0 ? code : 1);
  });

  // Wait briefly for FastAPI to finish importing & open port 8000 before starting Vite
  // so opening the dashboard right away never hits transient proxy ECONNREFUSED errors.
  const ready = await waitForBackend(HOST, BACKEND_PORT, 30000);
  if (shuttingDown) return;
  if (!ready) {
    console.warn(`${TAG_MAIN} Backend took longer than 30s to respond on /api/health; starting frontend anyway.`);
  }

  // Start Vite directly via Node (avoids cmd.exe wrapping issues on Windows)
  frontendProc = spawn(
    process.execPath,
    [VITE_BIN, "--host", HOST, "--port", String(FRONTEND_PORT)],
    {
      ...spawnOpts,
      cwd: FRONTEND_DIR,
      env: { ...process.env },
    }
  );

  pipeWithLabel(frontendProc.stdout, TAG_FRONTEND, process.stdout);
  pipeWithLabel(frontendProc.stderr, TAG_FRONTEND, process.stderr);

  frontendProc.on("error", (err) => {
    console.error(`${TAG_FRONTEND} ERROR: Failed to start frontend: ${err.message}`);
    shutdown("Frontend failed to start", 1);
  });

  frontendProc.on("exit", (code, signal) => {
    if (shuttingDown) return;
    console.error(`${TAG_FRONTEND} Exited unexpectedly (code=${code}, signal=${signal}).`);
    shutdown("Frontend stopped", code && code !== 0 ? code : 1);
  });
}

main().catch((err) => {
  console.error(`${TAG_MAIN} Fatal error: ${err?.message || err}`);
  process.exit(1);
});
