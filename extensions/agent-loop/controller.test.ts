import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test, type TestContext } from 'node:test';
import { AgentLoop, type Assignment, type Host, type Request, type Session, type Source } from './controller.ts';

function fixture(t: TestContext) {
  const root = realpathSync(mkdtempSync(join(tmpdir(), 'agent-loop-test-')));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const cwd = join(root, 'repo');
  function git(args: string[], at = cwd) {
    return execFileSync('git', ['-C', at, ...args], { encoding: 'utf8' }).trim();
  }
  git(['init', '-q', '-b', 'main', cwd], root);
  git(['config', 'user.name', 'Synthetic']);
  git(['config', 'user.email', 'synthetic@example.invalid']);
  git(['commit', '-qm', 'base', '--allow-empty']);
  git(['remote', 'add', 'origin', 'https://github.com/test/disposable.git']);
  const sources = new Map<number, Source>([1, 2, 3].map(number => [number, {
    number, title: `Issue ${number}`, body: 'Synthetic requirement', comments: [], state: 'OPEN',
    labels: ['ready-for-agent'], blockers: [], specs: [],
  }]));
  const request: Request = {
    repo: 'test/disposable', tickets: [1, 2], groups: { 1: 'A', 2: 'B' }, localDependencies: true,
    base: git(['rev-parse', 'HEAD']), branch: 'loop/test', worktree: join(root, 'run'),
    baseline: 'synthetic baseline passed', checks: [{ label: 'offline check', argv: [process.execPath, '-e', 'process.exit(0)'] }],
    roles: { worker: { model: 'fake/synthetic', effort: 'off' }, advisor: { model: 'fake/synthetic', effort: 'off' },
      standards: { model: 'fake/synthetic', effort: 'off' }, spec: { model: 'fake/synthetic', effort: 'off' } },
    limits: { prompts: 30, corrections: 1, finalCorrections: 1, reportRetries: 1, consultations: 2,
      decisions: 2, timeoutMs: 60_000, reusePercent: 45, failures: 2 },
  };
  const calls: string[] = [];
  const host: Host = {
    fingerprint: 'offline-test-v1',
    async source(repo, number) { assert.equal(repo, request.repo); return structuredClone(sources.get(number)!); },
    async available() { return true; },
    async open(role) { calls.push(role); throw new Error('unexpected dispatch'); },
  };
  return { root, cwd, git, sources, request, calls, host, loop: new AgentLoop(cwd, host) };
}
const binding = ({ id, role, ticket, mode, tree }: Assignment) => ({ id, role, ticket, mode, tree });
test('approved order is stable, dependency-aware and bound to frozen sources', async (t: TestContext) => {
  const f = fixture(t);
  f.sources.get(1)!.blockers.push(2);
  f.sources.get(1)!.specs.push(3);
  f.sources.get(3)!.comments.push('## Agent Brief\nOlder requirement', '## Agent Brief\nVerify the requirement');
  const plan = await f.loop.prepare(f.request);
  assert.deepEqual(plan.order, [2, 1]);
  assert.equal(plan.sources[3].comments[0], '## Agent Brief\nOlder requirement');
  assert.equal(plan.sources[3].brief, '## Agent Brief\nVerify the requirement');
  const noDependencies = { ...f.request, tickets: [2, 1] };
  assert.notEqual((await f.loop.prepare(noDependencies)).digest, plan.digest);
  await assert.rejects(() => f.loop.start(plan, 'wrong digest'), /approval/i);
  f.sources.get(3)!.comments.push('New requirement');
  await assert.rejects(() => f.loop.start(plan, plan.digest), /source.*changed/i);
  assert.deepEqual(f.calls, []);
  assert.equal(f.git(['branch', '--list', 'loop/test']), '');
});

function sessions(f: ReturnType<typeof fixture>, script: Session['prompt'], close: Session['close'] = () => {}) {
  const dispatch: Array<{ id: string; ticket: number | 'final'; role: string; mode: string }> = [];
  f.host.open = async role => {
    const id = `${role}-${f.calls.push(role)}`;
    return { id, contextPercent: () => 10, close, async prompt(a, tools, signal) {
      dispatch.push({ id, ticket: a.ticket, role, mode: a.mode });
      await script(a, tools, signal);
    } };
  };
  return dispatch;
}

const accepted = { outcome: 'reviewed', evidence: 'Inspected the immutable candidate', tests: 'Reviewed the executable check', checks: 'Inspected Controller result', required: [] };
function stage(f: ReturnType<typeof fixture>, file: string, value: string) {
  writeFileSync(join(f.request.worktree, file), value);
  f.git(['add', '--', file], f.request.worktree);
}

const technicalQuestion = {
  category: 'technical', questions: ['How to verify?', 'Which evidence is stable?'], evidence: 'Inspected the frozen fixture',
  alternatives: ['Read the staged file', 'Check the base'], recommendation: 'Read the staged file', consequences: 'Test observes the bound tree',
};

const technicalAdvice = { outcome: 'advised', evidence: 'The file contains the fixture',
  recommendation: technicalQuestion.recommendation, alternatives: technicalQuestion.alternatives, consequences: 'Check the exact tree' };
const technicalChoice = { choice: 'Check the base', evidence: 'Base already verifies this invariant',
  alternatives: technicalQuestion.alternatives, consequences: 'No additional work', outcome: 'Verified in base' };

test('related tickets reuse one read-only Advisor and preserve an evidenced disagreement', async (t: TestContext) => {
  const f = fixture(t);
  f.request.groups[2] = 'A';
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role !== 'worker') {
      assert.deepEqual(Object.keys(tools), ['submit']);
      if (a.role !== 'advisor') {
        assert.equal(a.advisory, undefined);
        return tools.submit({ ...binding(a), ...accepted });
      }
      assert.deepEqual(a.advisory?.consultation.request, technicalQuestion);
      if (a.ticket === 2) assert.equal(a.advisory?.history[0].resolution?.choice, 'Check the base');
      return tools.submit({ ...binding(a), ...technicalAdvice });
    }
    const advice = await tools.askAdvisor!({ ...binding(a), ...technicalQuestion });
    assert.equal(advice.status, 'advised');
    await assert.rejects(() => tools.requestReview!({ ...binding(a), outcome: 'satisfied', evidence: 'Premature' }), /record.*decision/i);
    tools.recordDecision!({ ...binding(a), ...technicalChoice, consultationId: advice.id, affectedTickets: [a.ticket] });
    tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'Requirement already met' });
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.equal(new Set(dispatch.filter(d => d.role === 'advisor').map(d => d.id)).size, 1);
  assert.equal(result.consultationLog?.length, 2);
  const first = f.loop.inspect(plan.digest)?.consultationLog?.[0];
  assert.equal(first?.advice?.recommendation, 'Read the staged file');
  assert.deepEqual(first?.resolution?.rejected, ['Read the staged file']);
  assert.deepEqual(first?.resolution?.affectedTickets, [1]);
  assert.equal(first?.resolution?.outcome, 'Verified in base');
});

