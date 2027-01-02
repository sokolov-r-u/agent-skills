import { randomUUID } from 'node:crypto';
import { Checkpoints } from './checkpoint.ts';
import { digest, ensure, freeze, normalizeSource, object, roles, text, validateRequest, type Model, type Plan, type Request, type Role, type Source } from './plan.ts';
import { git, Repository } from './repository.ts';
import { groupAlive, runChecks, type CheckResult } from './verification.ts';
import { parseReport, type Mode, type Report } from './report.ts';
import { bounded, until } from './deadline.ts';
import { parseAsk, parseChoice, resolutionAlternatives, type AdviceReply, type Choice, type Consultation, type ConsultationRequest, type Resolution, type Ticket } from './advisor.ts';

export type { Request, Source } from './plan.ts';
type Axis = 'standards' | 'spec';
type Binding = { id: string; role: Role; ticket: Ticket; mode: Mode; tree: string };
export type Assignment = Binding & {
  cwd: string; base: string; head: string; round: number; sources: Source[]; findings: string[]; checks: CheckResult[];
  decisions: Decision[]; prior: Outcome[];
  consultations?: Consultation[];
  advisory?: { consultation: Consultation; history: Consultation[]; choices: WorkerChoice[] };
};
export type AssignmentTools = {
  submit(value: unknown): void;
  askAdvisor?(value: unknown): Promise<AdviceReply>;
  recordDecision?(value: unknown): void;
  requestReview?(value: unknown): Promise<string[]>;
  changeCandidate?(edit?: () => void): void;
};
export type Session = {
  id: string;
  prepare?(mode: Mode, tools: AssignmentTools): string[];
  prompt(assignment: Assignment, tools: AssignmentTools, signal: AbortSignal): Promise<void>;
  contextPercent(): number | null;
  close(): void | Promise<void>;
};
export type Host = {
  fingerprint: string;
  source(repo: string, issue: number, signal?: AbortSignal): Promise<Source>;
  available(role: Role, choice: Model, signal?: AbortSignal): Promise<boolean>;
  open(role: Role, choice: Model, cwd: string, signal?: AbortSignal): Promise<Session>;
  // Offline fault injection after Git ref update, before checkpoint acknowledgement.
  afterCommit?(): void;
};

type Decision = { id: string; ticket: Ticket; choice: string; reason: string; scope: 'task'; evidence: string;
  question?: string; alternatives?: string[]; consequences?: string; recommendation?: string };
type WorkerChoice = { ticket: Ticket; resolution: Resolution };
type DeveloperQuestion = { id: string; text: string; alternatives: string[]; evidence: string; consequences: string; recommendation: string;
  requiresReplan?: boolean; consultationId?: string };
type Outcome = { ticket: Ticket; state: 'integrated' | 'satisfied' | 'blocked' | 'verified'; commit?: string; reason?: string };
type Active = {
  ticket: Ticket; corrections: number; findings: string[]; consultations: number; questions: number;
  checks: CheckResult[]; reports: Partial<Record<Axis, Report>>; stage: 'work' | 'review' | 'commit';
  started: boolean; candidate?: string; tree?: string; work?: Report; subject?: string; commit?: string;
  question?: DeveloperQuestion;
  retries: Partial<Record<Role, number>>; preflight?: boolean; pendingReview?: Partial<Record<Axis, boolean>>;
  sealed?: { report: Report; tree: string };
};
type Phase = 'creating' | 'running' | 'paused' | 'stopped' | 'interrupted' | 'needs-attention' | 'completed' | 'partial';
type State = {
  version: 1; plan: Plan; phase: Phase; head: string; prompts: number; deadline: number;
  outcomes: Outcome[]; decisions: Decision[]; active?: Active; failures: number; reason?: string; checkGroup?: number;
  consultationLog?: Consultation[]; workerChoices?: WorkerChoice[];
  evidence: Array<{ ticket: Ticket; tree: string; checks: CheckResult[]; reports: Active['reports']; work?: Report }>;
  integratedVerification?: { commit: string; checks: CheckResult[] };
  dispatches: Array<{ assignment: Binding; session: string; tools: string[]; context: number | null }>;
};

export class AgentLoop {
  private readonly repo: Repository;
  private readonly checkpoints: Checkpoints<State>;
  private control?: Control;

