import {
  contentText, fauxAssistantMessage, fauxProvider, fauxToolCall, getCurrentTools,
  type FauxResponseStep,
} from "@earendil-works/pi-ai";
import {
  createAgentSession, createExtensionRuntime, defineTool, ModelRuntime, SessionManager, SettingsManager,
  type AgentSession, type ResourceLoader, type ToolDefinition,
} from "@earendil-works/pi-coding-agent";
import { strict as assert } from "node:assert";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

export type Ticket = "A1" | "B" | "A2";
export type Trace = (event: string, fields?: Record<string, unknown>) => void;
export const candidate = (ticket: Ticket) => `${ticket}.txt`;
export const expected = (ticket: Ticket) => `synthetic result for ${ticket}\n`;

const emptyResources: ResourceLoader = {
  getExtensions: () => ({ extensions: [], errors: [], runtime: createExtensionRuntime() }),
  getSkills: () => ({ skills: [], diagnostics: [] }),
  getPrompts: () => ({ prompts: [], diagnostics: [] }),
  getThemes: () => ({ themes: [], diagnostics: [] }),
  getAgentsFiles: () => ({ agentsFiles: [] }),
  getSystemPrompt: () => "Execute the provided synthetic fixture task only.",
  getSystemPromptSource: () => undefined,
  getAppendSystemPrompt: () => [],
  getAppendSystemPromptSources: () => [],
  extendResources: () => {},
  reload: async () => {},
};

const reply = (text: string) => ({ content: [{ type: "text" as const, text }], details: undefined });
const schema = { type: "object", properties: {}, additionalProperties: false } as const;

