import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const python = path.join(root, ".venv", "Scripts", "python.exe");
const next = path.join(root, "node_modules", "next", "dist", "bin", "next");

const api = spawn(python, ["-m", "uvicorn", "backend.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000"], {
  cwd: root,
  stdio: "inherit",
});
const web = spawn(process.execPath, [next, "dev"], {
  cwd: root,
  stdio: "inherit",
});

function stop() {
  api.kill();
  web.kill();
  process.exit();
}

process.on("SIGINT", stop);
process.on("SIGTERM", stop);