test('related Worker reuse, independent reviews and bounded corrections deliver in approved order', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets.push(3);
  f.request.groups[3] = 'A';
  f.sources.get(3)!.blockers.push(1, 2);
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role === 'advisor') return tools.submit({ ...binding(a), ...technicalAdvice });
    if (a.role !== 'worker') {
      assert.equal(tools.requestReview, undefined);
      assert.equal(tools.askAdvisor, undefined);
      if (a.ticket === 1 && a.role === 'spec' && a.round === 0) {
        return tools.submit({ ...binding(a), ...accepted, required: ['Fix the candidate'] });
      }
      return tools.submit({ ...binding(a), ...accepted });
    }
    if (a.ticket === 2) return tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'Already present in base' });
    if (!a.findings.length) {
      const reply = await tools.askAdvisor!({ ...binding(a), ...technicalQuestion });
      assert.equal(reply.status, 'advised');
      tools.recordDecision!({ ...binding(a), ...technicalChoice, consultationId: reply.id, affectedTickets: [a.ticket] });
    }
    stage(f, `${a.ticket}.txt`, a.findings.length ? 'corrected' : 'first');
    const findings = await tools.requestReview!({ ...binding(a), outcome: 'ready', evidence: 'Staged candidate' });
    assert.deepEqual(findings, a.ticket === 1 && !a.findings.length ? ['Fix the candidate'] : []);
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.deepEqual(result.outcomes.map(o => o.state), ['integrated', 'satisfied', 'integrated', 'verified']);
  assert.deepEqual(dispatch.filter(d => d.role === 'worker').map(d => d.ticket), [1, 1, 2, 3]);
  const workers = dispatch.filter(d => d.role === 'worker').map(d => d.id);
  assert.equal(workers[0], workers[1]);
  assert.equal(workers[0], workers[3]);
  assert.notEqual(workers[0], workers[2]);
  assert.equal(f.calls.filter(r => r === 'advisor').length, 1);
  assert.equal(new Set(dispatch.filter(d => ['spec', 'standards'].includes(d.role)).map(d => d.id)).size, 10);
  assert.equal(f.git(['rev-list', '--count', `${f.request.base}..HEAD`], f.request.worktree), '2');
  assert.equal(f.git(['rev-parse', 'HEAD']), f.request.base);
  assert.equal(f.git(['remote', 'get-url', 'origin']), 'https://github.com/test/disposable.git');
});

test('a Run that decides independently never opens an Advisor', async (t: TestContext) => {
  const f = fixture(t);
  sessions(f, async (a, tools) => {
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    tools.recordDecision!({ ...binding(a), ...technicalChoice, affectedTickets: [a.ticket] });
    tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'Already present in base' });
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.ok(!f.calls.includes('advisor'));
  assert.deepEqual(result.workerChoices?.map(c => c.ticket), [1, 2]);
});

test('a lost Advisor is replaced on the same approved model with durable related evidence', async (t: TestContext) => {
  const f = fixture(t);
  f.request.groups[2] = 'A';
  let lost = false;
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role === 'advisor') {
      if (a.ticket === 2) {
        assert.equal(a.advisory?.history[0].resolution?.outcome, 'Verified in base');
        assert.equal(a.advisory?.history[0].advice?.recommendation, technicalAdvice.recommendation);
        if (!lost) { lost = true; throw new Error('SDK session lost'); }
      }
      return tools.submit({ ...binding(a), ...technicalAdvice });
    }
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    const reply = await tools.askAdvisor!({ ...binding(a), ...technicalQuestion });
    tools.recordDecision!({ ...binding(a), ...technicalChoice, consultationId: reply.id, affectedTickets: [a.ticket] });
    tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'Verified in base' });
  });
  const open = f.host.open;
  f.host.open = async (role, choice, ...rest) => {
    if (role === 'advisor') assert.deepEqual(choice, f.request.roles.advisor);
    return open(role, choice, ...rest);
  };
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  const advisor = dispatch.filter(d => d.role === 'advisor');
  assert.equal(advisor.length, 3);
  assert.equal(advisor[0].id, advisor[1].id);
  assert.notEqual(advisor[1].id, advisor[2].id);
  assert.equal(result.consultationLog?.length, 2);
});

test('a stale Advisor is retired before dispatch and its replacement sees the decision log', async (t: TestContext) => {
  const f = fixture(t);
  f.request.groups[2] = 'A';
  let stale = false;
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role === 'advisor') {
      if (a.ticket === 2) assert.equal(a.advisory?.history[0].resolution?.choice, technicalChoice.choice);
      return tools.submit({ ...binding(a), ...technicalAdvice });
    }
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    const reply = await tools.askAdvisor!({ ...binding(a), ...technicalQuestion });
    tools.recordDecision!({ ...binding(a), ...technicalChoice, consultationId: reply.id, affectedTickets: [a.ticket] });
    stale = true;
    tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'Verified in base' });
  });
  const open = f.host.open;
  let firstAdvisor: string | undefined;
  f.host.open = async (...args) => {
    const session = await open(...args);
    if (args[0] !== 'advisor') return session;
    firstAdvisor ??= session.id;
    return { ...session, contextPercent: () => stale && session.id === firstAdvisor ? null : 10 };
  };
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.equal(new Set(dispatch.filter(d => d.role === 'advisor').map(d => d.id)).size, 2);
});

