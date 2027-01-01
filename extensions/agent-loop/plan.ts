import { createHash } from 'node:crypto';

export const roles = ['worker', 'advisor', 'standards', 'spec'] as const;
export type Role = typeof roles[number];
export type Model = { model: string; effort: string };
export type Check = { label: string; argv: string[] };
export type Source = {
  number: number; title: string; body: string; comments: string[]; state: 'OPEN' | 'CLOSED';
  labels: string[]; blockers: number[]; specs: number[]; brief?: string;
};
export type Request = {
  repo: string; tickets: number[]; specs?: number[]; groups: Record<number, string>; localDependencies: boolean;
  base: string; branch: string; worktree: string; baseline: string; checks: Check[];
  roles: Record<Role, Model>;
  limits: { prompts: number; corrections: number; finalCorrections: number; reportRetries: number;
    consultations: number; decisions: number; timeoutMs: number; reusePercent: number; failures: number };
};
export type Plan = {
  request: Request; fingerprint: string; origin: string; sources: Record<number, Source>;
  order: number[]; dependencies: Record<number, number[]>; digest: string;
};

export function ensure(condition: unknown, message: string): asserts condition {
  if (!condition) throw new Error(message);
}
export const text = (value: unknown): value is string => typeof value === 'string' && !!value.trim() && !value.includes('\0');
export const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);
const number = (value: unknown): value is number => Number.isSafeInteger(value) && (value as number) > 0;
const numbers = (value: unknown): value is number[] => Array.isArray(value) && value.every(number);
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(v => typeof v === 'string');

export function digest(value: unknown): string {
  const canonical = JSON.stringify(value, (_key, item: unknown) => object(item)
    ? Object.fromEntries(Object.keys(item).sort().map(key => [key, item[key]])) : item);
  return createHash('sha256').update(canonical).digest('hex');
}

export function validateRequest(request: Request) {
  ensure(/^[\w.-]+\/[\w.-]+$/.test(request.repo) && /^[a-f0-9]{40,64}$/.test(request.base)
    && numbers(request.tickets) && request.tickets.length && new Set(request.tickets).size === request.tickets.length
    && (request.specs === undefined || numbers(request.specs))
    && typeof request.localDependencies === 'boolean' && object(request.groups)
    && Object.keys(request.groups).length === request.tickets.length && request.tickets.every(n => text(request.groups[n]))
    && text(request.baseline), 'Invalid repository, approved ticket selection, grouping or baseline');
  ensure(Array.isArray(request.checks) && request.checks.length
    && request.checks.every(c => object(c) && text(c.label) && Array.isArray(c.argv) && c.argv.length && c.argv.every(text)),
  'Verification requires explicit executable arguments');
  ensure(object(request.roles) && Object.keys(request.roles).length === roles.length && roles.every(role => {
    const model = request.roles[role];
    return object(model) && text(model.model) && model.model.includes('/') && text(model.effort);
  }), 'Expected an exact model and effort for every role');
  const keys = ['prompts', 'corrections', 'finalCorrections', 'reportRetries', 'consultations', 'decisions', 'timeoutMs', 'reusePercent', 'failures'] as const;
  ensure(object(request.limits) && Object.keys(request.limits).length === keys.length
    && keys.every(k => Number.isSafeInteger(request.limits[k]) && request.limits[k] >= 0)
    && request.limits.prompts && request.limits.timeoutMs && request.limits.timeoutMs <= 2_147_483_647
    && request.limits.failures && request.limits.reusePercent <= 100, 'Invalid execution limits');
}

export function normalizeSource(s: Source, issue: number): Source {
  ensure(object(s) && s.number === issue && text(s.title) && typeof s.body === 'string'
    && strings(s.comments) && strings(s.labels) && numbers(s.blockers) && numbers(s.specs)
    && (s.state === 'OPEN' || s.state === 'CLOSED') && (s.brief === undefined || text(s.brief)),
  `Invalid or missing source #${issue}`);
  return structuredClone({ ...s, brief: s.brief ?? s.comments.findLast(comment => /^## Agent Brief\s*$/m.test(comment)) });
}

export async function freeze(request: Request, read: (repo: string, issue: number) => Promise<Source>) {
  const sources: Record<number, Source> = {};
  async function get(issue: number) {
    if (sources[issue]) return sources[issue];
    return sources[issue] = normalizeSource(await read(request.repo, issue), issue);
  }
  const dependencies: Record<number, number[]> = {};
  const selected = new Set(request.tickets);
  for (const n of selected) {
    const s = await get(n);
    ensure(s.state === 'OPEN' && s.labels.includes('ready-for-agent'), `Check eligibility of #${n}`);
    const open = [];
    for (const blocker of new Set(s.blockers)) {
      if ((await get(blocker)).state === 'OPEN') open.push(blocker);
    }
    ensure(request.localDependencies || !open.some(b => selected.has(b)), 'Run-local dependencies require explicit opt-in');
    dependencies[n] = open;
    const seen = new Set([n]);
    const queue = [...s.specs, ...(request.specs ?? [])];
    for (const spec of queue) {
      if (seen.has(spec)) continue;
      seen.add(spec);
      queue.push(...(await get(spec)).specs);
    }
  }
  const order: number[] = [];
  const ready = new Set<number>();
  while (order.length < selected.size) {
    const next = request.tickets.find(n => !ready.has(n) && dependencies[n].every(b => !selected.has(b) || ready.has(b)));
    ensure(next !== undefined, 'Circular dependency');
    order.push(next);
    ready.add(next);
  }
  return { sources, dependencies, order };
}
