const { spawn } = require("child_process");
const path = require("path");

const root = path.resolve(__dirname, "..");
const python = path.join(root, ".venv", "Scripts", "python.exe");
const npm = process.platform === "win32" ? "npm.cmd" : "npm";

const api = spawn(python, ["-m", "uvicorn", "backend.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000"], {
  cwd: root,
  stdio: "inherit",
});
const web = spawn(npm, ["run", "dev"], {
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
