import { spawnSync } from "node:child_process";
import fs from "node:fs";
import {
  FRONTEND_DIR,
  IS_WIN,
  MIN_PYTHON_VERSION,
  PROJECT_ROOT,
  REQUIREMENTS_PATH,
  SYNTHETIC_SAMPLE,
  SYNTHETIC_SCRIPT,
  VENV_DIR,
  checkNodeVersion,
  findSystemPython,
  findVenvPython,
} from "./lib/env.mjs";

function runOrExit(label, command, args, options = {}) {
  console.log(`\n[setup] ${label}...`);
  const res = spawnSync(command, args, {
    cwd: PROJECT_ROOT,
    stdio: "inherit",
    ...options,
  });
  if (res.error) {
    console.error(`[setup] ERROR: Failed to run ${command}: ${res.error.message}`);
    process.exit(1);
  }
  if (res.status !== 0) {
    console.error(`[setup] ERROR: Step failed (exit code ${res.status}): ${label}`);
    process.exit(res.status ?? 1);
  }
}

function main() {
  console.log("=== FinPulse Setup (100% Local / Offline) ===");
  checkNodeVersion();

  // 1. Create backend/.venv if missing
  let venvPython = findVenvPython();
  if (!venvPython) {
    const sysPy = findSystemPython();
    if (sysPy.error) {
      const reqVer = MIN_PYTHON_VERSION.join(".");
      if (sysPy.error === "too_old") {
        console.error(
          `[setup] ERROR: Python ${reqVer}+ is required, but found Python ${sysPy.found.version} (${sysPy.found.command}).`
        );
      } else {
        console.error(`[setup] ERROR: Python ${reqVer}+ was not found on this machine.`);
      }
      if (IS_WIN) {
        console.error("[setup] Install Python 3.12 via: winget install --id Python.Python.3.12 --scope user");
        console.error("[setup] Or download from python.org and enable 'Add python.exe to PATH'.");
      } else if (process.platform === "darwin") {
        console.error("[setup] Install Python 3.12 via: brew install python@3.12");
      } else {
        console.error("[setup] Install Python 3.11+ and python3-venv via your package manager.");
      }
      console.error("[setup] After installing Python, open a new terminal and re-run: npm run setup");
      process.exit(1);
    }
    console.log(`[setup] Using Python ${sysPy.version} (${sysPy.command}) to create backend/.venv`);
    runOrExit("Creating Python virtual environment", sysPy.command, [...sysPy.args, "-m", "venv", VENV_DIR]);
    venvPython = findVenvPython();
    if (!venvPython) {
      console.error("[setup] ERROR: Virtual environment created, but Python executable was not found inside backend/.venv.");
      process.exit(1);
    }
  } else {
    console.log(`[setup] Reusing existing virtual environment: ${venvPython}`);
  }

  // 2. Install backend Python requirements
  if (!fs.existsSync(REQUIREMENTS_PATH)) {
    console.error(`[setup] ERROR: Missing ${REQUIREMENTS_PATH}`);
    process.exit(1);
  }
  runOrExit("Installing backend Python dependencies", venvPython, [
    "-m",
    "pip",
    "install",
    "-r",
    REQUIREMENTS_PATH,
  ]);

  // 3. Ensure synthetic demo fixtures exist (does not overwrite user DB)
  if (!fs.existsSync(SYNTHETIC_SAMPLE) && fs.existsSync(SYNTHETIC_SCRIPT)) {
    runOrExit("Generating seeded synthetic datasets (seed=42)", venvPython, [
      SYNTHETIC_SCRIPT,
      "--seed",
      "42",
    ]);
  }

  // 4. Install frontend dependencies
  const npmCmd = IS_WIN ? "npm.cmd" : "npm";
  runOrExit("Installing frontend npm packages", npmCmd, ["install"], {
    cwd: FRONTEND_DIR,
    shell: IS_WIN,
  });

  console.log("\n[setup] Setup complete!");
  console.log("[setup] Start both servers with: npm run dev");
  console.log("[setup] Run all tests with    : npm test");
  console.log("[setup] Note: Ollama is optional. FinPulse works fully offline without it.");
}

main();
