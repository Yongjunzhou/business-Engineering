#!/usr/bin/env node
/**
 * check-handoff —— 跨机接续门：工作区、未推提交、双远端、记忆索引、交付物跟踪
 *
 * 【为什么需要】
 * 「工作区干净」只证明没有未提交改动，不证明远端有这些改动。2026-12-11
 * 换机前把审查报告移进 90-设计、写了记忆，却没有提交推送；另一台机器停在
 * 1088d2d5，缺 9900b708 与审查报告，新对话无法开工。本脚本把「换机接续」
 * 从一句话变成一道可跑的闸：四组读数全过，才算可接续。
 *
 * 【适用场景】
 * 只在换一台电脑接着干活时使用；普通本机收工不强制跑。
 *
 * 【用法】
 *   node .ai-agent/tools/check-handoff.js
 *   node .ai-agent/tools/check-handoff.js --require <路径> [--require <路径>]
 *   node .ai-agent/tools/check-handoff.js --local-only
 *   node .ai-agent/tools/check-handoff.js --quiet
 *
 * 【判据】
 * 1. git status --porcelain 为空（未跟踪件也算不干净）
 * 2. HEAD 与 origin/<branch>、gitee/<branch> 相等；--local-only 跳过
 * 3. .claude/memory/MEMORY.md 的本地 .md 链接都能打开
 * 4. --require 路径存在、在仓库内、被 Git 跟踪、未被忽略
 *
 * 【退出码】0 过；1 有缺项；2 用法或 git 读取错误。
 */

'use strict';

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const REPO_ROOT = path.resolve(__dirname, '../..');
const MEMORY_INDEX = path.join(REPO_ROOT, '.claude', 'memory', 'MEMORY.md');
const QUIET = process.argv.includes('--quiet');
const LOCAL_ONLY = process.argv.includes('--local-only');

function git(args, allowFail = false) {
  try {
    return execFileSync('git', args, {
      cwd: REPO_ROOT,
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'pipe'],
    }).trim();
  } catch (err) {
    if (allowFail) return '';
    throw new Error(`git ${args.join(' ')} 失败：${String(err.stderr || err.message).trim()}`);
  }
}

function isIgnored(rel) {
  try {
    execFileSync('git', ['check-ignore', '-q', '--', rel], {
      cwd: REPO_ROOT,
      stdio: 'ignore',
    });
    return true;
  } catch (err) {
    return false;
  }
}

function parseArgs(argv) {
  const requires = [];
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--require') {
      const v = argv[++i];
      if (!v) throw new Error('--require 缺路径');
      requires.push(v);
    } else if (a === '--help' || a === '-h') {
      console.log('用法：node .ai-agent/tools/check-handoff.js [--require <路径>] [--local-only] [--quiet]');
      process.exit(0);
    } else if (a === '--local-only' || a === '--quiet') {
      // 已由顶层常量处理
    } else {
      throw new Error(`未知参数：${a}`);
    }
  }
  return requires;
}

function checkStatus(problems) {
  const out = git(['status', '--porcelain']);
  if (out) {
    const lines = out.split('\n').filter(Boolean);
    problems.push(`工作区不干净，${lines.length} 项：\n` + lines.map((l) => '    ' + l).join('\n'));
    return false;
  }
  return true;
}

function checkRemotes(problems) {
  const head = git(['rev-parse', 'HEAD']);
  const branch = git(['symbolic-ref', '--short', 'HEAD'], true) || 'master';
  const rows = [];
  for (const remote of ['origin', 'gitee']) {
    const out = git(['ls-remote', remote, `refs/heads/${branch}`], true);
    if (!out) {
      problems.push(`远端 ${remote} 读不到 refs/heads/${branch}`);
      rows.push(`${remote}=读不到`);
      continue;
    }
    const hash = out.split(/\s+/)[0];
    rows.push(`${remote}=${hash.slice(0, 12)}`);
    if (hash !== head) {
      problems.push(`远端 ${remote} 的 ${branch} 是 ${hash.slice(0, 12)}，本地 HEAD 是 ${head.slice(0, 12)}；先推送`);
    }
  }
  return { head, branch, rows };
}