  private readonly host: Host;
  constructor(cwd: string, host: Host) {
    this.host = host;
    this.repo = new Repository(cwd);
    this.checkpoints = new Checkpoints(this.repo.common);
  }
  async prepare(input: Request): Promise<Plan> {
    const request = structuredClone(input);
    validateRequest(request);
    const origin = this.repo.origin(request.repo);
    this.repo.baseline(request.base, request.branch, request.worktree);
    const signal = AbortSignal.timeout(request.limits.timeoutMs);
    await this.models(request, signal);
    const frozen = { request, origin, fingerprint: this.host.fingerprint,
      ...await freeze(request, (repo, issue) => this.readSource(repo, issue, signal)) };
    return { ...frozen, digest: digest(frozen) };
  }
  async start(input: Plan, approvedDigest: string) {
    const plan = structuredClone(input);
    this.approval(plan, approvedDigest);
    validateRequest(plan.request);
    return this.owned(plan.digest, async (read, save, control) => {
      ensure(!read(), 'Run already exists; use explicit recovery');
      const deadline = Date.now() + plan.request.limits.timeoutMs;
      const signal = until(deadline, control.abort.signal);
      await this.revalidate(plan, signal);
      signal.throwIfAborted();
      const state: State = { version: 1, plan, phase: 'creating', head: plan.request.base, outcomes: [], decisions: [],
        prompts: 0, deadline, failures: 0, evidence: [], dispatches: [] };
      control.persistStop = () => { markStopped(state); save(state); };
      save(state);
      this.repo.create(plan);
      return this.execute(state, save, control);
    });
  }
  async resume(id: string, approvedDigest: string, decision?: { id: string; choice: string; reason: string }, adoptTree?: string) {
    return this.owned(id, async (read, save, control) => {
      const state = read();
      ensure(state && ['creating', 'running', 'paused', 'interrupted'].includes(state.phase), 'Run is not resumable');
      this.approval(state.plan, approvedDigest);
      ensure(state.plan.digest === id, 'Checkpoint does not match Run');
      control.persistStop = () => { markStopped(state); save(state); };
      ensure(Date.now() < state.deadline, 'Approved duration exhausted');
      const signal = until(state.deadline, control.abort.signal);
      try {
        await this.revalidate(state.plan, signal);
        signal.throwIfAborted();
      } catch (error) {
        if (control.requested !== 'stopped') throw error;
        markStopped(state);
        save(state);
        return structuredClone(state);
      }
      if (state.phase === 'creating') this.repo.recoverCreation(state.plan);
      if (state.checkGroup !== undefined) {
        ensure(!groupAlive(state.checkGroup), 'Previous verification process group may still be active');
        delete state.checkGroup;
      }
      const question = state.active?.question;
      if (question && state.active) {
        ensure(!question.requiresReplan, 'This decision requires a revised approved plan; the current plan cannot resume');
        ensure(decision?.id === question.id && question.alternatives.includes(decision.choice) && text(decision.reason),
          'Supply a matching developer decision from the recorded alternatives');
        this.repo.where(state.plan, state.head);
        ensure(this.repo.tree(state.plan.request.worktree) === state.active.candidate, 'Candidate changed while waiting for decision');
        state.decisions.push({ ...decision, ticket: state.active.ticket, scope: 'task', evidence: question.evidence,
          question: question.text, alternatives: question.alternatives, consequences: question.consequences, recommendation: question.recommendation });
        const consultation = state.consultationLog?.find(c => c.id === question.consultationId);
        if (consultation) {
          const tree = state.active.candidate;
          ensure(tree, 'Developer decision has no bound candidate');
          consultation.resolution = { by: 'developer', choice: decision.choice, evidence: decision.reason,
            ...resolutionAlternatives(decision.choice, question.alternatives),
            consequences: question.consequences, outcome: 'Developer decision recorded',
            tree, affectedTickets: affectedScope(state.plan, state.active.ticket) };
        }
        delete state.active.question;
        delete state.active.candidate;
        state.active.started = false;
        delete state.active.work;
      } else ensure(!decision, 'No developer decision requested');
      if (adoptTree !== undefined) {
        const active = state.active;
        ensure(!question && active?.stage === 'work' && active.started, 'No interrupted work to adopt');
        this.repo.where(state.plan, state.head);
        ensure(this.repo.tree(state.plan.request.worktree) === adoptTree, 'Explicitly approved candidate does not match Git');
        Object.assign(active, { candidate: adoptTree, preflight: false, reports: {}, pendingReview: {}, work: undefined, sealed: undefined });
      }
      state.failures = 0;
      return this.execute(state, save, control);
    });
  }
  inspect(id: string) { return this.checkpoints.inspect(id); }
  status(id: string) {
    const state = this.inspect(id);
    if (!state) return undefined;
    return { phase: state.phase, head: state.head, ticket: state.active?.ticket, stage: state.active?.stage,
      outcomes: state.outcomes, remaining: state.plan.order.filter(n => !state.outcomes.some(o => o.ticket === n)),
      prompts: state.prompts, limit: state.plan.request.limits.prompts, providerUsage: null };
  }
  interrupt(action: 'paused' | 'stopped' | 'interrupted') {
    if (!this.control) return false;
    if (!this.control.requested || action === 'stopped') this.control.requested = action;
    try { if (action === 'stopped') this.control.persistStop?.(); }
    finally { this.control.abort.abort(); }
    return true;
  }
  private async owned<T>(id: string, run: (read: () => State | undefined, save: Save, control: Control) => Promise<T>) {
    ensure(!this.control, 'This window already owns a Run');
    const control: Control = { abort: new AbortController() };
    this.control = control;
    try { return await this.checkpoints.own(lease => run(() => lease.read(id), state => lease.save(id, state), control)); }
    finally { this.control = undefined; }
  }
  private approval(plan: Plan, approvedDigest: string) {
    const { digest: expected, ...frozen } = plan;
    ensure(approvedDigest === expected && expected === digest(frozen), 'Exact plan approval required');
  }
  private readSource(repo: string, issue: number, signal: AbortSignal) {
    return bounded(signal, () => this.host.source(repo, issue, signal));
  }
  private async models(request: Request, signal: AbortSignal) {
    ensure(text(this.host.fingerprint), 'Missing installation fingerprint');
    for (const role of roles) ensure(await bounded(signal, () => this.host.available(role, request.roles[role], signal)),
      `Approved model unavailable for ${role}`);
  }
  private async revalidate(plan: Plan, signal: AbortSignal) {
    ensure(this.repo.origin(plan.request.repo) === plan.origin && this.host.fingerprint === plan.fingerprint,
      'Repository or installation changed');
    await this.models(plan.request, signal);
    for (const source of Object.values(plan.sources)) {
      ensure(digest(normalizeSource(await this.readSource(plan.request.repo, source.number, signal), source.number)) === digest(source),
        `Source #${source.number} changed`);
    }
  }
  private async execute(state: State, save: Save, control: Control) {
    state.phase = 'running';
    delete state.reason;
    save(state);
    const signal = until(state.deadline, control.abort.signal);
    const runner = new SequentialRun(state, save, this.repo, this.host, signal, () => this.revalidate(state.plan, signal));
    try { await runner.run(); }
    catch (error) {
      state.phase = control.requested ?? (state.active?.question ? 'paused' : 'interrupted');
      state.reason = error instanceof RunFault ? error.message : signal.aborted ? 'Execution interrupted or duration exhausted' : 'Controller operation failed; edits preserved';
    } finally {
      try { await runner.close(); }
      catch {
        state.phase = 'interrupted';
        state.reason = 'Session cleanup failed';
      }
      if (control.requested === 'stopped') markStopped(state, state.reason);
      save(state);
    }
    return structuredClone(state);
  }
}

