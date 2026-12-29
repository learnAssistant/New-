import { z } from "zod";
import { api } from "../../api/baseApi";

export type Model = {
  name: string;
  provider: "openai" | "gemini";
  model: string;
  input_price: number;
  output_price: number;
  enabled: boolean;
  available: boolean;
};
export type Gateway = {
  default: string;
  fallbacks: string[];
  retries: number;
  delay: number;
  timeout: number;
  budget_micros: number;
};
export type Models = { items: Model[]; settings: Gateway };
export type Attempt = {
  id: number;
  job_id: number;
  model: string;
  status: string;
  input_tokens: number;
  output_tokens: number;
  cost_picos: number;
  duration_ms: number;
  created_at: number;
};
export type Usage = {
  items: Attempt[];
  total_picos: number;
  last_30_days_picos: number;
  forecast_90_days_picos: number;
};
export type Folder = { id: number; label: string; indexed: number };
export type Source = {
  path: string;
  grant_id: number;
  offset: number;
  passage: string;
  score: number;
  keyword_score: number;
  vector_score: number;
};
export type Answer = {
  found: boolean;
  answer: string;
  sources: Source[];
  possible_conflict: { path: string; values: string[] }[];
  method: string;
};
export type Stored<T> = {
  id: number;
  name: string;
  version: number;
  updated_at: number;
  data: T;
};
export type Rules = {
  dry_run: boolean;
  task_create: "deny" | "approval" | "allow";
  event_create: "deny" | "approval" | "allow";
  redact: boolean;
};
export type Approval = {
  action?: string;
  name: string;
  title: string;
  body: string;
  state: string;
  expires_at: number;
  record_id: number | null;
};
export type Audit = {
  items: {
    id: number;
    action: string;
    detail: unknown;
    created_at: number;
    digest: string;
  }[];
  valid: boolean;
  checked: number;
  first_invalid: number | null;
};
export type Memory = {
  id: number;
  version: number;
  data: { title: string; fact: string; source: string; confidence: number };
};
export type Step = {
  kind: "text" | "task" | "approval" | "repeat" | "condition" | "subworkflow";
  value: string;
  count: number;
  condition: string;
};
export type Workflow = { title: string; steps: Step[] };
export type Custom = { name: string; instructions: string; keywords: string[] };
export type Run = {
  id: number;
  title: string;
  state: string;
  progress: number;
  output: string;
  error: string | null;
  run: {
    kind: string;
    text: string;
    simulate: boolean;
    parent_id: number | null;
  };
};
export type Quality = {
  cases: Stored<{ question: string; expected: string }>[];
  results: Stored<{
    score: number | null;
    count: number;
    results: { question: string; passed: boolean }[];
  }>[];
};
const objectList = z.object({ items: z.array(z.unknown()) }).passthrough();
const responseSchemas: Record<string, z.ZodType> = {
  models: z.object({
    items: z.array(
      z.object({
        name: z.string(),
        provider: z.enum(["openai", "gemini"]),
        model: z.string(),
        input_price: z.number(),
        output_price: z.number(),
        enabled: z.boolean(),
        available: z.boolean(),
      }),
    ),
    settings: z.object({
      default: z.string(),
      fallbacks: z.array(z.string()),
      retries: z.number(),
      delay: z.number(),
      timeout: z.number(),
      budget_micros: z.number(),
    }),
  }),
  knowledge: z.object({
    folders: z.array(
      z.object({ id: z.number(), label: z.string(), indexed: z.number() }),
    ),
  }),
  usage: z.object({
    items: z.array(z.unknown()),
    total_picos: z.number(),
    last_30_days_picos: z.number(),
    forecast_90_days_picos: z.number(),
  }),
  rules: z.object({
    dry_run: z.boolean(),
    task_create: z.enum(["deny", "approval", "allow"]),
    event_create: z.enum(["deny", "approval", "allow"]),
    redact: z.boolean(),
  }),
  quality: z.object({
    cases: z.array(z.unknown()),
    results: z.array(z.unknown()),
  }),
  audit: z.object({
    items: z.array(z.unknown()),
    valid: z.boolean(),
    checked: z.number(),
    first_invalid: z.number().nullable(),
  }),
  "privacy/export": z.object({
    workspace: z.array(z.unknown()),
    domain: z.array(z.unknown()),
    assistant: z.array(z.unknown()),
  }),
};
export const assistantApi = api.injectEndpoints({
  endpoints: (b) => ({
    assistantRead: b.query<unknown, string>({
      async queryFn(path, _api, _extra, baseQuery) {
        const result = await baseQuery({ path: "/api/v1/assistant/" + path });
        if (result.error) return { error: result.error };
        const schema =
          responseSchemas[path] ??
          (path.startsWith("usage/") ? responseSchemas.usage : objectList);
        const parsed = schema.safeParse(result.data);
        return parsed.success
          ? { data: parsed.data }
          : {
              error: {
                code: "INVALID_RESPONSE",
                message:
                  "Invalid assistant response. Reload or check the local backend.",
              },
            };
      },
      providesTags: ["Assistant"],
    }),
    assistantWrite: b.mutation<
      unknown,
      { path: string; body: unknown; key?: string }
    >({
      query: ({ path, body, key }) => ({
        idempotencyKey: key,
        path: "/api/v1/assistant/" + path,
        method: "POST",
        body,
      }),
      invalidatesTags: ["Assistant", "Jobs", "Workspace", "Calendar"],
    }),
  }),
});
export const {
  useAssistantReadQuery,
  useLazyAssistantReadQuery,
  useAssistantWriteMutation,
} = assistantApi;
export function useData<T>(path: string, pollingInterval = 0) {
  const q = useAssistantReadQuery(path, { pollingInterval });
  return { ...q, data: q.data as T | undefined };
}
export const dollars = (picos: number) => "$" + (picos / 1e12).toFixed(6);
