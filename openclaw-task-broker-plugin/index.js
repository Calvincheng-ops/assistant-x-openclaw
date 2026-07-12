import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";

const textResult = (value) => ({
  content: [{ type: "text", text: JSON.stringify(value) }],
  structuredContent: value,
});

async function request(baseUrl, path, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10_000);
  try {
    const response = await fetch(`${baseUrl}${path}`, {
      ...options,
      headers: { "content-type": "application/json", ...(options.headers || {}) },
      signal: controller.signal,
    });
    const body = await response.json().catch(() => ({ error: `HTTP ${response.status}` }));
    if (!response.ok) throw new Error(body.error || `Task Broker HTTP ${response.status}`);
    return body;
  } finally {
    clearTimeout(timer);
  }
}

const object = (properties, required = []) => ({
  type: "object",
  additionalProperties: false,
  properties,
  required,
});
const string = (description, extra = {}) => ({ type: "string", description, ...extra });

export default definePluginEntry({
  id: "jarvis-task-broker",
  name: "Jarvis Task Broker",
  description: "Local FIFO task broker tools",
  register(api) {
    const baseUrl = (api.pluginConfig?.baseUrl || "http://127.0.0.1:18790").replace(/\/$/, "");

    api.registerTool({
      name: "task_submit",
      description: "Submit an execution task to Executor. Use task_id only to resume a waiting task with user input.",
      parameters: object({
        instruction: string("Complete, self-contained task instruction for Executor"),
        summary: string("Short user-facing task summary"),
        task_id: string("Existing waiting task id to resume"),
      }, ["instruction"]),
      async execute(_id, params) {
        return textResult(await request(baseUrl, "/tasks", {
          method: "POST",
          body: JSON.stringify(params),
        }));
      },
    });

    api.registerTool({
      name: "task_progress",
      description: "Update an Executor task only at an important stage, when blocked, failed, or cancelled.",
      parameters: object({
        task_id: string("Task id"),
        status: string("Task state", { enum: ["running", "waiting_user", "failed", "cancelled"] }),
        stage: string("Short stable stage name"),
        message: string("One concise user-facing sentence"),
      }, ["task_id", "status", "stage", "message"]),
      async execute(_id, params) {
        return textResult(await request(baseUrl, `/tasks/${encodeURIComponent(params.task_id)}/progress`, {
          method: "POST",
          body: JSON.stringify(params),
        }));
      },
    });

    api.registerTool({
      name: "task_status",
      description: "Get the current queue or one task's current stage. Do not poll repeatedly unless the user asks.",
      parameters: object({ task_id: string("Optional task id") }),
      async execute(_id, params) {
        const suffix = params.task_id ? `/${encodeURIComponent(params.task_id)}` : "";
        return textResult(await request(baseUrl, `/tasks${suffix}`));
      },
    });

    api.registerTool({
      name: "task_cancel",
      description: "Cancel the current task, one specified task, or all tasks.",
      parameters: object({
        scope: string("Cancellation scope", { enum: ["current", "task", "all"] }),
        task_id: string("Required when scope is task"),
      }, ["scope"]),
      async execute(_id, params) {
        return textResult(await request(baseUrl, "/tasks/cancel", {
          method: "POST",
          body: JSON.stringify(params),
        }));
      },
    });
  },
});