test('clarification stays in the same consultation and the third batch cannot dispatch', async (t: TestContext) => {
  const f = fixture(t);
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role === 'advisor') {
      const c = a.advisory!.consultation;
      if (!a.advisory!.history.length && !c.clarification) {
        return tools.submit({ ...binding(a), outcome: 'clarify', question: 'Which fixture?', evidence: 'Two fixtures exist' });
      }
      if (!a.advisory!.history.length) assert.equal(c.clarification?.answer, 'The fixture in the frozen tree');
      return tools.submit({ ...binding(a), ...technicalAdvice });
    }
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    if (a.ticket === 1) {
      const ask = tools.askAdvisor!;
      const initial = await ask({ ...binding(a), ...technicalQuestion });
      assert.equal(initial.status, 'clarification');
      assert.throws(() => tools.changeCandidate!(() => assert.fail('pending advice did not fence the tree')), /Candidate is bound/);
      await assert.rejects(() => ask({ ...binding(a), consultationId: 'stale', clarification: 'Wrong batch' }), /No matching clarification/);
      const answer = { ...binding(a), consultationId: initial.id, clarification: 'The fixture in the frozen tree' };
      const advice = await ask(answer);
      assert.equal(advice.id, initial.id);
      await assert.rejects(() => ask(answer), /clarification cap exhausted/);
      tools.recordDecision!({ ...binding(a), ...technicalChoice, consultationId: advice.id, affectedTickets: [1] });
      const second = await ask({ ...binding(a), ...technicalQuestion });
      tools.recordDecision!({ ...binding(a), ...technicalChoice, consultationId: second.id, affectedTickets: [1] });
      await assert.rejects(() => ask({ ...binding(a), ...technicalQuestion }), /consultation cap exhausted/);
    }
    tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'Verified in base' });
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.equal(dispatch.filter(d => d.role === 'advisor').length, 3);
  assert.equal(result.consultationLog?.length, 2);
});

test('an unresolved dispute pauses and only a bound developer decision can resolve it', async (t: TestContext) => {
  const f = fixture(t);
  sessions(f, async (a, tools) => {
    if (a.role === 'advisor') return tools.submit({ ...binding(a), ...technicalAdvice });
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    if (a.ticket === 1 && !a.decisions.length) {
      const advice = await tools.askAdvisor!({ ...binding(a), ...technicalQuestion });
      return tools.submit({ ...binding(a), outcome: 'dispute', consultationId: advice.id, question: 'Which verification approach should prevail?',
        alternatives: [technicalChoice.choice, 'Defer the verification'], evidence: 'The sources disagree about the stable invariant',
        recommendation: technicalChoice.choice, consequences: technicalQuestion.consequences });
    }
    tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'Verified in base' });
  });
  const plan = await f.loop.prepare(f.request);
  const paused = await f.loop.start(plan, plan.digest);
  assert.equal(paused.phase, 'paused', paused.reason);
  assert.equal(paused.outcomes.length, 0);
  await assert.rejects(() => f.loop.resume(plan.digest, plan.digest), /matching developer decision/);
  const result = await f.loop.resume(plan.digest, plan.digest, { id: paused.active!.question!.id, choice: technicalChoice.choice, reason: 'Stable invariant' });
  assert.equal(result.phase, 'completed', result.reason);
  assert.equal(result.consultationLog?.[0].resolution?.by, 'developer');
  assert.deepEqual(result.consultationLog?.[0].resolution?.rejected, ['Defer the verification']);
});

test('material decisions bypass the Advisor, fence the Worker and cannot resume the old plan', async (t: TestContext) => {
  const f = fixture(t);
  const dispatch = sessions(f, async (a, tools) => {
    assert.equal(a.role, 'worker');
    const reply = await tools.askAdvisor!({ ...binding(a), ...technicalQuestion, category: 'access' });
    assert.equal(reply.status, 'human-required');
    assert.throws(() => tools.changeCandidate!(() => assert.fail('edit was allowed')), /No edits authorized/);
    await assert.rejects(() => tools.requestReview!({ ...binding(a), outcome: 'satisfied', evidence: 'Not authorized' }), /assignment binding/);
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'paused', result.reason);
  assert.deepEqual(dispatch.map(d => d.role), ['worker']);
  const question = result.active!.question!;
  await assert.rejects(() => f.loop.resume(plan.digest, plan.digest, { id: question.id, choice: question.recommendation, reason: 'Approve' }), /revised approved plan/);
});

test('lost commit response is reconciled once, restoring Advisor evidence without replaying edits', async (t: TestContext) => {
  const f = fixture(t);
  f.request.groups[2] = 'A';
  let lost = false;
  f.host.afterCommit = () => { if (!lost) { lost = true; throw new Error('lost acknowledgement'); } };
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role === 'advisor') {
      if (a.ticket === 2) assert.equal(a.advisory?.history[0].resolution?.choice, technicalChoice.choice);
      return tools.submit({ ...binding(a), ...technicalAdvice });
    }
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    if (a.mode === 'work') {
      const reply = await tools.askAdvisor!({ ...binding(a), ...technicalQuestion });
      tools.recordDecision!({ ...binding(a), ...technicalChoice, consultationId: reply.id, affectedTickets: [a.ticket] });
      if (a.ticket === 2) return tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'Already satisfied' });
      stage(f, 'one', 'one candidate');
      return;
    }
    assert.equal(a.mode, 'report-only');
    assert.equal(tools.requestReview, undefined);
    tools.submit({ ...binding(a), outcome: 'ready', evidence: 'Recovered report only' });
  });
  const plan = await f.loop.prepare(f.request);
  assert.equal((await f.loop.start(plan, plan.digest)).phase, 'interrupted');
  assert.ok(existsSync(join(f.request.worktree, 'one')));
  assert.equal((await new AgentLoop(f.cwd, f.host).resume(plan.digest, plan.digest)).phase, 'completed');
  assert.equal(f.git(['rev-list', '--count', `${f.request.base}..HEAD`], f.request.worktree), '1');
  assert.deepEqual(dispatch.filter(d => d.ticket === 1 && d.role === 'worker').map(d => d.mode), ['work', 'report-only']);
  assert.equal(new Set(dispatch.filter(d => d.role === 'advisor').map(d => d.id)).size, 2);
});