type Save = (state: State) => void;
type Control = { abort: AbortController; requested?: 'paused' | 'stopped' | 'interrupted'; persistStop?: () => void };
class RunFault extends Error {}
class MissingResult extends RunFault {}
class SessionFault extends RunFault {}
class ReviewInterrupted extends RunFault {}
function markStopped(state: State, reason?: string) {
  state.phase = 'stopped';
  state.reason = reason ? `Stopped: ${reason}` : 'Stopped by developer';
}
function guard(condition: unknown, reason: string): asserts condition {
  if (!condition) throw new RunFault(reason);
}
const success = (outcome: Outcome) => outcome.state === 'integrated' || outcome.state === 'satisfied';
const affectedScope = (plan: Plan, ticket: Ticket) => ticket === 'final' ? plan.order : [ticket];
const requestsDecision = (report?: Report) => report?.outcome === 'decision' || report?.outcome === 'dispute' || report?.outcome === 'plan_change';

class SequentialRun {
  private readonly workers = new Map<string, Session>();
  private readonly sessions = new Set<Session>();
  private advisor?: Session;
  private readonly cwd: string;
  private readonly state: State;
  private readonly save: Save;
  private readonly repo: Repository;
  private readonly host: Host;
  private readonly signal: AbortSignal;
  private readonly revalidate: () => Promise<void>;
  constructor(state: State, save: Save, repo: Repository, host: Host, signal: AbortSignal, revalidate: () => Promise<void>) {
    this.state = state;
    this.save = save;
    this.repo = repo;
    this.host = host;
    this.signal = signal;
    this.revalidate = revalidate;
    this.cwd = state.plan.request.worktree;
  }
  private get plan() { return this.state.plan; }
  private get limits() { return this.plan.request.limits; }
  private checkpoint() { this.save(this.state); }
  async run() {
    while (this.state.phase === 'running') {
      this.signal.throwIfAborted();
      if (!this.state.active) {
        this.repo.where(this.plan, this.state.head);
        this.repo.clean(this.cwd);
        await this.revalidate();
        this.signal.throwIfAborted();
        const done = this.state.outcomes;
        for (const n of this.plan.order) {
          const external = this.plan.dependencies[n].filter(b => !this.plan.order.includes(b));
          if (external.length && !done.some(o => o.ticket === n)) done.push({ ticket: n, state: 'blocked', reason: `Open blockers: ${external.map(b => `#${b}`).join(', ')}` });
        }
        const ticket = this.plan.order.find(n => !done.some(o => o.ticket === n)
          && this.plan.dependencies[n].every(b => done.some(o => o.ticket === b && success(o)))) ?? 'final';
        this.state.active = { ticket, corrections: 0, consultations: 0, questions: 0, checks: [], findings: [], reports: {},
          stage: 'work', started: false, retries: {} };
        this.checkpoint();
      }
      const active = this.state.active;
      if (active.stage === 'commit') await this.commit(active);
      else {
        this.repo.where(this.plan, this.state.head);
        if (active.stage === 'review') await this.review(active);
        else await this.work(active);
      }
    }
  }
  private async open(role: Role) {
    this.signal.throwIfAborted();
    guard(this.state.prompts < this.limits.prompts, 'Approved prompt cap exhausted');
    const choice = this.plan.request.roles[role];
    guard(await bounded(this.signal, () => this.host.available(role, choice, this.signal)), `Approved model unavailable for ${role}`);
    this.signal.throwIfAborted();
    let session: Session;
    try {
      session = await bounded(this.signal, () => this.host.open(role, choice, this.cwd, this.signal), late => late.close());
    } catch (error) {
      this.signal.throwIfAborted();
      throw new RunFault(`Pi ${role} session unavailable`, { cause: error });
    }
    this.sessions.add(session);
    return session;
  }
  private async worker(active: Active, reportOnly: boolean) {
    const key = active.ticket === 'final' ? 'final' : `group:${this.plan.request.groups[active.ticket]}`;
    const old = this.workers.get(key);
    const usage = old?.contextPercent();
    if (old && (reportOnly || (usage != null && Number.isFinite(usage) && usage >= 0 && usage < this.limits.reusePercent))) return old;
    if (old) { await this.dispose(old); this.workers.delete(key); }
    const session = await this.open('worker');
    this.workers.set(key, session);
    return session;
  }
  private async dispose(session: Session) {
    this.sessions.delete(session);
    await bounded(AbortSignal.timeout(5_000), async () => session.close());
  }
  async close() {
    const results = await Promise.allSettled([...this.sessions].map(session => this.dispose(session)));
    if (results.some(r => r.status === 'rejected')) throw new RunFault('Session cleanup failed');
  }
  private sources(ticket: Ticket) {
    if (ticket === 'final') return Object.values(this.plan.sources);
    const seen = new Set<number>([ticket]);
    const order = [ticket];
    for (const spec of this.plan.request.specs ?? []) {
      if (!seen.has(spec)) { seen.add(spec); order.push(spec); }
    }
    for (const n of order) for (const spec of this.plan.sources[n].specs) {
      if (!seen.has(spec)) { seen.add(spec); order.push(spec); }
    }
    return order.map(n => this.plan.sources[n]);
  }
  private async prompt(session: Session, role: Role, mode: Mode, active: Active, tree: string, advisory?: Assignment['advisory']) {
    guard(this.state.prompts < this.limits.prompts, 'Approved prompt cap exhausted');
    this.signal.throwIfAborted();
    const binding = { id: randomUUID(), role, ticket: active.ticket, mode, tree };
    const assignment: Assignment = { ...binding, cwd: this.cwd, head: this.state.head,
      base: active.ticket === 'final' ? this.plan.request.base : this.state.head,
      round: active.corrections, sources: this.sources(active.ticket), findings: role === 'worker' ? active.findings : [], checks: active.checks,
      decisions: this.state.decisions.filter(d => d.ticket === active.ticket), prior: this.state.outcomes, advisory,
      consultations: role === 'worker' ? this.state.consultationLog?.filter(c => c.ticket === active.ticket) : undefined };
    let result: Report | undefined;
    let submittedTree: string | undefined;
    let requestedReview = false;
    let nested: Promise<unknown> | undefined;
    let current = true;
    const live = (value: unknown) => {
      guard(current && !this.signal.aborted && this.state.active === active && !active.question && object(value)
        && Object.entries(binding).every(([key, expected]) => value[key] === expected), 'Stale or malformed assignment binding');
      return value;
    };
    const submit = (value: unknown) => {
      const args = live(value);
      guard(!result && !nested && !requestedReview, 'Assignment already submitted or consultation in progress');
      const report = parseReport(mode, args);
      guard(report, 'Malformed structured result');
      if (report.outcome === 'dispute') this.boundDispute(active, report.consultationId);
      if (role === 'worker' && !requestsDecision(report)) this.requireResolution(active);
      this.repo.where(this.plan, this.state.head);
      const snapshot = report.outcome === 'blocked' ? undefined : this.repo.tree(this.cwd);
      if (mode !== 'work') guard((snapshot ?? this.repo.tree(this.cwd)) === tree, 'Assignment changed its bound tree');
      if (mode === 'work' || mode === 'report-only') {
        if (snapshot) active.candidate = snapshot;
        if (report.outcome === 'plan_change') {
          // Persist the authorization fence before returning to Pi: the rest of the prompt can fail.
          this.pauseForDecision(active, report, undefined, true);
        } else this.checkpoint();
      }
      submittedTree = snapshot;
      result = report;
    };
    const tools: AssignmentTools = { submit };
    if (mode === 'work') {
      tools.changeCandidate = edit => {
        guard(current && !this.signal.aborted && this.state.active === active && !active.question && !result && !nested && !requestedReview,
          'No edits authorized for this assignment');
        this.candidate(active, tree);
        if (!edit) return;
        const pending = this.unresolved(active);
        guard(!pending || pending.advice, 'Candidate is bound until pending Advisor advice arrives or the developer decides');
        edit();
        active.candidate = this.repo.tree(this.cwd);
        this.checkpoint();
      };
    }
    if (mode === 'work' || (mode === 'report-only' && this.unresolved(active))) {
      tools.askAdvisor = async value => {
        const request = parseAsk(live(value));
        guard(!result && !nested && !requestedReview && request, 'Consultation is not available or the batch is malformed');
        guard(mode === 'work' || 'consultationId' in request, 'Cannot start a consultation in report-only mode');
        const pending = this.advise(active, tree, request);
        nested = pending;
        try { return await pending; } finally { nested = undefined; }
      };
      tools.recordDecision = value => {
        const decision = parseChoice(live(value));
        guard(!result && !nested && !requestedReview && decision, 'Malformed or unavailable decision');
        guard(mode === 'work' || decision.consultationId, 'Cannot record a new choice in report-only mode');
        this.recordChoice(active, tree, decision);
      };
    }
    if (mode === 'work') {
      tools.requestReview = async value => {
        const args = live(value);
        guard(!result && !nested && !requestedReview && ['ready', 'satisfied'].includes(String(args.outcome)), 'Review is not available');
        const report = parseReport('requestReview', args);
        guard(report, 'Malformed structured review request');
        this.requireResolution(active);
        this.repo.where(this.plan, this.state.head);
        const candidate = this.repo.tree(this.cwd);
        this.verifyOutcome(active, report, candidate);
        active.candidate = submittedTree = candidate;
        active.sealed = { report, tree: candidate };
        requestedReview = true;
        this.checkpoint();
        const pending = this.checkAndReview(active, report, candidate);
        nested = pending;
        try {
          const findings = await pending;
          result = report;
          return findings;
        } catch (error) {
          this.nestedFailure = error;
          throw error;
        } finally { nested = undefined; }
      };
    }
    let permissions: string[];
    try { permissions = session.prepare?.(mode, tools) ?? Object.keys(tools); }
    catch { throw new SessionFault(`Pi ${role} tools unavailable; no prompt sent`); }
    const context = session.contextPercent();
    const input = structuredClone(assignment);
    try {
      await bounded(this.signal, () => {
        if (mode === 'work') {
          active.candidate = tree;
          active.started = true;
        }
        if (mode === 'report-only' || (mode === 'review' && active.pendingReview?.[role as Axis])) {
          active.retries[role] = this.retryCount(active, role) + 1;
        }
        this.state.prompts++;
        this.state.dispatches.push({ assignment: binding, session: session.id, tools: permissions, context });
        this.checkpoint();
        return session.prompt(input, tools, this.signal);
      });
    } catch (error) {
      this.signal.throwIfAborted();
      throw error instanceof RunFault ? error : new SessionFault(`Pi ${role} prompt failed; edits preserved`);
    }
    finally { current = false; if (nested) await Promise.allSettled([nested]); }
    if (role === 'worker' && active.question) throw new RunFault('Developer decision required');
    if (role === 'worker' && this.nestedFailure && !requestsDecision(result)) throw this.nestedFailure;
    this.signal.throwIfAborted();
    if (!result) throw new MissingResult(`Pi ${role} returned no accepted structured result`);
    this.repo.where(this.plan, this.state.head);
    if (submittedTree) guard(this.repo.tree(this.cwd) === submittedTree, 'Submitted tree changed after report');
    return result;
  }
  private retryCount(active: Active, role: Role) {
    const used = active.retries[role] ?? 0;
    guard(used < this.limits.reportRetries, `Structured ${role} report retries exhausted`);
    return used;
  }
  private async work(active: Active) {
    if (active.ticket === 'final' && !active.corrections) {
      this.repo.clean(this.cwd);
      active.work = { outcome: 'satisfied', evidence: 'Controller final verification' };
      active.candidate = this.repo.tree(this.cwd);
    }
    if (!active.work && active.sealed) {
      guard(this.repo.tree(this.cwd) === active.sealed.tree, 'Sealed candidate changed; edits preserved');
      active.work = active.sealed.report;
      active.candidate = active.sealed.tree;
    }
    if (!active.work) {
      if (active.started) {
        const candidate = this.repo.tree(this.cwd);
        guard(!active.candidate || candidate === active.candidate, 'Interrupted candidate changed; edits preserved');
        active.candidate = candidate;
        this.retryCount(active, 'worker');
        active.work = await this.prompt(await this.worker(active, true), 'worker', 'report-only', active, candidate);
      } else {
        const session = await this.worker(active, false);
        const initial = this.repo.tree(this.cwd);
        try {
          active.work = await this.prompt(session, 'worker', 'work', active, initial);
        } catch (error) {
          if (!active.started || active.question) throw error;
          const sealed = active.sealed;
          if (sealed && error instanceof ReviewInterrupted && !this.signal.aborted) {
            this.repo.where(this.plan, this.state.head);
            guard(this.repo.tree(this.cwd) === sealed.tree, 'Reviewed tree changed');
            // request_review already bound valid Worker evidence to this tree.
            // Keep the accepted axis and resume only the unfinished review.
            active.work = sealed.report;
            active.tree = sealed.tree;
            active.stage = 'review';
            this.checkpoint();
            throw error;
          }
          // Freeze observed edits when the SDK has settled. Unstaged work is preserved
          // but cannot be submitted automatically. Revoke any tentative nested review.
          active.preflight = false;
          active.sealed = undefined;
          active.reports = {};
          try {
            this.repo.where(this.plan, this.state.head);
            active.candidate = this.repo.tree(this.cwd);
          } catch { /* an ambiguous worktree stays quarantined */ }
          this.checkpoint();
          if (!(error instanceof MissingResult)) throw error;
          return;
        }
      }
      this.checkpoint();
    }
    const report = active.work;
    if (report.outcome === 'blocked') {
      try { this.repo.clean(this.cwd); }
      catch { throw new RunFault(`Worker blocked with unfinished edits: ${report.evidence}`); }
      this.finish({ ticket: active.ticket, state: 'blocked', reason: report.evidence });
      return;
    }
    const candidate = this.repo.tree(this.cwd);
    guard(candidate === active.candidate, 'Candidate changed after Worker submission');
    if (requestsDecision(report)) {
      const consultation = report.outcome === 'dispute' ? this.boundDispute(active, report.consultationId) : undefined;
      this.pauseForDecision(active, report, consultation, report.outcome === 'plan_change');
      throw new RunFault('Developer decision required');
    }
    if (!active.preflight) {
      try { await this.verifyCandidate(active, report, candidate); }
      catch (error) { delete active.work; active.sealed = undefined; this.checkpoint(); throw error; }
    }
    if (active.checks.some(c => !c.passed)) {
      this.correct(active, this.failedChecks(active));
      return;
    }
    active.tree = candidate;
    active.stage = 'review';
    this.checkpoint();
  }
  private verifyOutcome(active: Active, report: Report, candidate: string) {
    const unchanged = candidate === git(this.cwd, 'rev-parse', 'HEAD^{tree}');
    guard(unchanged === (report.outcome === 'satisfied') && !(active.ticket === 'final' && active.corrections > 0 && unchanged),
      'Work result does not match Git evidence; only a new report may be requested');
  }
  private async verifyCandidate(active: Active, report: Report, candidate: string) {
    this.verifyOutcome(active, report, candidate);
    active.checks = await this.runChecks();
    this.repo.where(this.plan, this.state.head);
    guard(this.repo.tree(this.cwd) === candidate, 'Verification changed the candidate');
  }
  private runChecks() {
    return runChecks(this.plan.request.checks, this.cwd, this.signal, pid => {
      if (pid === undefined && this.state.checkGroup !== undefined) {
        guard(!groupAlive(this.state.checkGroup), 'Verification process group may still be active');
      }
      this.state.checkGroup = pid;
      this.checkpoint();
    });
  }
  private failedChecks(active: Active) {
    return active.checks.filter(c => !c.passed).map(c => `Failed check: ${c.label}`);
  }
  private async checkAndReview(active: Active, report: Report, candidate: string) {
    await this.verifyCandidate(active, report, candidate);
    const failures = this.failedChecks(active);
    if (!failures.length) {
      try { await this.collectReviews(active, candidate); }
      catch (error) {
        if (error instanceof RunFault) throw new ReviewInterrupted(error.message, { cause: error });
        throw new ReviewInterrupted('Independent review interrupted', { cause: error });
      }
    }
    active.preflight = true;
    return failures.length ? failures : this.required(active);
  }
  private unresolved(active: Active) {
    return this.state.consultationLog?.findLast(c => c.ticket === active.ticket && !c.resolution && !c.escalation);
  }
  private requireResolution(active: Active) {
    guard(!this.unresolved(active), 'Record the decision for the outstanding consultation or submit a dispute bound to it');
  }
  private boundDispute(active: Active, consultationId: string | undefined) {
    const pending = this.unresolved(active);
    guard(pending && pending.id === consultationId, 'Dispute does not match the outstanding consultation');
    return pending;
  }
  private candidate(active: Active, initial: string) {
    this.repo.where(this.plan, this.state.head);
    const tree = this.repo.tree(this.cwd);
    guard(tree === (active.candidate ?? initial), 'Candidate changed outside the Worker');
    return tree;
  }
  private recordChoice(active: Active, initial: string, decision: Choice) {
    const { consultationId, ...choice } = decision;
    const pending = this.unresolved(active);
    guard(consultationId === pending?.id && (!pending || pending.advice?.outcome === 'advised'), 'No matching completed advice to resolve');
    guard(choice.affectedTickets.every(n => this.plan.order.includes(n))
      && (active.ticket === 'final' || choice.affectedTickets.includes(active.ticket)), 'Decision affects tickets outside the assignment or approved Run');
    const resolution: Resolution = { ...choice, ...resolutionAlternatives(choice.choice, choice.alternatives, pending), by: 'worker',
      tree: this.candidate(active, initial) };
    if (pending) pending.resolution = resolution;
    else (this.state.workerChoices ??= []).push({ ticket: active.ticket, resolution });
    this.checkpoint();
  }
  private pauseForDecision(active: Active, report: Report, consultation?: Consultation, requiresReplan = false) {
    const { question, alternatives, consequences, recommendation } = report;
    guard(question && alternatives && consequences && recommendation, 'Incomplete decision evidence');
    const exhausted = active.questions >= this.limits.decisions;
    if (!exhausted) active.questions++;
    if (consultation) consultation.escalation = exhausted ? 'Developer decision cap exhausted' : question;
    active.question = { id: randomUUID(), text: question, alternatives, evidence: report.evidence, consequences, recommendation,
      consultationId: consultation?.id, requiresReplan: requiresReplan || exhausted };
    this.checkpoint();
  }
  private async advise(active: Active, initial: string, query: ConsultationRequest): Promise<AdviceReply> {
    const tree = this.candidate(active, initial);
    let consultation: Consultation;
    if ('consultationId' in query) {
      const pending = this.unresolved(active);
      guard(pending && pending.id === query.consultationId && pending.tree === tree,
        'No matching clarification or consultation on this tree');
      if ('clarification' in query) {
        guard(!pending.advice && pending.clarification && !pending.clarification.answer, 'Advisor clarification cap exhausted or no clarification requested');
        pending.clarification.answer = query.clarification;
      } else {
        guard(!pending.advice && (!pending.clarification || pending.clarification.answer),
          'Consultation already answered or awaiting Worker clarification');
      }
      consultation = pending;
    } else {
      const technical = query.category === 'technical';
      if (technical) {
        this.requireResolution(active);
        guard(active.consultations < Math.min(2, this.limits.consultations), 'Advisor consultation cap exhausted');
        active.consultations++;
      }
      consultation = { id: randomUUID(), ticket: active.ticket, tree, request: query };
      (this.state.consultationLog ??= []).push(consultation);
      if (!technical) {
        this.pauseForDecision(active, { ...query, outcome: 'plan_change', question: query.questions.join('\n') }, consultation, true);
        return { id: consultation.id, status: 'human-required' };
      }
    }
    this.checkpoint();
    try {
      const report = await this.askInSession(active, consultation);
      this.nestedFailure = undefined;
      const id = consultation.id;
      if (report.outcome === 'clarify' && !consultation.clarification) {
        guard(report.question, 'Advisor clarification has no question');
        consultation.clarification = { question: report.question, evidence: report.evidence };
        this.checkpoint();
        return { id, status: 'clarification', ...consultation.clarification };
      }
      consultation.advice = report;
      if (report.outcome === 'advised') {
        this.checkpoint();
        return { id, status: 'advised', advice: structuredClone(report) };
      }
      const escalation = report.outcome === 'clarify' ? { ...consultation.request, ...report } : report;
      this.pauseForDecision(active, escalation, consultation, report.outcome === 'plan_change');
      return { id, status: 'human-required' };
    } catch (error) {
      // A failed Advisor dispatch must not become a successful Worker result.
      this.nestedFailure = error;
      throw error;
    }
  }
  private async askInSession(active: Active, consultation: Consultation) {
    const relevant = (ticket: Ticket, affected: number[] = []) => active.ticket === 'final' || ticket === active.ticket
      || affected.includes(active.ticket) || (ticket !== 'final' && this.plan.request.groups[ticket] === this.plan.request.groups[active.ticket]);
    const advisory: Assignment['advisory'] = { consultation,
      history: (this.state.consultationLog ?? []).filter(c => c !== consultation && relevant(c.ticket, c.resolution?.affectedTickets)),
      choices: (this.state.workerChoices ?? []).filter(c => relevant(c.ticket, c.resolution.affectedTickets)) };
    if (this.advisor && !this.reusableAdvisor(this.advisor)) await this.discardAdvisor();
    this.advisor ??= await this.open('advisor');
    try { return await this.prompt(this.advisor, 'advisor', 'advice', active, consultation.tree, advisory); }
    catch (error) {
      if (!(error instanceof SessionFault || error instanceof MissingResult)) throw error;
      await this.discardAdvisor();
      this.advisor = await this.open('advisor');
      return this.prompt(this.advisor, 'advisor', 'advice', active, consultation.tree, advisory);
    }
  }
  private reusableAdvisor(session: Session) {
    try {
      const context = session.contextPercent();
      return context != null && Number.isFinite(context) && context >= 0 && context < this.limits.reusePercent;
    } catch { return false; }
  }
  private async discardAdvisor() {
    const session = this.advisor;
    this.advisor = undefined;
    if (session) await this.dispose(session);
  }
  private nestedFailure?: unknown;
  private required(active: Active) {
    return [...active.reports.standards!.required!, ...active.reports.spec!.required!];
  }
  private async collectReviews(active: Active, tree: string) {
    guard(this.repo.tree(this.cwd) === tree, 'Reviewed tree changed');
    const axes = await Promise.allSettled((['standards', 'spec'] as const).map(async axis => {
      while (!active.reports[axis]) {
        if (active.pendingReview?.[axis]) this.retryCount(active, axis);
        const session = await this.open(axis);
        try {
          const report = await this.prompt(session, axis, 'review', active, tree);
          guard(this.repo.tree(this.cwd) === tree, 'Reviewed tree changed');
          active.reports[axis] = report;
          this.checkpoint();
        } catch (error) {
          if (!(error instanceof MissingResult)) throw error;
          active.pendingReview ??= {};
          active.pendingReview[axis] = true;
          this.checkpoint();
        } finally { await this.dispose(session); }
      }
    }));
    for (const axis of axes) if (axis.status === 'rejected') throw axis.reason;
  }
  private async review(active: Active) {
    const tree = active.tree!;
    await this.collectReviews(active, tree);
    await this.revalidate();
    this.signal.throwIfAborted();
    this.repo.where(this.plan, this.state.head);
    guard(this.repo.tree(this.cwd) === tree, 'Reviewed tree changed');
    this.state.evidence.push({ ticket: active.ticket, tree, checks: active.checks, reports: active.reports, work: active.work });
    const required = this.required(active);
    if (required.length) this.correct(active, required);
    else if (active.work!.outcome === 'satisfied') this.finish({ ticket: active.ticket, state: active.ticket === 'final' ? 'verified' : 'satisfied' });
    else {
      active.stage = 'commit';
      active.subject = active.ticket === 'final'
        ? `Verify integration (${this.state.outcomes.filter(success).map(o => `#${o.ticket}`).join(', ')})`
        : `Implement ${this.plan.request.repo}#${active.ticket}`;
      this.checkpoint();
    }
  }
  private correct(active: Active, findings: string[]) {
    if (active.corrections >= (active.ticket === 'final' ? this.limits.finalCorrections : this.limits.corrections)) {
      this.state.phase = 'needs-attention';
      this.state.reason = 'Required corrections exhausted';
      return;
    }
    Object.assign(active, { stage: 'work', started: false, findings, corrections: active.corrections + 1, reports: {}, retries: {}, preflight: false, pendingReview: {}, sealed: undefined });
    delete active.work;
    delete active.tree;
    delete active.candidate;
    this.checkpoint();
  }
  private async commit(active: Active) {
    await this.revalidate();
    this.signal.throwIfAborted();
    const head = this.state.head;
    const { tree, subject } = active;
    guard(tree && subject, 'Commit has no reviewed tree or subject');
    if (this.repo.where(this.plan) === head) {
      const expected = active.commit ?? this.repo.createCommit(this.plan, head, tree, subject);
      if (!active.commit) {
        active.commit = expected;
        this.checkpoint();
      }
      this.repo.deliver(this.plan, head, tree, subject, expected);
      this.host.afterCommit?.();
    }
    guard(active.commit, 'HEAD changed without a journaled commit');
    const commit = this.repo.verifyCommit(this.plan, head, tree, subject, active.commit);
    if (active.ticket === 'final') {
      const checks = await this.runChecks();
      this.repo.verifyCommit(this.plan, head, tree, subject, commit);
      await this.revalidate();
      this.signal.throwIfAborted();
      this.repo.verifyCommit(this.plan, head, tree, subject, commit);
      this.state.integratedVerification = { commit, checks };
      if (checks.some(check => !check.passed)) {
        this.state.head = commit;
        this.finish({ ticket: 'final', state: 'blocked', commit, reason: 'Checks failed on the integrated correction HEAD' });
        this.state.reason = 'Checks failed on the integrated correction HEAD';
        return;
      }
    }
    this.state.head = commit;
    this.finish({ ticket: active.ticket, state: 'integrated', commit });
  }
  private finish(outcome: Outcome) {
    this.state.outcomes.push(outcome);
    delete this.state.active;
    this.state.failures = outcome.state === 'blocked' ? this.state.failures + 1 : 0;
    if (outcome.ticket === 'final') {
      this.state.phase = outcome.state === 'blocked' ? 'needs-attention'
        : this.plan.order.every(n => this.state.outcomes.some(o => o.ticket === n && success(o))) ? 'completed' : 'partial';
    } else if (this.state.failures >= this.limits.failures) this.state.phase = 'paused';
    this.checkpoint();
  }
}
