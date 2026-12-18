#!/usr/bin/env node
/*
 * YourArchive MCP launcher.
 *
 * Stable entry point for DS Bot's capability config. The capability points at
 * this file (command: node) instead of a versioned install path, so moving or
 * reinstalling YourArchive does not break the MCP server.
 *
 * It looks for YourArchiveMCP.exe in this order:
 *   1. YOURARCHIVE_MCP                     explicit override
 *   2. YOURARCHIVE_HOME\YourArchiveMCP.exe
 *   3. per-user install location
 *   4. data-disk install location
 *   5. Program Files
 *   6. anywhere on PATH
 *
 * stdio is inherited rather than piped: the MCP client speaks JSON-RPC over
 * this process's stdin/stdout, so an extra copy would only add overhead and
 * risk mangling frames.
 */
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { delimiter, join } from 'node:path';

const EXE = 'YourArchiveMCP.exe';

/**
 * The desktop app writes its own installation folder on every start, so this
 * file knows exactly where it built from. Portable copies have no installer,
 * which is why the app records it rather than the setup program.
 */
function fromLocator() {
  const localAppData = process.env.LOCALAPPDATA;
  if (!localAppData) return null;
  const locator = join(localAppData, 'YourArchive', 'install.json');
  try {
    if (!existsSync(locator)) return null;
    const data = JSON.parse(readFileSync(locator, 'utf8'));
    const dir = data && data.install_dir;
    if (typeof dir === 'string' && dir) return join(dir, EXE);
  } catch {
    /* unreadable or stale record: fall through to scanning */
  }
  return null;
}

function candidates() {
  const list = [];
  // Explicit override first, then what the app recorded, then guessing.
  if (process.env.YOURARCHIVE_MCP) list.push(process.env.YOURARCHIVE_MCP);
  const recorded = fromLocator();
  if (recorded) list.push(recorded);
  if (process.env.YOURARCHIVE_HOME) list.push(join(process.env.YOURARCHIVE_HOME, EXE));

  const localAppData = process.env.LOCALAPPDATA;
  if (localAppData) {
    list.push(join(localAppData, 'Programs', 'YourArchive', EXE));
    list.push(join(localAppData, 'YourArchive', EXE));
  }

  for (const drive of ['D:', 'E:', 'F:']) {
    list.push(join(drive + '\\', 'YourArchive', EXE));
  }

  if (process.env.ProgramFiles) {
    list.push(join(process.env.ProgramFiles, 'YourArchive', EXE));
  }

  for (const entry of (process.env.PATH || '').split(delimiter)) {
    const trimmed = entry.trim();
    if (trimmed) list.push(join(trimmed, EXE));
  }
  return list;
}

function locate() {
  for (const path of candidates()) {
    try {
      if (existsSync(path)) return path;
    } catch {
      /* unreadable entry, keep looking */
    }
  }
  return null;
}

const exe = locate();

if (!exe) {
  // stdio MCP clients surface stderr; stdout stays reserved for JSON-RPC.
  process.stderr.write(
    '[yourarchive] 找不到 YourArchiveMCP.exe。\n' +
    '请安装 YourArchive，或设置环境变量 YOURARCHIVE_MCP 指向该文件。\n' +
    '已尝试的路径：\n' +
    candidates().map((p) => '  - ' + p).join('\n') + '\n'
  );
  process.exit(1);
}

process.stderr.write('[yourarchive] launching ' + exe + '\n');

const child = spawn(exe, process.argv.slice(2), { stdio: 'inherit', windowsHide: true });

child.on('error', (error) => {
  process.stderr.write('[yourarchive] 启动失败: ' + error.message + '\n');
  process.exit(1);
});

child.on('exit', (code, signal) => {
  process.exit(code === null ? (signal ? 1 : 0) : code);
});

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, () => {
    try {
      child.kill(signal);
    } catch {
      /* already gone */
    }
  });
}
