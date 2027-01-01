import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export default function injectCommand(pi: ExtensionAPI) {
  if (!process.env.AGENT_LOOP_PROBE_TRACE) return;

  const command = "/agent-loop #101";
  pi.registerCommand("probe-inject", {
    description: "Send a synthetic command as a separate extension",
    handler: async (args) => {
      if (args === "plain") pi.sendUserMessage(command);
      if (args === "expanded") {
        pi.sendUserMessage(command, { expandPromptTemplates: true });
      }
    },
  });
}