test('cycle, missing source and internal dependencies without opt-in never dispatch', async (t: TestContext) => {
  const f = fixture(t);
  f.sources.get(1)!.blockers.push(2);
  f.sources.get(2)!.blockers.push(1);
  await assert.rejects(() => f.loop.prepare({ ...f.request, localDependencies: false }), /explicit opt-in/);
  await assert.rejects(() => f.loop.prepare(f.request), /Circular dependency/);
  await assert.rejects(() => f.loop.prepare({ ...f.request, tickets: [5], groups: { 5: 'x' } }), /source #5/i);
  await assert.rejects(() => f.loop.prepare({ ...f.request, repo: 'other/disposable' }), /Origin does not match/);
  writeFileSync(join(f.cwd, 'my-untracked-file'), 'personal work');
  await assert.rejects(() => f.loop.prepare(f.request), /Working changes/);
  assert.equal(readFileSync(join(f.cwd, 'my-untracked-file'), 'utf8'), 'personal work');
  assert.deepEqual(f.calls, []);
});

test('an external blocker leaves an independent ticket eligible; a reopened blocker invalidates approval', async (t: TestContext) => {
  const f = fixture(t);
  f.sources.get(1)!.blockers.push(3);
  f.sources.get(3)!.state = 'CLOSED';
  const old = await f.loop.prepare(f.request);
  f.sources.get(3)!.state = 'OPEN';
  await assert.rejects(() => f.loop.start(old, old.digest), /Source #3 changed/);
  const dispatch = sessions(f, async (a, tools) => {
    tools.submit({ ...binding(a), ...(a.role === 'worker' ? { outcome: 'satisfied', evidence: 'Existing behavior' } : accepted) });
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'partial', result.reason);
  assert.deepEqual(dispatch.filter(d => d.role === 'worker').map(d => d.ticket), [2]);
  assert.equal(f.git(['rev-parse', 'HEAD'], f.request.worktree), f.request.base);
});

test('stale, malformed and missing review evidence never authorize a commit; retry only failed axis', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  let first = true;
  let stale = '';
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role === 'worker') {
      stage(f, 'candidate', 'not approved');
      assert.throws(() => tools.submit({ ...binding(a), outcome: 'committed', evidence: 'fake' }), /Malformed structured result/);
      return tools.submit({ ...binding(a), outcome: 'ready', evidence: 'staged' });
    }
    if (a.role === 'standards') return tools.submit({ ...binding(a), ...accepted });
    if (first) {
      first = false; stale = a.id;
      assert.throws(() => tools.submit({ ...binding(a), ...accepted, evidence: ' ' }), /Malformed structured result/);
      return;
    }
    assert.throws(() => tools.submit({ ...binding(a), ...accepted, id: stale }), /Stale or malformed/);
    assert.throws(() => tools.submit({ ...binding(a), ...accepted, evidence: [] }), /Malformed structured result/);
    assert.throws(() => tools.submit({ ...binding(a), ...accepted, tests: ' ' }), /Malformed structured result/);
    assert.throws(() => tools.submit({ ...binding(a), ...accepted, tree: f.request.base }), /Stale or malformed/);
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'interrupted');
  assert.match(result.reason ?? '', /report retries exhausted/);
  assert.equal(dispatch.filter(d => d.role === 'standards').length, 1);
  assert.equal(dispatch.filter(d => d.role === 'spec').length, 2);
  const resumed = await f.loop.resume(plan.digest, plan.digest);
  assert.equal(resumed.prompts, result.prompts);
  assert.equal(f.git(['rev-parse', 'HEAD'], f.request.worktree), f.request.base);
  assert.equal(readFileSync(join(f.request.worktree, 'candidate'), 'utf8'), 'not approved');
});

test('pause revokes accepted result; other Controller is excluded and resume rechecks frozen sources', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  const submitted = Promise.withResolvers<void>();
  const dispatch = sessions(f, async (a, tools, signal) => {
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    if (a.mode === 'report-only') return tools.submit({ ...binding(a), outcome: 'ready', evidence: 'reconciled report' });
    stage(f, 'candidate', 'preserve across pause');
    tools.submit({ ...binding(a), outcome: 'ready', evidence: 'tentative report' });
    submitted.resolve();
    await new Promise<void>(resolve => signal.addEventListener('abort', () => resolve(), { once: true }));
    assert.throws(() => tools.submit({ ...binding(a), outcome: 'ready', evidence: 'late report' }), /Stale/);
  });
  const plan = await f.loop.prepare(f.request);
  const run = f.loop.start(plan, plan.digest);
  await submitted.promise;
  const observer = new AgentLoop(f.cwd, f.host);
  assert.equal(observer.status(plan.digest)?.phase, 'running');
  await assert.rejects(() => observer.resume(plan.digest, plan.digest), /Another Controller owns/);
  assert.equal(f.loop.interrupt('paused'), true);
  assert.equal((await run).phase, 'paused');
  assert.equal(readFileSync(join(f.request.worktree, 'candidate'), 'utf8'), 'preserve across pause');
  assert.equal(f.git(['rev-parse', 'HEAD'], f.request.worktree), f.request.base);
  f.sources.get(1)!.comments.push('Material change');
  await assert.rejects(() => observer.resume(plan.digest, plan.digest), /Source #1 changed/);
  f.sources.get(1)!.comments.pop();
  assert.equal((await observer.resume(plan.digest, plan.digest)).phase, 'completed');
  assert.deepEqual(dispatch.filter(d => d.role === 'worker').map(d => d.mode), ['work', 'report-only']);
});

test('an unavailable approved model or exhausted prompt cap never dispatches another role', async (t: TestContext) => {
  const f = fixture(t);
  f.host.available = async role => role !== 'spec';
  await assert.rejects(() => f.loop.prepare(f.request), /model unavailable for spec/);
  f.host.available = async () => true;
  f.request.limits.prompts = 1;
  const dispatch = sessions(f, async () => { stage(f, 'preserved', 'no result'); });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.match(result.reason ?? '', /prompt cap exhausted/);
  assert.equal(dispatch.length, 1);
  assert.equal(result.prompts, 1);
});

test('a human decision is assignment-bound and persisted; cancellation cannot be resumed', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  const held = Promise.withResolvers<void>();
  let stopping = false;
  sessions(f, async (a, tools, signal) => {
    if (!a.decisions.length) {
      return tools.submit({ ...binding(a), outcome: 'decision', evidence: 'Two valid approaches', question: 'Choose one', alternatives: ['a', 'b'],
        consequences: 'Choice b adds a check', recommendation: 'b' });
    }
    assert.equal(a.decisions[0].choice, 'b');
    assert.equal(a.decisions[0].consequences, 'Choice b adds a check');
    stage(f, 'cancelled', 'do not discard');
    stopping = true;
    held.resolve();
    await new Promise<void>(resolve => signal.addEventListener('abort', () => resolve(), { once: true }));
  }, () => { if (stopping) throw new Error('synthetic close failure'); });
  const plan = await f.loop.prepare(f.request);
  const paused = await f.loop.start(plan, plan.digest);
  assert.equal(paused.phase, 'paused');
  const id = paused.active?.question?.id ?? '';
  await assert.rejects(() => f.loop.resume(plan.digest, plan.digest, { id: 'stale', choice: 'b', reason: 'wrong assignment' }), /matching developer decision/);
  const run = f.loop.resume(plan.digest, plan.digest, { id, choice: 'b', reason: 'approved alternative' });
  await held.promise;
  assert.equal(f.loop.interrupt('stopped'), true);
  assert.equal((await run).phase, 'stopped');
  await assert.rejects(() => f.loop.resume(plan.digest, plan.digest), /not resumable/);
  assert.equal(readFileSync(join(f.request.worktree, 'cancelled'), 'utf8'), 'do not discard');
});

