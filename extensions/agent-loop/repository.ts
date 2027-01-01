import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, lstatSync, realpathSync } from 'node:fs';
import { isAbsolute, resolve } from 'node:path';
import { ensure, type Plan } from './plan.ts';

// Do not inherit Git plumbing overrides (index, object store, worktree, config, etc.).
const env = { ...Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('GIT_'))),
  GIT_TERMINAL_PROMPT: '0', GIT_NO_REPLACE_OBJECTS: '1', GIT_LITERAL_PATHSPECS: '1' };
const gitOptions = ['-c', 'core.hooksPath=/dev/null', '-c', 'gc.auto=0', '-c', 'core.fsmonitor=false'];
export function git(cwd: string, ...args: string[]): string {
  return gitOutput(cwd, ...args).trimEnd();
}
export function gitOutput(cwd: string, ...args: string[]): string {
  return execFileSync('git', [...gitOptions, ...args], { cwd, env, encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'], timeout: 15_000 });
}

export class Repository {
  readonly root: string;
  readonly common: string;
  constructor(cwd: string) {
    this.root = realpathSync(git(cwd, 'rev-parse', '--show-toplevel'));
    this.common = realpathSync(git(cwd, 'rev-parse', '--path-format=absolute', '--git-common-dir'));
  }
  origin(repo: string) {
    const origin = git(this.root, 'remote', 'get-url', '--all', 'origin');
    const match = /^(?:https:\/\/github\.com\/|ssh:\/\/git@github\.com\/|git@github\.com:)([\w.-]+\/[\w.-]+)$/i.exec(origin.replace(/\.git$/, ''));
    ensure(match?.[1].toLowerCase() === repo.toLowerCase(), 'Origin does not match approved GitHub repository');
    return origin;
  }
  baseline(base: string, branch: string, worktree: string) {
    this.clean(this.root);
    ensure(git(this.root, 'rev-parse', 'HEAD') === base, 'Base HEAD changed');
    ensure(branch.startsWith('loop/') && git(this.root, 'check-ref-format', '--branch', branch) === branch,
      'Choose a new loop/ Integration Branch');
    ensure(!git(this.root, 'for-each-ref', '--format=%(refname)', `refs/heads/${branch}`), 'Integration Branch already exists');
    const top = resolve(worktree, '..');
    ensure(isAbsolute(worktree) && resolve(worktree) === worktree && realpathSync(top) === top
      && worktree !== this.root && !worktree.startsWith(`${this.root}/`) && !worktree.startsWith(`${this.common}/`)
      && !present(worktree), 'Choose a new absolute worktree outside the original checkout');
  }
  create(plan: Plan) {
    const { branch, worktree, base } = plan.request;
    this.baseline(base, branch, worktree);
    git(this.root, 'worktree', 'add', '-b', branch, '--', worktree, base);
    this.where(plan, base);
    this.clean(worktree);
  }
  recoverCreation(plan: Plan) {
    const { worktree, base } = plan.request;
    if (!present(worktree)) return this.create(plan);
    this.where(plan, base);
    this.clean(worktree);
  }
  where(plan: Plan, head?: string) {
    const { branch, worktree } = plan.request;
    ensure(realpathSync(worktree) === worktree && realpathSync(git(worktree, 'rev-parse', '--show-toplevel')) === worktree
      && realpathSync(git(worktree, 'rev-parse', '--path-format=absolute', '--git-common-dir')) === this.common
      && git(worktree, 'symbolic-ref', 'HEAD') === `refs/heads/${branch}`, 'Wrong Integration Branch or worktree');
    this.idle(worktree);
    const actual = git(worktree, 'rev-parse', 'HEAD');
    ensure(head === undefined || actual === head, 'Unexpected HEAD; edits preserved');
    return actual;
  }
  idle(cwd: string) {
    const markers = ['MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'rebase-merge', 'rebase-apply', 'sequencer', 'BISECT_START', 'index.lock'];
    const paths = git(cwd, 'rev-parse', ...markers.flatMap(marker => ['--git-path', marker])).split('\n');
    ensure(paths.length === markers.length && paths.every(path => !existsSync(resolve(cwd, path))), 'Git operation in progress');
  }
  clean(cwd: string) {
    this.idle(cwd);
    ensure(!git(cwd, 'status', '--porcelain', '--untracked-files=all', '--ignore-submodules=none'), 'Working changes; edits preserved');
  }
  tree(cwd: string) {
    this.idle(cwd);
    const entries = gitOutput(cwd, 'ls-files', '-v', '-z').split('\0');
    ensure(entries.every(entry => !entry || entry.startsWith('H ')), 'Index contains hidden or unmerged paths');
    ensure(!git(cwd, 'ls-files', '--others', '--exclude-standard')
      && spawnSync('git', [...gitOptions, 'diff', '--quiet', '--ignore-submodules=none'], { cwd, env, timeout: 15_000 }).status === 0,
    'Stage all candidate edits before review; edits preserved');
    return git(cwd, 'write-tree');
  }
  createCommit(plan: Plan, head: string, tree: string, subject: string) {
    this.where(plan, head);
    ensure(this.tree(plan.request.worktree) === tree, 'Reviewed tree changed');
    return git(plan.request.worktree, 'commit-tree', tree, '-p', head, '-m', subject);
  }
  deliver(plan: Plan, head: string, tree: string, subject: string, commit: string) {
    const { worktree, branch } = plan.request;
    this.where(plan, head);
    ensure(this.tree(worktree) === tree, 'Reviewed tree changed');
    this.verifyObject(worktree, commit, head, tree, subject);
    git(worktree, 'update-ref', '-m', subject, `refs/heads/${branch}`, commit, head);
  }
  verifyCommit(plan: Plan, head: string, tree: string, subject: string, expected: string) {
    const cwd = plan.request.worktree;
    const commit = this.where(plan);
    this.clean(cwd);
    ensure(commit === expected, 'HEAD does not match the authorized commit');
    this.verifyObject(cwd, commit, head, tree, subject);
    return commit;
  }
  private verifyObject(cwd: string, commit: string, head: string, tree: string, subject: string) {
    ensure(/^[a-f0-9]{40,64}$/.test(commit) && commit !== head
      && git(cwd, 'show', '-s', '--format=%P%n%T%n%s', commit) === `${head}\n${tree}\n${subject}`,
    'Invalid authorized commit object');
  }
}

function present(path: string) {
  try { lstatSync(path); return true; }
  catch (error) { if ((error as NodeJS.ErrnoException).code === 'ENOENT') return false; throw error; }
}