export function createRoles(root: string, worktree: string, record: Trace) {
  const roles = new Map<AgentSession, ModelRuntime>();
  const workers = new Map<string, Awaited<ReturnType<typeof openRole>>>();
  let advisor: Awaited<ReturnType<typeof openRole>> | undefined;
  let activeTicket: Ticket | undefined;
  let reviewed = false;

  async function openRole(name: string, tools: ToolDefinition[]) {
    const faux = fauxProvider({ provider: `fixture-${name}`, models: [{ id: "synthetic", contextWindow: 16_384 }] });
    const runtime = await ModelRuntime.create({ authPath: join(root, "role-auth.json"), modelsPath: join(root, "role-models.json") });
    const allowed = tools.map(({ name }) => name).sort();
    let session: AgentSession;
    try {
      runtime.registerNativeProvider(faux.provider);
      ({ session } = await createAgentSession({
        cwd: worktree, agentDir: join(root, "role-config"), modelRuntime: runtime, model: faux.getModel(),
        resourceLoader: emptyResources, sessionManager: SessionManager.inMemory(worktree),
        settingsManager: SettingsManager.inMemory({ compaction: { enabled: false }, retry: { enabled: false } }),
        customTools: tools, tools: allowed, thinkingLevel: "off",
      }));
    } catch (error) {
      await runtime.dispose();
      throw error;
    }
    roles.set(session, runtime);
    try {
      assert.deepEqual(session.getActiveToolNames().sort(), allowed);
      record("role", { name, session: session.sessionId, tools: allowed, pid: process.pid,
        context: session.getContextUsage()?.tokens ?? null });
      return { session, faux, allowed };
    } catch (error) {
      await closeRole(session);
      throw error;
    }
  }

  async function closeRole(session: AgentSession) {
    const runtime = roles.get(session);
    if (!runtime) return;
    roles.delete(session);
    try {
      session.dispose();
    } finally {
      await runtime.dispose();
    }
    record("role-closed", { session: session.sessionId });
  }

  async function prompt(role: Awaited<ReturnType<typeof openRole>>, text: string, steps: FauxResponseStep[]) {
    role.faux.setResponses(steps.map((step) => (context, options, state, model) => {
      assert.deepEqual(getCurrentTools(context.messages).map(({ name }) => name).sort(), role.allowed);
      return typeof step === "function" ? step(context, options, state, model) : step;
    }));
    await role.session.prompt(text);
    const last = role.session.messages.at(-1);
    if (last?.role !== "assistant" || last.stopReason === "error" || last.stopReason === "aborted") {
      throw new Error(last?.role === "assistant" ? last.errorMessage : "No assistant result");
    }
    assert.equal(role.faux.getPendingResponseCount(), 0);
    return role.session.getLastAssistantText();
  }

  function readOnly(name: string, file: string) {
    return defineTool({ name, label: name, description: "Read one fixture file", parameters: schema,
      execute: async () => reply(readFileSync(join(worktree, file), "utf8")) });
  }

  function readAndReport(name: string, value: string, report: string): FauxResponseStep[] {
    return [fauxAssistantMessage(fauxToolCall(name, {})), ({ messages }) => {
      const tool = messages.at(-1);
      assert.equal(tool?.role, "toolResult");
      if (tool?.role === "toolResult") assert.deepEqual(tool.content, reply(value).content);
      return fauxAssistantMessage(report);
    }];
  }

  const requireTicket = () => {
    assert.ok(activeTicket, "No current assignment");
    return activeTicket;
  };
  const workerTools = [
    defineTool({ name: "ask_advisor", label: "Advisor", description: "Consult shared fixture Advisor", parameters: schema,
      execute: async () => {
        advisor ??= await openRole("advisor", [readOnly("read_seed", "seed.txt")]);
        const ticket = requireTicket();
        const advice = await prompt(advisor, `Advise on ${ticket}`, readAndReport("read_seed", "synthetic seed\n", `Advisor: use the seed for ${ticket}`));
        assert.ok(advice);
        record("advice", { ticket, session: advisor.session.sessionId });
        return reply(advice);
      } }),
    defineTool({ name: "write_candidate", label: "Candidate", description: "Write only the assigned fixture file", parameters: schema,
      execute: async () => {
        const ticket = requireTicket();
        writeFileSync(join(worktree, candidate(ticket)), expected(ticket), { flag: "wx" });
        return reply("candidate saved");
      } }),
    defineTool({ name: "request_review", label: "Review", description: "Request both independent fixture reviews", parameters: schema,
      execute: async () => {
        const ticket = requireTicket();
        const reports = await Promise.allSettled(["standards", "spec"].map(async (axis) => {
          const role = await openRole(axis, [readOnly("read_candidate", candidate(ticket))]);
          try {
            const report = await prompt(role, `${axis} review of ${ticket}`,
              readAndReport("read_candidate", expected(ticket), `${axis}: accepted ${ticket}`));
            assert.ok(report);
            record("review", { axis, ticket, session: role.session.sessionId });
            return report;
          } finally {
            await closeRole(role.session);
          }
        }));
        const summary = reports.map((result) => {
          if (result.status === "rejected") throw result.reason;
          return result.value;
        }).join("\n");
        reviewed = true;
        return reply(summary);
      } }),
  ];

  function nextTool(previous: string, next: string): FauxResponseStep {
    return ({ messages }) => {
      const tool = messages.at(-1);
      assert.equal(tool?.role, "toolResult");
      if (tool?.role === "toolResult") assert.deepEqual(tool.content, reply(previous).content);
      return fauxAssistantMessage(next ? fauxToolCall(next, {}) : "done");
    };
  }

  return {
    async run(ticket: Ticket, signal: AbortSignal, hold: boolean) {
      const group = ticket === "B" ? "b" : "a";
      let worker = workers.get(group);
      const usage = worker?.session.getContextUsage();
      const reused = worker !== undefined && usage?.percent != null && usage.percent < 45;
      if (!worker || (ticket === "A2" && !reused)) {
        if (worker) await closeRole(worker.session);
        worker = await openRole(`worker-${group}`, workerTools);
        workers.set(group, worker);
      }
      signal.throwIfAborted();
      const session = worker.session;
      const abort = () => { void session.abort(); };
      signal.addEventListener("abort", abort, { once: true });
      activeTicket = ticket;
      reviewed = false;
      try {
        assert.equal(await prompt(worker, `Work on ${ticket}`, [
          async (context, options) => {
            if (ticket === "A2") {
              const hasA1 = context.messages.some((message) => message.role === "user" && contentText(message.content) === "Work on A1");
              assert.equal(hasA1, reused);
            }
            if (hold) {
              record("holding", { ticket });
              await new Promise<void>((resolve) => {
                if (options?.signal?.aborted) resolve();
                else options?.signal?.addEventListener("abort", () => resolve(), { once: true });
              });
              options?.signal?.throwIfAborted();
            }
            return fauxAssistantMessage(fauxToolCall("ask_advisor", {}));
          }, nextTool(`Advisor: use the seed for ${ticket}`, "write_candidate"),
          nextTool("candidate saved", "request_review"),
          nextTool(`standards: accepted ${ticket}\nspec: accepted ${ticket}`, ""),
        ]), "done");
        assert.ok(reviewed);
        return { worker: session.sessionId, context: session.getContextUsage()?.tokens ?? null };
      } finally {
        activeTicket = undefined;
        signal.removeEventListener("abort", abort);
      }
    },
    async dispose() {
      await Promise.all([...roles.keys()].map(closeRole));
    },
  };
}