test('failed final verification requires independently reviewed correction and recovers its commit once', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  f.request.checks[0].argv = [process.execPath, '-e', `
    const {execFileSync} = require('node:child_process');
    const {readFileSync} = require('node:fs');
    const head = execFileSync('git', ['rev-parse', 'HEAD']).toString().trim();
    if (head !== '${f.request.base}') process.exitCode = readFileSync('result', 'utf8') === 'fixed' ? 0 : 1;
  `];
  let deliveries = 0;
  f.host.afterCommit = () => { if (++deliveries === 2) throw new Error('lost final acknowledgement'); };
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    if (a.ticket === 'final') {
      assert.deepEqual(a.findings, ['Failed check: offline check']);
      assert.equal(a.base, f.request.base);
    }
    stage(f, 'result', a.ticket === 1 ? 'original' : 'fixed');
    tools.submit({ ...binding(a), outcome: 'ready', evidence: 'candidate staged' });
  });
  const plan = await f.loop.prepare(f.request);
  assert.equal((await f.loop.start(plan, plan.digest)).phase, 'interrupted');
  const result = await f.loop.resume(plan.digest, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.deepEqual(dispatch.filter(d => d.ticket === 'final').map(d => d.role).sort(), ['spec', 'standards', 'worker']);
  assert.equal(deliveries, 2);
  assert.equal(result.integratedVerification?.commit, result.head);
  assert.ok(result.integratedVerification?.checks.every(check => check.passed));
  assert.equal(f.git(['rev-list', '--count', `${f.request.base}..HEAD`], f.request.worktree), '2');
});

test('a rejected work outcome is reconciled by a report without replaying edits', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    if (a.mode === 'work') {
      stage(f, 'candidate', 'staged work');
      return tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'wrong outcome' });
    }
    tools.submit({ ...binding(a), outcome: 'ready', evidence: 'corrected report' });
  });
  const plan = await f.loop.prepare(f.request);
  const interrupted = await f.loop.start(plan, plan.digest);
  assert.match(interrupted.reason ?? '', /does not match Git evidence/);
  assert.equal((await f.loop.resume(plan.digest, plan.digest)).phase, 'completed');
  assert.deepEqual(dispatch.filter(d => d.role === 'worker').map(d => d.mode), ['work', 'report-only']);
});

test('session failure preserves unfinished edits and does not retry in progress Git operations', async (t: TestContext) => {
  const f = fixture(t);
  const dispatch = sessions(f, async () => {
    stage(f, 'incomplete', 'unpublished');
    const marker = f.git(['rev-parse', '--path-format=absolute', '--git-path', 'MERGE_HEAD'], f.request.worktree);
    writeFileSync(marker, f.request.base);
    throw new Error('synthetic quota failure with private context');
  });
  const plan = await f.loop.prepare(f.request);
  const interrupted = await f.loop.start(plan, plan.digest);
  assert.equal(interrupted.phase, 'interrupted');
  assert.match(interrupted.reason ?? '', /Pi worker prompt failed/);
  assert.doesNotMatch(interrupted.reason ?? '', /private context/);
  assert.equal((await f.loop.resume(plan.digest, plan.digest)).phase, 'interrupted');
  assert.equal(dispatch.length, 1);
  assert.equal(readFileSync(join(f.request.worktree, 'incomplete'), 'utf8'), 'unpublished');
});

test('externally staged interrupted edits require explicit tree adoption and fresh review', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    if (a.mode === 'work') {
      writeFileSync(join(f.request.worktree, 'candidate'), 'not yet staged');
      throw new Error('SDK unavailable');
    }
    tools.submit({ ...binding(a), outcome: 'ready', evidence: 'developer staged interrupted work' });
  });
  const plan = await f.loop.prepare(f.request);
  assert.equal((await f.loop.start(plan, plan.digest)).phase, 'interrupted');
  f.git(['add', '--', 'candidate'], f.request.worktree);
  assert.equal((await f.loop.resume(plan.digest, plan.digest)).phase, 'interrupted');
  assert.equal(dispatch.length, 1);
  const tree = f.git(['write-tree'], f.request.worktree);
  await assert.rejects(() => f.loop.resume(plan.digest, plan.digest, undefined, f.request.base), /does not match Git/);
  assert.equal((await f.loop.resume(plan.digest, plan.digest, undefined, tree)).phase, 'completed');
  assert.deepEqual(dispatch.filter(d => d.role === 'worker').map(d => d.mode), ['work', 'report-only']);
});

test('changed tree and exhausted corrections prevent commit authorization', async (t: TestContext) => {
  for (const kind of ['tree changed', 'corrections exhausted']) {
    const f = fixture(t);
    f.request.limits.corrections = 0;
    sessions(f, async (a, tools) => {
      if (a.role === 'worker') {
        stage(f, 'candidate', 'submitted');
        tools.submit({ ...binding(a), outcome: 'ready', evidence: 'staged' });
        if (kind === 'tree changed') stage(f, 'candidate', 'changed after submission');
        return;
      }
      tools.submit({ ...binding(a), ...accepted, required: ['Fix synthetic case'] });
    });
    const plan = await f.loop.prepare(f.request);
    const result = await f.loop.start(plan, plan.digest);
    assert.match(result.reason ?? '', new RegExp(kind));
    assert.equal(f.git(['rev-parse', 'HEAD'], f.request.worktree), f.request.base);
  }
});

test('Git operation marker alone prevents recovery of a missing report', async (t: TestContext) => {
  const f = fixture(t);
  const dispatch = sessions(f, async () => {
    stage(f, 'incomplete', 'unpublished');
    const marker = f.git(['rev-parse', '--path-format=absolute', '--git-path', 'MERGE_HEAD'], f.request.worktree);
    writeFileSync(marker, f.request.base);
    // Settle without throwing or submitting an assignment result.
  });
  const plan = await f.loop.prepare(f.request);
  assert.equal((await f.loop.start(plan, plan.digest)).phase, 'interrupted');
  assert.equal(dispatch.length, 1);
  assert.equal(f.git(['rev-parse', 'HEAD'], f.request.worktree), f.request.base);
});

test('missing Pi tool blocks before prompt and resume dispatches work, not report-only', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  const dispatch = sessions(f, async (a, tools) => {
    tools.submit({ ...binding(a), ...(a.role === 'worker' ? { outcome: 'satisfied', evidence: 'Existing behavior' } : accepted) });
  });
  const open = f.host.open;
  let first = true;
  f.host.open = async (...args) => {
    const session = await open(...args);
    if (args[0] === 'worker' && first) {
      first = false;
      session.prepare = () => { throw new Error('no tool registered'); };
    }
    return session;
  };
  const plan = await f.loop.prepare(f.request);
  const blocked = await f.loop.start(plan, plan.digest);
  assert.match(blocked.reason ?? '', /no prompt sent/);
  assert.equal(blocked.prompts, 0);
  assert.equal(dispatch.length, 0);
  assert.equal((await f.loop.resume(plan.digest, plan.digest)).phase, 'completed');
  assert.deepEqual(dispatch.filter(d => d.role === 'worker').map(d => d.mode), ['work']);
});

