import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, realpathSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test, type TestContext } from 'node:test';
import { contentText, fauxAssistantMessage, fauxProvider, fauxToolCall, getCurrentSystemPrompt, getCurrentTools } from '@earendil-works/pi-ai';
import { ModelRuntime } from '@earendil-works/pi-coding-agent';
import type { Assignment } from './controller.ts';
import { createNativeAgentLoop } from './native.ts';
import type { Request, Source } from './plan.ts';

test('native Pi sessions exercise allowlists, assignment tools and Git delivery without providers', async (t: TestContext) => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), 'agent-loop-native-test-')));
  t.after(() => rmSync(root, { force: true, recursive: true }));
  const cwd = join(root, 'repo');
  execFileSync('git', ['init', '-q', '-b', 'main', cwd]);
  const git = (at: string, ...args: string[]) => execFileSync('git', ['-C', at, ...args], { encoding: 'utf8' }).trim();
  git(cwd, 'config', 'user.name', 'Synthetic');
  git(cwd, 'config', 'user.email', 'synthetic@example.invalid');
  git(cwd, 'commit', '-qm', 'base', '--allow-empty');
  git(cwd, 'remote', 'add', 'origin', 'https://github.com/test/disposable.git');
  const runtime = await ModelRuntime.create({ authPath: join(root, 'auth.json'), modelsPath: join(root, 'models.json') });
  t.after(() => runtime.dispose());
  const faux = fauxProvider({ provider: 'offline-cases', models: [{ id: 'synthetic', contextWindow: 16_384 }] });
  runtime.registerNativeProvider(faux.provider);
  const baseTools = ['list_tree', 'read_text', 'review_diff', 'submit_result'];
  const seen = new Set<string>();
  const counts = new Map<string, number>();
  const scriptErrors: unknown[] = [];
  faux.setResponses(Array.from({ length: 40 }, () => ({ messages }) => {
    try {
    const user = messages.findLast(m => m.role === 'user');
    assert.ok(user?.role === 'user');
    const prompt = contentText(user.content);
    const a: Assignment = JSON.parse(prompt.slice(prompt.indexOf('\n') + 1));
    const args = { id: a.id, role: a.role, ticket: a.ticket, mode: a.mode, tree: a.tree };
    const worker = a.role === 'worker';
    const allowed = worker ? [...baseTools, 'ask_advisor', 'record_decision', 'request_review', 'stage_text'] : baseTools;
    assert.deepEqual(getCurrentTools(messages).map(t => t.name).sort(), [...allowed].sort());
    seen.add(a.role);
    if (a.role === 'standards') assert.match(getCurrentSystemPrompt(messages), /Discover the project coding standards/);
    if (a.role === 'spec') assert.match(getCurrentSystemPrompt(messages), /Independently verify the submitted behavior/);
    const turn = counts.get(a.id) ?? 0;
    counts.set(a.id, turn + 1);
    const last = messages.at(-1);
    const alternatives = ['Read the frozen candidate', 'Inspect the base'];
    const batch = { ...args, category: 'technical', questions: ['How to verify?'], evidence: 'Frozen requirement',
      alternatives, recommendation: alternatives[0], consequences: 'Checks the new tree' };
    if (worker) {
      if (turn === 0) return fauxAssistantMessage(fauxToolCall('ask_advisor', { ...batch, questions: [42] }));
      if (turn === 1) {
        assert.ok(last?.role === 'toolResult' && last.isError, 'SDK must reject malformed raw consultation evidence');
        return fauxAssistantMessage(fauxToolCall('ask_advisor', batch));
      }
      if (turn === 2) {
        assert.ok(last?.role === 'toolResult' && !last.isError);
        const advice = JSON.parse(contentText(last.content));
        assert.equal(advice.advice.recommendation, 'Read the frozen candidate');
        return fauxAssistantMessage(fauxToolCall('record_decision', { ...args, consultationId: advice.id, choice: alternatives[0],
          alternatives, evidence: 'Matches the fixture', consequences: 'Check the file', outcome: 'Fixture check chosen', affectedTickets: [1] }));
      }
      if (turn === 3) {
        assert.ok(last?.role === 'toolResult' && !last.isError);
        return fauxAssistantMessage(fauxToolCall('stage_text', { path: 'fixture.txt', content: 'synthetic\n' }));
      }
      if (turn === 4) return fauxAssistantMessage(fauxToolCall('request_review', { ...args, outcome: 'ready', evidence: 'staged' }));
      assert.ok(last?.role === 'toolResult');
      assert.equal(contentText(last.content), '[]');
    } else if (turn === 0 && a.role === 'advisor') {
      assert.deepEqual(a.advisory?.consultation.request.questions, ['How to verify?']);
      return fauxAssistantMessage(fauxToolCall('submit_result', { ...args, outcome: 'advised', evidence: 'Frozen requirement',
        recommendation: alternatives[0], alternatives, consequences: 'Checks the new tree' }));
    } else if (turn === 0) {
      return fauxAssistantMessage(fauxToolCall('read_text', { path: 'fixture.txt' }));
    } else if (turn === 1 && a.role !== 'advisor') {
      assert.ok(last?.role === 'toolResult');
      assert.equal(contentText(last.content), 'synthetic\n');
      return fauxAssistantMessage(fauxToolCall('submit_result', { ...args,
        outcome: 'reviewed', evidence: 'Read fixture.txt', tests: a.role === 'spec' ? 42 : 'Observed check result',
        checks: 'Passed', required: a.role === 'spec' ? 'fix' : [] }));
    } else if (turn >= 2 && turn <= 4 && a.role === 'spec') {
      assert.ok(last?.role === 'toolResult' && last.isError, 'SDK must reject malformed raw reviewer evidence');
      return fauxAssistantMessage(fauxToolCall('submit_result', { ...args,
        outcome: 'reviewed', evidence: turn === 2 ? 'Rejected\0evidence' : 'Read fixture.txt',
        tests: 'Observed check result', checks: 'Passed', required: [], ...(turn === 3 ? { question: 42 } : {}) }));
    }
    return fauxAssistantMessage('Done');
    } catch (error) { scriptErrors.push(error); throw error; }
  }));
  const choice = { model: 'offline-cases/synthetic', effort: 'off' };
  const request: Request = {
    repo: 'test/disposable', branch: 'loop/sdk-test', worktree: join(root, 'worktree'), base: git(cwd, 'rev-parse', 'HEAD'),
    tickets: [1], groups: { 1: 'synthetic' }, localDependencies: false, baseline: 'empty synthetic repository',
    checks: [{ label: 'synthetic check', argv: [process.execPath, '-e', 'process.exit(0)'] }],
    roles: { worker: choice, standards: choice, spec: choice, advisor: choice },
    limits: { prompts: 10, corrections: 1, finalCorrections: 1, reportRetries: 1, consultations: 1,
      decisions: 1, timeoutMs: 60_000, reusePercent: 45, failures: 1 },
  };
  const source: Source = { number: 1, title: 'Synthetic', body: 'Stage a synthetic file', comments: [], labels: ['ready-for-agent'],
    state: 'OPEN', blockers: [], specs: [] };
  const loop = createNativeAgentLoop({ cwd, agentDir: join(root, 'pi'), runtime,
    fingerprint: () => 'synthetic-fixture-pi-1.12.0', source: async () => source });
  const plan = await loop.prepare(request);
  const run = await loop.start(plan, plan.digest);
  assert.deepEqual(scriptErrors, []);
  assert.equal(run.phase, 'completed', run.reason);
  assert.deepEqual([...seen].sort(), ['advisor', 'spec', 'standards', 'worker']);
  assert.equal(git(request.worktree, 'show', 'HEAD:fixture.txt'), 'synthetic');
  assert.equal(git(cwd, 'rev-parse', 'HEAD'), request.base);
});