function localLinks(mdPath) {
  const text = fs.readFileSync(mdPath, 'utf8');
  const out = [];
  const re = /\]\(([^)]+)\)/g;
  let m;
  while ((m = re.exec(text))) {
    let target = m[1].trim();
    if (!target || /^(https?:|mailto:|#)/i.test(target)) continue;
    target = target.split('#')[0];
    if (!target || !/\.md$/i.test(target)) continue;
    out.push({ target, p: path.resolve(path.dirname(mdPath), target) });
  }
  return out;
}

function checkMemory(problems) {
  if (!fs.existsSync(MEMORY_INDEX)) {
    problems.push(`缺记忆索引：${path.relative(REPO_ROOT, MEMORY_INDEX)}`);
    return { total: 0, missing: 0 };
  }
  const links = localLinks(MEMORY_INDEX);
  const missing = links.filter((x) => !fs.existsSync(x.p));
  for (const x of missing) problems.push(`记忆索引断链：${x.target}`);
  return { total: links.length, missing: missing.length };
}

function checkRequires(requires, problems) {
  const rows = [];
  for (const raw of requires) {
    const p = path.resolve(REPO_ROOT, raw);
    const rel = path.relative(REPO_ROOT, p).replace(/\\/g, '/');
    if (!fs.existsSync(p)) {
      problems.push(`交付物不存在：${rel}`);
      rows.push(`${rel}=缺`);
      continue;
    }
    if (rel.startsWith('..')) {
      problems.push(`交付物不在仓库内：${raw}`);
      rows.push(`${rel}=仓外`);
      continue;
    }
    const tracked = git(['ls-files', '--error-unmatch', '--', rel], true);
    if (!tracked) {
      problems.push(`交付物未被 Git 跟踪：${rel}`);
      rows.push(`${rel}=未跟踪`);
      continue;
    }
    if (isIgnored(rel)) {
      problems.push(`交付物被 .gitignore 忽略：${rel}`);
      rows.push(`${rel}=忽略`);
      continue;
    }
    rows.push(`${rel}=已跟踪`);
  }
  return rows;
}

function main() {
  let requires;
  try {
    requires = parseArgs(process.argv);
  } catch (err) {
    console.error(String(err.message));
    return 2;
  }

  let head;
  let branch;
  let remoteRows = [];
  try {
    head = git(['rev-parse', 'HEAD']);
    branch = git(['symbolic-ref', '--short', 'HEAD'], true) || 'master';
  } catch (err) {
    console.error(String(err.message));
    return 2;
  }

  const problems = [];
  checkStatus(problems);
  if (!LOCAL_ONLY) {
    try {
      remoteRows = checkRemotes(problems).rows;
    } catch (err) {
      console.error(String(err.message));
      return 2;
    }
  }
  const mem = checkMemory(problems);
  const reqRows = checkRequires(requires, problems);

  if (!QUIET) {
    console.log('跨机接续核对');
    console.log(`  本地：HEAD ${head}（${branch}）`);
    if (!LOCAL_ONLY) console.log(`  远端：${remoteRows.join('  ')}`);
    else console.log('  远端：跳过（--local-only）');
    console.log(`  记忆：MEMORY.md ${mem.total} 个本地链接，断链 ${mem.missing}`);
    if (reqRows.length) {
      console.log('  交付物：');
      for (const row of reqRows) console.log(`    - ${row}`);
    }
  }

  if (problems.length) {
    console.error(`\n未就绪，${problems.length} 项：`);
    for (const p of problems) console.error(`  - ${p}`);
    return 1;
  }

  if (!QUIET) console.log('\n可以换机接续：工作区干净、远端同哈希、记忆无断链、交付物可跟踪。');
  return 0;
}

process.exit(main());
