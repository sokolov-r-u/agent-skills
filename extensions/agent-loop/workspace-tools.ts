import { lstatSync, realpathSync, unlinkSync, writeFileSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { ensure, text } from './plan.ts';
import { git, gitOutput } from './repository.ts';

function pathInTree(value: unknown): string {
  ensure(text(value) && !/[\\\x00-\x1f\x7f]/.test(value), 'Expected a repository-relative path');
  ensure(value.split('/').every(part => part && part !== '.' && part !== '..' && part.toLowerCase() !== '.git'),
    'Path must stay inside the worktree and outside Git metadata');
  return value;
}

export function trackedText(cwd: string, tree: string, value: unknown) {
  const path = pathInTree(value);
  ensure(/^[a-f0-9]{40,64}$/.test(tree), 'Expected a fixed Git tree');
  const entry = git(cwd, 'ls-tree', tree, '--', path);
  ensure(/^100(?:644|755) blob [a-f0-9]+\t/.test(entry), 'Not a regular tracked file');
  const result = gitOutput(cwd, 'show', `${tree}:${path}`);
  ensure(!result.includes('\0') && !result.includes('\ufffd'), 'Not a UTF-8 text file');
  return result;
}

export function stageText(cwd: string, value: unknown, content: unknown) {
  const path = pathInTree(value);
  ensure(content === null || (typeof content === 'string' && !content.includes('\0') && Buffer.byteLength(content) <= 128 * 1024),
    'Expected at most 128 KiB of text or null to delete');
  const target = join(cwd, path);
  const parent = dirname(target);
  ensure(realpathSync(parent) === parent && relative(cwd, target) === path, 'Parent directory must exist and must not be a symlink');
  let stat;
  try { stat = lstatSync(target); }
  catch (error) { if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error; }
  const tracked = git(cwd, 'ls-files', '--stage', '--', path);
  ensure(!tracked || /^100(?:644|755) [a-f0-9]+ 0\t[^\n]+$/.test(tracked), 'Not a regular stageable file');
  ensure(!stat || (stat.isFile() && stat.nlink === 1 && tracked), 'Cannot replace untracked files, links or non-regular files');
  if (content === null) {
    ensure(stat && tracked, 'Only tracked files can be deleted');
    unlinkSync(target);
  } else {
    writeFileSync(target, content, { flag: stat ? 'w' : 'wx' });
  }
  git(cwd, 'add', '--', path);
}
