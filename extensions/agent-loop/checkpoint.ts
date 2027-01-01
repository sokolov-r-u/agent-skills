import { randomUUID } from 'node:crypto';
import { chmodSync, lstatSync, mkdirSync, realpathSync } from 'node:fs';
import { join } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { digest, ensure } from './plan.ts';
import { groupAlive } from './verification.ts';

// A transaction serializes ownership acquisition, including takeover from a dead PID.
// A reused PID is deliberately treated as live. No clock-based lock stealing.
export class Checkpoints<T extends { version: 1; checkGroup?: number }> {
  readonly directory: string;
  constructor(common: string) { this.directory = join(common, 'agent-loop-native-v1'); }

  inspect(id: string): T | undefined {
    const path = join(this.directory, 'runs.sqlite');
    if (!regularOrMissing(path)) return undefined;
    const db = this.open(true);
    try { return this.read(db, id); } finally { db.close(); }
  }
  async own<R>(body: (lease: { read(id: string): T | undefined; save(id: string, value: T): void }) => Promise<R>): Promise<R> {
    const db = this.open();
    const token = randomUUID();
    try {
      db.exec('BEGIN IMMEDIATE');
      try {
        const owner = db.prepare('SELECT pid FROM owner WHERE slot = 1').get();
        ensure(!owner || !alive(Number(owner.pid)), 'Another Controller owns this repository');
        for (const row of db.prepare("SELECT value FROM checkpoints WHERE json_extract(value, '$.value.checkGroup') IS NOT NULL").iterate()) {
          const group = this.decode(String(row.value)).checkGroup;
          ensure(group === undefined || !groupAlive(group), 'Previous verification process group may still be active');
        }
        db.prepare('INSERT OR REPLACE INTO owner VALUES (1, ?, ?)').run(process.pid, token);
        db.exec('COMMIT');
      } catch (error) { db.exec('ROLLBACK'); throw error; }
      try {
        return await body({
          read: id => this.read(db, id),
          save: (id, value) => {
            const result = db.prepare(`INSERT INTO checkpoints (id, value)
              SELECT ?, ? WHERE EXISTS (SELECT 1 FROM owner WHERE token = ?)
              ON CONFLICT(id) DO UPDATE SET value = excluded.value`).run(id, JSON.stringify({ value, checksum: digest(value) }), token);
            ensure(result.changes === 1, 'Controller no longer owns checkpoint');
          },
        });
      } finally { db.prepare('DELETE FROM owner WHERE token = ?').run(token); }
    } finally { db.close(); }
  }
  private open(readOnly = false) {
    if (!readOnly) mkdirSync(this.directory, { recursive: true, mode: 0o700 });
    ensure(realpathSync(this.directory) === this.directory, 'Checkpoint directory is redirected');
    const path = join(this.directory, 'runs.sqlite');
    regularOrMissing(path);
    const db = new DatabaseSync(path, { readOnly });
    try {
      db.exec('PRAGMA busy_timeout = 2000');
      if (!readOnly) {
        ensure(regularOrMissing(path), 'Checkpoint file disappeared');
        chmodSync(path, 0o600);
        db.exec(`PRAGMA synchronous = FULL;
          CREATE TABLE IF NOT EXISTS owner (slot INTEGER PRIMARY KEY CHECK (slot = 1), pid INTEGER, token TEXT);
          CREATE TABLE IF NOT EXISTS checkpoints (id TEXT PRIMARY KEY, value TEXT NOT NULL);`);
      }
      return db;
    } catch (error) { db.close(); throw error; }
  }
  private read(db: DatabaseSync, id: string): T | undefined {
    const row = db.prepare('SELECT value FROM checkpoints WHERE id = ?').get(id);
    return row && this.decode(String(row.value));
  }
  private decode(serialized: string) {
    const { value, checksum } = JSON.parse(serialized) as { value?: T; checksum?: string };
    ensure(value?.version === 1 && checksum === digest(value), 'Unsupported or damaged native checkpoint');
    return value;
  }
}

function regularOrMissing(path: string) {
  try {
    const stat = lstatSync(path);
    ensure(stat.isFile() && stat.nlink === 1, 'Checkpoint file is not a private regular file');
    return true;
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === 'ENOENT') return false;
    throw error;
  }
}

function alive(pid: number) {
  ensure(Number.isSafeInteger(pid) && pid > 0, 'Invalid checkpoint owner');
  try { process.kill(pid, 0); return true; }
  catch (error) { return (error as NodeJS.ErrnoException).code !== 'ESRCH'; }
}
