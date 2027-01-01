import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { appendFileSync } from "node:fs";

// Probe only: there is no preparation, approval, or Worker dispatch path.
export default function observeCommand(pi: ExtensionAPI) {
  const trace = process.env.AGENT_LOOP_PROBE_TRACE;
  if (!trace) return;
  const record = (event: Record<string, unknown>) => appendFileSync(trace, `${JSON.stringify(event)}\n`);

  pi.on("session_start", (_event, ctx) => {
    record({ event: "start", mode: ctx.mode, tools: pi.getActiveTools() });
    ctx.ui.setStatus("provenance-probe", "Provenance probe ready");
  });

  pi.on("input", (event) => {
    record({ event: "input", source: event.source, text: event.text });
    return { action: "handled" };
  });

  pi.on("agent_start", () => {
    record({ event: "unexpected-agent-start" });
  });

  pi.registerCommand("agent-loop", {
    description: "Observe command delivery without preparing a Run",
    handler: async (args, ctx) => {
      record({ event: "command", args, mode: ctx.mode, hasUI: ctx.hasUI, idle: ctx.isIdle() });
    },
  });
}