test('pause releases ownership while a non-editing session open stalls and disposes a late result', async (t: TestContext) => {
  const f = fixture(t);
  const opened = Promise.withResolvers<void>();
  const stalled = Promise.withResolvers<Session>();
  const closed = Promise.withResolvers<void>();
  f.host.open = async () => { opened.resolve(); return stalled.promise; };
  const plan = await f.loop.prepare(f.request);
  const run = f.loop.start(plan, plan.digest);
  await opened.promise;
  assert.equal(f.loop.interrupt('paused'), true);
  assert.equal((await run).phase, 'paused');
  stalled.resolve({ id: 'late', contextPercent: () => null, async prompt() { assert.fail('late prompt'); }, close: () => closed.resolve() });
  await closed.promise;
  assert.equal(f.loop.status(plan.digest)?.prompts, 0);
});

test('a check that fails only on the committed final correction prevents successful completion', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  f.request.checks[0].argv = [process.execPath, '-e', `
    const {execFileSync} = require('node:child_process');
    const {readFileSync} = require('node:fs');
    const n = Number(execFileSync('git', ['rev-list', '--count', 'HEAD']));
    if (n === 2 && readFileSync('result', 'utf8') !== 'fixed') process.exitCode = 1;
    if (n === 3) process.exitCode = 1;
  `];
  sessions(f, async (a, tools) => {
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    stage(f, 'result', a.ticket === 1 ? 'original' : 'fixed');
    tools.submit({ ...binding(a), outcome: 'ready', evidence: 'candidate staged' });
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'needs-attention');
  assert.equal(result.integratedVerification?.checks[0].passed, false);
  assert.equal(result.head, f.git(['rev-parse', 'HEAD'], f.request.worktree));
});

test('preflight failures spend neither the Worker report retry nor the reviewer retry', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  let missedReview = false;
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role === 'worker') {
      if (a.mode === 'work') { stage(f, 'candidate', 'staged once'); return; }
      return tools.submit({ ...binding(a), outcome: 'ready', evidence: 'recovered' });
    }
    if (a.role === 'spec' && a.ticket === 1 && !missedReview) { missedReview = true; return; }
    tools.submit({ ...binding(a), ...accepted });
  });
  let workerPreflight = true;
  let reviewerPreflight = true;
  const open = f.host.open;
  f.host.open = async (...args) => {
    const session = await open(...args);
    session.prepare = mode => {
      if (mode === 'report-only' && workerPreflight) {
        workerPreflight = false;
        throw new Error('simulated unavailable Worker report tool');
      }
      if (args[0] === 'spec' && missedReview && reviewerPreflight) {
        reviewerPreflight = false;
        throw new Error('simulated unavailable Spec report tool');
      }
      return [];
    };
    return session;
  };
  const plan = await f.loop.prepare(f.request);
  assert.match((await f.loop.start(plan, plan.digest)).reason ?? '', /Pi worker tools unavailable/);
  assert.match((await f.loop.resume(plan.digest, plan.digest)).reason ?? '', /Pi spec tools unavailable/);
  assert.equal((await f.loop.resume(plan.digest, plan.digest)).phase, 'completed');
  assert.deepEqual(dispatch.filter(d => d.ticket === 1 && d.role === 'worker').map(d => d.mode), ['work', 'report-only']);
  assert.equal(dispatch.filter(d => d.ticket === 1 && d.role === 'spec').length, 2);
});

test('stop accepted during resume source revalidation is durable', async (t: TestContext) => {
  const f = fixture(t);
  const plan = await f.loop.prepare(f.request);
  assert.equal((await f.loop.start(plan, plan.digest)).phase, 'interrupted');
  const checking = Promise.withResolvers<void>();
  f.host.source = async () => { checking.resolve(); return new Promise<Source>(() => {}); };
  const resume = f.loop.resume(plan.digest, plan.digest);
  await checking.promise;
  assert.equal(f.loop.interrupt('stopped'), true);
  assert.equal((await resume).phase, 'stopped');
  await assert.rejects(() => f.loop.resume(plan.digest, plan.digest), /not resumable/);
});

test('stop accepted during successful session cleanup is durable', async (t: TestContext) => {
  const f = fixture(t);
  const closing = Promise.withResolvers<void>();
  const close = Promise.withResolvers<void>();
  sessions(f, async () => { throw new Error('simulated SDK error'); }, () => { closing.resolve(); return close.promise; });
  const plan = await f.loop.prepare(f.request);
  const run = f.loop.start(plan, plan.digest);
  await closing.promise;
  assert.equal(f.loop.interrupt('stopped'), true);
  assert.equal(new AgentLoop(f.cwd, f.host).status(plan.digest)?.phase, 'stopped');
  close.resolve();
  assert.equal((await run).phase, 'stopped');
  await assert.rejects(() => f.loop.resume(plan.digest, plan.digest), /not resumable/);
});

test('a stuck prompt cannot hold ownership or edit through a late callback after stop', async (t: TestContext) => {
  const f = fixture(t);
  const entered = Promise.withResolvers<() => void>();
  const release = Promise.withResolvers<void>();
  sessions(f, async (_a, tools) => {
    entered.resolve(() => tools.changeCandidate?.(() => stage(f, 'late', 'forbidden')));
    await release.promise; // deliberately ignores the abort signal
  });
  const plan = await f.loop.prepare(f.request);
  const run = f.loop.start(plan, plan.digest);
  const lateWrite = await entered.promise;
  assert.equal(f.loop.interrupt('stopped'), true);
  assert.equal((await run).phase, 'stopped');
  const next = new AgentLoop(f.cwd, f.host);
  await assert.rejects(() => next.resume(plan.digest, plan.digest), /not resumable/);
  assert.throws(lateWrite, /No edits authorized/);
  assert.equal(existsSync(join(f.request.worktree, 'late')), false);
  release.resolve();
});

