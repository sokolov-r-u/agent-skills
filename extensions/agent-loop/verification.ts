import { spawn } from 'node:child_process';
import { ensure, type Check } from './plan.ts';

export type CheckResult = { label: string; passed: boolean; durationMs: number };

// Only developer-approved argv reaches this boundary. No shell expansion or model commands.
export async function runChecks(checks: Check[], cwd: string, signal: AbortSignal, recordGroup: (pid?: number) => void) {
  const results: CheckResult[] = [];
  for (const { label, argv: [command, ...args] } of checks) {
    signal.throwIfAborted();
    const start = performance.now();
    const passed = await new Promise<boolean>((resolve, reject) => {
      const child = spawn(command, args, { cwd, stdio: 'ignore', detached: true });
      const kill = () => {
        if (!child.pid) return;
        try { process.kill(-child.pid, 'SIGKILL'); }
        catch (error) { if ((error as NodeJS.ErrnoException).code !== 'ESRCH') throw error; }
      };
      let cleanup: ReturnType<typeof setTimeout> | undefined;
      let poll: ReturnType<typeof setTimeout> | undefined;
      let settled = false;
      let failed = false;
      const finish = (error?: unknown, success = false) => {
        settled = true;
        clearTimeout(cleanup);
        clearTimeout(poll);
        signal.removeEventListener('abort', abort);
        if (error) reject(error); else resolve(success);
      };
      const abort = () => {
        try { kill(); } catch (error) { finish(error); return; }
        cleanup ??= setTimeout(() => finish(new Error('Verification did not confirm exit; process group remains quarantined')), 1500);
      };
      signal.addEventListener('abort', abort, { once: true });
      child.once('error', () => { failed = true; });
      child.once('close', (code: number | null) => {
        if (settled) return;
        abort(); // Stop tasks left in the approved command's process group.
        const confirmExit = () => {
          if (settled) return;
          try {
            if (child.pid && groupAlive(child.pid)) {
              poll = setTimeout(confirmExit, 25);
              return;
            }
            recordGroup();
            finish(undefined, !failed && code === 0);
          } catch (error) { finish(error); }
        };
        confirmExit();
      });
      try { recordGroup(child.pid); }
      catch (error) {
        try { kill(); } finally { finish(error); }
      }
      if (signal.aborted && !settled) abort();
    });
    signal.throwIfAborted();
    results.push({ label, passed, durationMs: Math.round(performance.now() - start) });
  }
  return results;
}

export function groupAlive(pid: number) {
  ensure(Number.isSafeInteger(pid) && pid > 0, 'Invalid verification process group');
  try { process.kill(-pid, 0); return true; }
  catch (error) { return (error as NodeJS.ErrnoException).code !== 'ESRCH'; }
}
