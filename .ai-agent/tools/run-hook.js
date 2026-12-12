#!/usr/bin/env node
// 跨平台钩子启动器：Mac/Linux 先 python3，Windows 先 python 与 py -3。
// 只换解释器，不改钩子的输入、输出与退出码。
const { spawnSync } = require("child_process");

const script = process.argv[2];
if (!script) {
  console.error("run-hook: 缺钩子脚本路径");
  process.exit(2);
}

const candidates = process.platform === "win32"
  ? [["python", [script]], ["py", ["-3", script]], ["python3", [script]]]
  : [["python3", [script]], ["python", [script]]];

for (const [cmd, args] of candidates) {
  const r = spawnSync(cmd, args, { stdio: "inherit" });
  if (r.error && r.error.code === "ENOENT") continue;
  if (r.error) {
    console.error(`run-hook: ${cmd} 起不来：${r.error.message}`);
    process.exit(1);
  }
  process.exit(r.status === null ? 1 : r.status);
}

console.error("run-hook: 找不到 python3、python 或 py -3");
process.exit(127);
