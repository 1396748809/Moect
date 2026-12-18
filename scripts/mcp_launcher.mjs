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
import { existsSync } from 'node:fs';
import { delimiter, join } from 'node:path';

const EXE = 'YourArchiveMCP.exe';

function candidates() {
  const list = [];
  if (process.env.YOURARCHIVE_MCP) list.push(process.env.YOURARCHIVE_MCP);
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
