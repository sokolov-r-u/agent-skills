import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { strict as assert } from "node:assert";
import { execFileSync } from "node:child_process";
import { appendFileSync, existsSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { candidate, createRoles, expected, type Ticket, type Trace } from "./native-roles.ts";

const tickets: readonly Ticket[] = ["A1", "B", "A2"];
const branch = "agent-loop-fixture";
const subject = (ticket: Ticket) => `Fixture ${ticket}`;

function waitForAbort(signal: AbortSignal) {
  if (signal.aborted) return Promise.resolve();
  return new Promise<void>((resolve) => signal.addEventListener("abort", () => resolve(), { once: true }));
}

// Synthetic, disposable Git/session exercise. Never load from project configuration.
export default function nativeRun(pi: ExtensionAPI) {
  const root = process.env.AGENT_LOOP_FIXTURE_ROOT;
  const trace = process.env.AGENT_LOOP_PROBE_TRACE;
  if (!root || !trace || process.cwd() !== root) return;

  const repo = join(root, "repo");
  const worktree = join(root, "worktree");
  const checkpoint = join(repo, ".git", "agent-loop-fixture.json");
  const record: Trace = (event, fields) => appendFileSync(trace, `${JSON.stringify({ event, ...fields })}\n`);
  const gitAt = (cwd: string, ...args: string[]) => execFileSync("git", args, { cwd, encoding: "utf8", timeout: 5000 });
  const git = (...args: string[]) => gitAt(worktree, ...args).trim();
  const roles = createRoles(root, worktree, record);
  let phase: "idle" | "planning" | "running" | "pausing" | "paused" | "complete" | "blocked" = "idle";
  let active: Ticket | undefined;
  let running: Promise<void> | undefined;
  let controller: AbortController | undefined;
  let heldB = false;
  let exiting = false;

  function update(ctx: ExtensionContext, label: string) {
    ctx.ui.setStatus("agent-loop-fixture", label);
  }

  function save(base: string, completed: number) {
    writeFileSync(`${checkpoint}.new`, JSON.stringify({ version: 1, base, completed }), { mode: 0o600 });
    renameSync(`${checkpoint}.new`, checkpoint);
  }

  function load() {
    const parsed: unknown = JSON.parse(readFileSync(checkpoint, "utf8"));
    assert.ok(parsed && typeof parsed === "object" && "version" in parsed && parsed.version === 1);
    assert.ok("base" in parsed && typeof parsed.base === "string" && /^[a-f0-9]{40,64}$/.test(parsed.base));
    assert.ok("completed" in parsed && typeof parsed.completed === "number" && Number.isInteger(parsed.completed));
    assert.ok(parsed.completed >= 0 && parsed.completed <= tickets.length);
    return { base: parsed.base, completed: parsed.completed };
  }

  function reconcile() {
    const { base, completed } = load();
    assert.equal(git("rev-parse", "--path-format=absolute", "--git-common-dir"),
      gitAt(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").trim());
    assert.equal(git("symbolic-ref", "--short", "HEAD"), branch);
    assert.equal(git("status", "--porcelain"), "");
    const commits = git("rev-list", "--first-parent", "--reverse", `${base}..HEAD`).split("\n").filter(Boolean);
    assert.ok(commits.length >= completed && commits.length <= Math.min(completed + 1, tickets.length));
    let parent = base;
    for (const [index, sha] of commits.entries()) {
      const ticket = tickets[index];
      assert.equal(git("show", "-s", "--format=%P", sha), parent);
      assert.equal(git("show", "-s", "--format=%s", sha), subject(ticket));
      assert.equal(git("diff", "--name-status", parent, sha), `A\t${candidate(ticket)}`);
      assert.equal(gitAt(worktree, "show", `${sha}:${candidate(ticket)}`), expected(ticket));
      parent = sha;
      if (index >= completed) {
        save(base, index + 1);
        record("recovered", { ticket, sha });
      }
    }
    assert.equal(git("rev-parse", "HEAD"), parent);
    return { base, completed: commits.length };
  }

  function start(ctx: ExtensionContext) {
    assert.ok(!running);
    phase = "running";
    controller = new AbortController();
    const signal = controller.signal;
    running = run(ctx, signal).catch((error: unknown) => {
      if (signal.aborted && !exiting) {
        phase = "paused";
        record("paused", { ticket: active });
        update(ctx, `Paused before ${active}`);
      } else if (!exiting) {
        phase = "blocked";
        const reason = error instanceof Error ? error.message : String(error);
        record("blocked", { reason });
        update(ctx, "Fixture blocked");
      }
    }).finally(() => { running = undefined; active = undefined; });
  }

  async function run(ctx: ExtensionContext, signal: AbortSignal) {
    const { base, completed } = reconcile();
    for (const [index, ticket] of tickets.entries()) {
      if (index < completed) continue;
      signal.throwIfAborted();
      active = ticket;
      record("dispatch", { ticket });
      update(ctx, `${ticket} running`);
      const hold = ticket === "B" && !heldB;
      if (hold) heldB = true;
      const evidence = await roles.run(ticket, signal, hold);
      signal.throwIfAborted();
      assert.equal(git("status", "--porcelain"), `?? ${candidate(ticket)}`);
      git("add", "--", candidate(ticket));
      git("commit", "-m", subject(ticket));
      record("commit", { ticket, ...evidence, sha: git("rev-parse", "HEAD") });
      if (ticket === "A1" && process.env.AGENT_LOOP_FIXTURE_INTERRUPT === "1") {
        record("after-commit", { ticket });
        update(ctx, "Commit saved, checkpoint pending");
        await waitForAbort(signal);
        signal.throwIfAborted();
      }
      save(base, index + 1);
    }
    phase = "complete";
    record("complete");
    update(ctx, "Fixture complete");
  }

  pi.on("session_start", (_event, ctx) => {
    record("ready", { pid: process.pid, mode: ctx.mode });
    update(ctx, "Native fixture ready");
  });
  pi.on("session_shutdown", async () => {
    exiting = true;
    controller?.abort();
    await running;
    await roles.dispose();
    record("shutdown");
  });
  pi.on("input", (event, ctx) => {
    if (event.source === "interactive" && event.text === "What is running?" && active && phase === "running") {
      record("answer", { ticket: active, phase });
      update(ctx, `${active} is running`);
      return { action: "handled" };
    }
    return { action: "handled" };
  });
  pi.registerCommand("agent-loop", {
    description: "Run the offline synthetic A/B/A fixture in this window",
    handler: async (args, ctx) => {
      if (ctx.mode !== "tui") return;
      if (args === "pause" && phase === "running") {
        phase = "pausing";
        record("pause-requested", { ticket: active });
        controller?.abort();
        return;
      }
      if (args === "resume" && (phase === "idle" || phase === "paused") && !running && existsSync(checkpoint)) {
        start(ctx);
        return;
      }
      if (args || phase !== "idle" || existsSync(checkpoint)) return;
      phase = "planning";
      const base = gitAt(repo, "rev-parse", "HEAD").trim();
      record("plan", { base });
      const approval = await ctx.ui.input(`Synthetic plan A1, B, A2\nBase ${base}\nWorktree ${worktree}\nType approve to run offline`);
      if (approval !== "approve" || gitAt(repo, "rev-parse", "HEAD").trim() !== base) {
        phase = "idle";
        record("cancelled");
        return;
      }
      gitAt(repo, "worktree", "add", "-b", branch, worktree, base);
      save(base, 0);
      start(ctx);
    },
  });
}