test('nested review preflight recovery keeps the completed axis and does not ask Worker to report again', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  f.request.limits.reportRetries = 0;
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    stage(f, 'candidate', 'staged once');
    await tools.requestReview?.({ ...binding(a), outcome: 'ready', evidence: 'candidate sealed' });
  });
  const open = f.host.open;
  let first = true;
  f.host.open = async (...args) => {
    const session = await open(...args);
    if (first && args[0] === 'spec') {
      first = false;
      session.prepare = () => { throw new Error('simulated unavailable Spec report tool'); };
    }
    return session;
  };
  const plan = await f.loop.prepare(f.request);
  const paused = await f.loop.start(plan, plan.digest);
  assert.match(paused.reason ?? '', /Pi spec tools unavailable/);
  assert.equal(paused.active?.stage, 'review');
  assert.equal((await f.loop.resume(plan.digest, plan.digest)).phase, 'completed');
  assert.deepEqual(dispatch.filter(d => d.ticket === 1).map(d => d.role), ['worker', 'standards', 'spec']);
});

test('stop fences a nested review and terminates its approved verification process', async (t: TestContext) => {
  const f = fixture(t);
  f.request.checks[0].argv = [process.execPath, '-e', 'setInterval(() => {}, 1_000)'];
  sessions(f, async (a, tools) => {
    stage(f, 'candidate', 'keep on stop');
    await tools.requestReview?.({ ...binding(a), outcome: 'ready', evidence: 'candidate sealed' });
  });
  const plan = await f.loop.prepare(f.request);
  const run = f.loop.start(plan, plan.digest);
  const deadline = Date.now() + 10_000;
  let group = f.loop.inspect(plan.digest)?.checkGroup;
  while (group === undefined && Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, 20));
    group = f.loop.inspect(plan.digest)?.checkGroup;
  }
  assert.ok(group, 'nested verification started');
  assert.equal(f.loop.interrupt('stopped'), true);
  const result = await run;
  assert.equal(result.phase, 'stopped');
  assert.equal(result.checkGroup, undefined);
  assert.equal(f.git(['rev-parse', 'HEAD'], f.request.worktree), f.request.base);
  assert.equal(readFileSync(join(f.request.worktree, 'candidate'), 'utf8'), 'keep on stop');
});

test('hard process loss recovers a sealed nested review without replaying Worker or completed axis', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  f.request.limits.reportRetries = 0;
  const plan = await f.loop.prepare(f.request);
  const script = `
    import { writeFileSync } from 'node:fs';
    import { execFileSync } from 'node:child_process';
    import { join } from 'node:path';
    const { AgentLoop } = await import(process.argv[1]);
    const plan = JSON.parse(process.argv[2]);
    const keepAlive = setInterval(() => {}, 1_000);
    const loop = new AgentLoop(process.argv[3], {
      fingerprint: plan.fingerprint,
      async source(_repo, n) { return plan.sources[n]; },
      async available() { return true; },
      async open(role) {
        return { id: role, contextPercent: () => null, close() {},
          async prompt({ id, role, ticket, mode, tree, cwd }, tools) {
            const binding = { id, role, ticket, mode, tree };
            if (role === 'worker') {
              writeFileSync(join(cwd, 'candidate'), 'preserve');
              execFileSync('git', ['add', '--', 'candidate'], { cwd });
              await tools.requestReview({ ...binding, outcome: 'ready', evidence: 'candidate sealed' });
            } else if (role === 'standards') {
              tools.submit({ ...binding, outcome: 'reviewed', evidence: 'Inspected tree', checks: 'Verified', tests: 'Reviewed', required: [] });
            } else await new Promise(() => {});
          } };
      },
    });
    try { await loop.start(plan, plan.digest); } finally { clearInterval(keepAlive); }
  `;
  const child = spawn(process.execPath, ['--input-type=module', '-e', script,
    new URL('./controller.ts', import.meta.url).href, JSON.stringify(plan), f.cwd], { stdio: 'ignore' });
  const exited = new Promise(resolve => child.once('close', resolve));
  t.after(() => { if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL'); });
  const deadline = Date.now() + 10_000;
  let checkpoint = f.loop.inspect(plan.digest);
  while (!checkpoint?.active?.reports.standards && child.exitCode === null && Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, 20));
    checkpoint = f.loop.inspect(plan.digest);
  }
  child.kill('SIGKILL');
  await exited;
  assert.ok(checkpoint?.active?.reports.standards, 'Standards completed before process loss');
  const dispatch = sessions(f, async (a, tools) => tools.submit({ ...binding(a), ...accepted }));
  const result = await f.loop.resume(plan.digest, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.deepEqual(dispatch.filter(d => d.ticket === 1).map(d => d.role), ['spec']);
});

