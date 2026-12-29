import { spawnSync } from "node:child_process";
import path from "node:path";
import { BACKEND_DIR, PROJECT_ROOT, checkNodeVersion, findVenvPython } from "./lib/env.mjs";

checkNodeVersion();

const venvPython = findVenvPython();
if (!venvPython) {
  console.error("[test] ERROR: backend/.venv not found. Run `npm run setup` first.");
  process.exit(1);
}

const res = spawnSync(venvPython, ["-m", "pytest", path.join(BACKEND_DIR, "tests"), "-v"], {
  cwd: PROJECT_ROOT,
  stdio: "inherit",
  env: { ...process.env, PYTHONPATH: BACKEND_DIR },
});

if (res.error) {
  console.error(`[test] ERROR: ${res.error.message}`);
  process.exit(1);
}
process.exit(res.status ?? 1);