test('a successful approved check may leave a child that needs time to exit after SIGKILL', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  f.request.checks[0].argv = [process.execPath, '-e', `
    const { spawn } = require('node:child_process');
    spawn(process.execPath, ['-e', 'setInterval(() => {}, 1_000)'], { stdio: 'ignore' }).unref();
  `];
  sessions(f, async (a, tools) => {
    tools.submit({ ...binding(a), ...(a.role === 'worker' ? { outcome: 'satisfied', evidence: 'Existing behavior' } : accepted) });
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.equal(result.checkGroup, undefined);
});

test('an Advisor escalation binds the developer decision before the Worker settles', async (t: TestContext) => {
  const f = fixture(t);
  sessions(f, async (a, tools) => {
    if (a.role === 'advisor') return tools.submit({ ...binding(a), ...technicalAdvice, outcome: 'human_required', question: 'Which invariant applies?' });
    assert.equal(a.role, 'worker');
    assert.equal((await tools.askAdvisor!({ ...binding(a), ...technicalQuestion })).status, 'human-required');
    stage(f, 'external', 'edited outside the fenced Worker');
  });
  const plan = await f.loop.prepare(f.request);
  const paused = await f.loop.start(plan, plan.digest);
  assert.equal(paused.phase, 'paused', paused.reason);
  const question = paused.active!.question!;
  await assert.rejects(() => f.loop.resume(plan.digest, plan.digest,
    { id: question.id, choice: question.recommendation, reason: 'Choose the stated invariant' }), /Candidate changed while waiting for decision/);
  assert.equal(f.git(['diff', '--cached', '--name-only'], f.request.worktree), 'external');
});

test('report-only recovery resumes the bound consultation without a new batch or another edit', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  f.request.limits.consultations = 1;
  let recover = false;
  sessions(f, async (a, tools) => {
    if (a.role === 'advisor') {
      if (!recover) throw new Error('SDK unavailable');
      assert.deepEqual(a.advisory?.consultation.request.questions, technicalQuestion.questions);
      return tools.submit({ ...binding(a), ...technicalAdvice });
    }
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    if (a.mode === 'work') {
      tools.changeCandidate!(() => stage(f, 'candidate', 'staged once'));
      await tools.askAdvisor!({ ...binding(a), ...technicalQuestion });
      assert.fail('Advisor unexpectedly returned');
    }
    assert.equal(a.mode, 'report-only');
    assert.equal(tools.changeCandidate, undefined);
    assert.equal(tools.requestReview, undefined);
    const pending = a.consultations?.[0];
    assert.ok(pending);
    await assert.rejects(() => tools.askAdvisor!({ ...binding(a), ...technicalQuestion }), /report-only/i);
    const reply = await tools.askAdvisor!({ ...binding(a), consultationId: pending.id, resume: true });
    assert.equal(reply.id, pending.id);
    tools.recordDecision!({ ...binding(a), ...technicalChoice, consultationId: reply.id, affectedTickets: [1] });
    tools.submit({ ...binding(a), outcome: 'ready', evidence: 'Recovered report only' });
  });
  const plan = await f.loop.prepare(f.request);
  const interrupted = await f.loop.start(plan, plan.digest);
  assert.equal(interrupted.phase, 'interrupted', interrupted.reason);
  assert.equal(interrupted.active?.consultations, 1);
  recover = true;
  const result = await new AgentLoop(f.cwd, f.host).resume(plan.digest, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.equal(result.consultationLog?.length, 1);
  assert.equal(result.consultationLog?.[0].resolution?.choice, technicalChoice.choice);
  assert.equal(f.git(['show', 'HEAD:candidate'], f.request.worktree), 'staged once');
});

test('a separate developer decision does not resolve advice on the same ticket', async (t: TestContext) => {
  const f = fixture(t);
  sessions(f, async (a, tools) => {
    if (a.role === 'advisor') return tools.submit({ ...binding(a), ...technicalAdvice });
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    if (a.ticket === 1 && !a.decisions.length) {
      await tools.askAdvisor!({ ...binding(a), ...technicalQuestion });
      return tools.submit({ ...binding(a), outcome: 'decision', question: 'Use label A or B?', alternatives: ['A', 'B'],
        evidence: 'Label naming is independent from verification', recommendation: 'A', consequences: 'Selects an output label' });
    }
    if (a.ticket === 1) {
      const pending = a.consultations?.[0];
      assert.ok(pending && !pending.resolution && !pending.escalation);
      tools.recordDecision!({ ...binding(a), ...technicalChoice, consultationId: pending.id, affectedTickets: [1] });
    }
    tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'Already met in base' });
  });
  const plan = await f.loop.prepare(f.request);
  const paused = await f.loop.start(plan, plan.digest);
  assert.equal(paused.phase, 'paused', paused.reason);
  const result = await f.loop.resume(plan.digest, plan.digest, { id: paused.active!.question!.id, choice: 'A', reason: 'Existing naming convention' });
  assert.equal(result.phase, 'completed', result.reason);
  assert.equal(result.consultationLog?.[0].resolution?.by, 'worker');
});

test('report-only plan escalation survives a failed Worker prompt without dispatching an Advisor', async (t: TestContext) => {
  const f = fixture(t);
  sessions(f, async (a, tools) => {
    assert.equal(a.role, 'worker');
    if (a.mode === 'work') return; // Force report-only recovery of this assignment.
    assert.equal(a.mode, 'report-only');
    assert.equal(tools.askAdvisor, undefined);
    tools.submit({ ...binding(a), outcome: 'plan_change', question: 'Can the approved access change?',
      evidence: 'Verification needs a dependency not allowed by the plan', recommendation: 'Keep access unchanged',
      alternatives: ['Keep access unchanged', 'Approve a revised plan'], consequences: 'Existing plan cannot verify the result' });
    throw new Error('SDK failed after accepting plan change');
  });
  const plan = await f.loop.prepare(f.request);
  const paused = await f.loop.start(plan, plan.digest);
  assert.equal(paused.phase, 'paused', paused.reason);
  assert.deepEqual(f.calls, ['worker']);
  await assert.rejects(() => new AgentLoop(f.cwd, f.host).resume(plan.digest, plan.digest), /revised approved plan/);
  const question = paused.active!.question!;
  await assert.rejects(() => f.loop.resume(plan.digest, plan.digest,
    { id: question.id, choice: question.recommendation, reason: 'Do not expand access' }), /revised approved plan/);
});

test('final correction has its own consultation limit shared across rounds', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  f.request.limits.finalCorrections = 2;
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role === 'advisor') return tools.submit({ ...binding(a), ...technicalAdvice });
    if (a.role !== 'worker') {
      const required = a.ticket === 'final' && a.role === 'spec' && a.round < 2 ? ['Fix integration'] : [];
      return tools.submit({ ...binding(a), ...accepted, required });
    }
    const ask = () => tools.askAdvisor!({ ...binding(a), ...technicalQuestion });
    if (a.ticket === 'final' && a.round === 2) await assert.rejects(ask, /consultation cap exhausted/);
    else for (let i = 0; i < 2; i++) {
      const reply = await ask();
      tools.recordDecision!({ ...binding(a), ...technicalChoice, consultationId: reply.id, affectedTickets: [1] });
    }
    if (a.ticket === 1) return tools.submit({ ...binding(a), outcome: 'satisfied', evidence: 'Existing behavior' });
    tools.changeCandidate!(() => stage(f, 'candidate', `final round ${a.round}`));
    tools.submit({ ...binding(a), outcome: 'ready', evidence: 'Fixed integration' });
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.deepEqual(dispatch.filter(d => d.role === 'advisor').map(d => d.ticket), [1, 1, 'final', 'final']);
});

test('a review request that contradicts Git cannot become a durable sealed report', async (t: TestContext) => {
  const f = fixture(t);
  f.request.tickets = [1]; f.request.groups = { 1: 'A' };
  const dispatch = sessions(f, async (a, tools) => {
    if (a.role !== 'worker') return tools.submit({ ...binding(a), ...accepted });
    if (a.mode === 'report-only') return tools.submit({ ...binding(a), outcome: 'ready', evidence: 'candidate staged' });
    stage(f, 'candidate', 'staged once');
    await assert.rejects(() => tools.requestReview!({ ...binding(a), outcome: 'satisfied', evidence: 'wrong result' }), /does not match Git/);
    assert.equal(f.loop.inspect(plan.digest)?.active?.sealed, undefined);
  });
  const plan = await f.loop.prepare(f.request);
  const result = await f.loop.start(plan, plan.digest);
  assert.equal(result.phase, 'completed', result.reason);
  assert.deepEqual(dispatch.filter(d => d.ticket === 1 && d.role === 'worker').map(d => d.mode), ['work', 'report-only']);
});
