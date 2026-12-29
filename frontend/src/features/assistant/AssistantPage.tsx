import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  useData,
  useAssistantWriteMutation,
  useLazyAssistantReadQuery,
  dollars,
  type Models,
  type Model,
  type Gateway,
  type Usage,
  type Folder,
  type Answer,
  type Run,
  type Memory,
  type Rules,
  type Approval,
  type Audit,
  type Stored,
  type Custom,
  type Workflow,
  type Step,
  type Quality,
} from "./assistantApi";
import { messageOf, useWriteKeys } from "../jobs/utils";
import styles from "./Assistant.module.scss";

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className={styles.panel}>
      <h3>{title}</h3>
      {children}
    </section>
  );
}
function Button({
  children,
  onClick,
  disabled = false,
  secondary = false,
}: {
  children: ReactNode;
  onClick: () => void;
  disabled?: boolean;
  secondary?: boolean;
}) {
  return (
    <button
      className={"button " + (secondary ? "secondary" : "primary")}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className={styles.field}>
      {label}
      {children}
    </label>
  );
}
function Status({
  loading,
  error,
  empty,
}: {
  loading: boolean;
  error: boolean;
  empty?: boolean;
}) {
  return loading ? (
    <p role="status">Loading…</p>
  ) : error ? (
    <p role="alert">
      Could not load from the local backend. Check the connection.
    </p>
  ) : empty ? (
    <p className={styles.muted}>No records yet.</p>
  ) : null;
}
function useCommand() {
  const keys = useWriteKeys();
  const [send, { isLoading }] = useAssistantWriteMutation();
  const [message, setMessage] = useState("");
  async function run(path: string, body: unknown, success?: string) {
    setMessage("");
    try {
      const sig = JSON.stringify([path, body]);
      const r = await send({ path, body, key: keys.key(sig) }).unwrap();
      keys.done(sig);
      setMessage(success ?? "Saved.");
      return r;
    } catch (e) {
      setMessage(messageOf(e));
      return undefined;
    }
  }
  return { run, isLoading, message };
}
function Note({ message }: { message: string }) {
  return message ? (
    <p className={styles.notice} role="status">
      {message}
    </p>
  ) : null;
}
function download(name: string, content: string, type = "application/json") {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const initialModel: Omit<Model, "available"> = {
  name: "",
  provider: "openai",
  model: "",
  input_price: 0,
  output_price: 0,
  enabled: true,
};
function ModelsPage() {
  const q = useData<Models>("models"),
    c = useCommand();
  const [draft, setDraft] = useState(initialModel);
  const [config, setConfig] = useState<Gateway | null>(null);
  const [confirm, setConfirm] = useState(false);
  const current = config ?? q.data?.settings;
  return (
    <>
      <div className={styles.grid}>
        <Panel title="Model catalog">
          <Status
            loading={q.isLoading}
            error={q.isError}
            empty={!q.data?.items.length}
          />
          {q.data?.items.map((m) => (
            <div className={styles.row} key={m.name}>
              <div>
                <strong>{m.name}</strong>
                <small>
                  {m.provider} · {m.model}
                </small>
                <small>
                  Input ${m.input_price / 1e6} / output ${m.output_price / 1e6}{" "}
                  per million tokens
                </small>
              </div>
              <span className={styles.pill}>
                {m.available ? "Available" : "Unavailable"}
              </span>
              <Button
                secondary
                onClick={() =>
                  setDraft({
                    name: m.name,
                    provider: m.provider,
                    model: m.model,
                    input_price: m.input_price,
                    output_price: m.output_price,
                    enabled: m.enabled,
                  })
                }
              >
                Edit
              </Button>
            </div>
          ))}
        </Panel>
        <Panel title="Add or update a model">
          <Field label="Display name">
            <input
              value={draft.name}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            />
          </Field>
          <Field label="Provider">
            <select
              value={draft.provider}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  provider: e.target.value as Model["provider"],
                })
              }
            >
              <option value="openai">OpenAI</option>
              <option value="gemini">Gemini</option>
            </select>
          </Field>
          <Field label="Provider model ID">
            <input
              value={draft.model}
              onChange={(e) => setDraft({ ...draft, model: e.target.value })}
            />
          </Field>
          <div className={styles.grid}>
            <Field label="Input USD / million">
              <input
                type="number"
                min="0"
                step=".01"
                value={draft.input_price / 1e6}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    input_price: Math.round(+e.target.value * 1e6),
                  })
                }
              />
            </Field>
            <Field label="Output USD / million">
              <input
                type="number"
                min="0"
                step=".01"
                value={draft.output_price / 1e6}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    output_price: Math.round(+e.target.value * 1e6),
                  })
                }
              />
            </Field>
          </div>
          <label>
            <input
              type="checkbox"
              checked={draft.enabled}
              onChange={(e) =>
                setDraft({ ...draft, enabled: e.target.checked })
              }
            />{" "}
            Enabled
          </label>
          <p className={styles.muted}>
            Keys are read from backend environment variables only.
          </p>
          <Button
            disabled={!draft.name || !draft.model || c.isLoading}
            onClick={() => void c.run("models", draft)}
          >
            Save model
          </Button>
        </Panel>
      </div>
      {current && (
        <Panel title="Default & fallback policy">
          <div className={styles.grid}>
            <Field label="Default model">
              <select
                value={current.default}
                onChange={(e) =>
                  setConfig({ ...current, default: e.target.value })
                }
              >
                <option value="">No default</option>
                {q.data?.items.map((m) => (
                  <option key={m.name} value={m.name} disabled={!m.available}>
                    {m.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Fallback names (comma-separated, order matters)">
              <input
                value={current.fallbacks.join(",")}
                onChange={(e) =>
                  setConfig({
                    ...current,
                    fallbacks: e.target.value.split(","),
                  })
                }
              />
            </Field>
            <Field label="Retries">
              <input
                type="number"
                min="0"
                max="3"
                value={current.retries}
                onChange={(e) =>
                  setConfig({ ...current, retries: +e.target.value })
                }
              />
            </Field>
            <Field label="Retry delay (seconds)">
              <input
                type="number"
                min="0"
                max="10"
                value={current.delay}
                onChange={(e) =>
                  setConfig({ ...current, delay: +e.target.value })
                }
              />
            </Field>
            <Field label="Timeout (seconds)">
              <input
                type="number"
                min="1"
                max="90"
                value={current.timeout}
                onChange={(e) =>
                  setConfig({ ...current, timeout: +e.target.value })
                }
              />
            </Field>
            <Field label="Total budget (USD)">
              <input
                type="number"
                min="0"
                value={current.budget_micros / 1e6}
                onChange={(e) =>
                  setConfig({
                    ...current,
                    budget_micros: Math.round(+e.target.value * 1e6),
                  })
                }
              />
            </Field>
          </div>
          <label>
            <input
              type="checkbox"
              checked={confirm}
              onChange={(e) => setConfirm(e.target.checked)}
            />{" "}
            Confirm a more expensive default
          </label>
          <Button
            disabled={c.isLoading}
            onClick={() =>
              void c.run("models/settings", {
                ...current,
                fallbacks: current.fallbacks
                  .map((x) => x.trim())
                  .filter(Boolean),
                confirm_expensive: confirm,
              })
            }
          >
            Save policy
          </Button>
        </Panel>
      )}
      <Note message={c.message} />
    </>
  );
}
function UsagePage() {
  const q = useData<Usage>("usage", 5000),
    [budget, setBudget] = useState(10);
  const d = q.data;
  return (
    <>
      <Status loading={q.isLoading} error={q.isError} />
      {d && (
        <>
          <div className={styles.stats}>
            {[
              ["Recorded total", d.total_picos],
              ["Last 30 days", d.last_30_days_picos],
              ["90-day estimate", d.forecast_90_days_picos],
            ].map(([label, val]) => (
              <div key={label}>
                <small>{label}</small>
                <strong>{dollars(Number(val))}</strong>
              </div>
            ))}
          </div>
          <Panel title="Budget scenario">
            <Field label={"Quarterly budget: $" + budget}>
              <input
                type="range"
                min="0"
                max="100"
                value={budget}
                onChange={(e) => setBudget(+e.target.value)}
              />
            </Field>
            <progress
              value={Math.min(budget || 1, d.forecast_90_days_picos / 1e12)}
              max={budget || 1}
            />
            <p>
              {d.forecast_90_days_picos / 1e12 > budget
                ? "Forecast exceeds budget."
                : "Forecast within budget."}{" "}
              Assumes the last 30 days repeat; failed attempts with unknown
              usage are not billed in this ledger.
            </p>
          </Panel>
          <Panel title="Attempt ledger">
            <div className={styles.table}>
              <table>
                <thead>
                  <tr>
                    {[
                      "Job",
                      "Model",
                      "Outcome",
                      "Input / output",
                      "Cost",
                      "Time",
                    ].map((h) => (
                      <th key={h}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {d.items.map((r) => (
                    <tr key={r.id}>
                      <td>#{r.job_id}</td>
                      <td>{r.model}</td>
                      <td>{r.status}</td>
                      <td>
                        {r.input_tokens} / {r.output_tokens}
                      </td>
                      <td>{dollars(r.cost_picos)}</td>
                      <td>{r.duration_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!d.items.length && <p>No model calls recorded.</p>}
          </Panel>
        </>
      )}
    </>
  );
}
function Documents() {
  const q = useData<{ folders: Folder[] }>("knowledge", 4000),
    c = useCommand();
  const [folder, setFolder] = useState(""),
    [question, setQuestion] = useState(""),
    [answer, setAnswer] = useState<Answer | null>(null);
  const [job, setJob] = useState<number | null>(null);
  async function index(repair: boolean) {
    const r = await c.run(
      "knowledge/index",
      { grant_id: +folder, repair },
      "Index job queued.",
    );
    if (r) setJob((r as { id: number }).id);
  }
  return (
    <>
      <Panel title="Knowledge index">
        <Status
          loading={q.isLoading}
          error={q.isError}
          empty={!q.data?.folders.length}
        />
        <Field label="Allowed folder">
          <select value={folder} onChange={(e) => setFolder(e.target.value)}>
            <option value="">Choose a folder</option>
            {q.data?.folders.map((f) => (
              <option value={f.id} key={f.id}>
                {f.label} ({f.indexed} indexed)
              </option>
            ))}
          </select>
        </Field>
        <div className={styles.actions}>
          <Button
            disabled={!folder || c.isLoading}
            onClick={() => void index(false)}
          >
            Index folder
          </Button>
          <Button
            secondary
            disabled={!folder || c.isLoading}
            onClick={() => void index(true)}
          >
            Repair index
          </Button>
          <Link to="/files">Manage allowed folders</Link>
          {job && <Link to="/jobs">Job #{job}: view progress</Link>}
        </div>
      </Panel>
      <Panel title="Ask your documents">
        <Field label="Question">
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="What do my documents say about the budget?"
          />
        </Field>
        <Button
          disabled={!question.trim() || c.isLoading}
          onClick={async () => {
            const r = await c.run(
              "knowledge/ask",
              { text: question, grant_id: folder ? +folder : null },
              "Search finished.",
            );
            if (r) setAnswer(r as Answer);
          }}
        >
          Find evidence
        </Button>
        {answer && (
          <>
            <p>{answer.answer}</p>
            <small>{answer.method}</small>
            {answer.possible_conflict.length > 0 && (
              <div className={styles.notice}>
                <strong>Possible numeric contradiction</strong>
                {answer.possible_conflict.map((x) => (
                  <p key={x.path}>
                    {x.path}: {x.values.join(", ")}
                  </p>
                ))}
              </div>
            )}
            {answer.sources.map((s, i) => (
              <details className={styles.source} key={i}>
                <summary>
                  {s.path} · {(s.score * 100).toFixed(0)}% match
                </summary>
                <p className={styles.pre}>{s.passage}</p>
                <small>
                  Offset {s.offset} · keyword {s.keyword_score} · vector{" "}
                  {s.vector_score}
                </small>
              </details>
            ))}
          </>
        )}
      </Panel>
      <Note message={c.message} />
    </>
  );
}
function Runs() {
  const q = useData<{ items: Run[] }>("runs", 2000),
    c = useCommand();
  const [kind, setKind] = useState("meeting"),
    [text, setText] = useState(""),
    [ids, setIds] = useState<number[]>([]);
  const list = q.data?.items ?? [];
  async function start(
    k: string,
    t: string,
    parent_id: number | null = null,
    simulate = false,
  ) {
    const r = await c.run(
      "runs",
      { kind: k, text: t, parent_id, simulate },
      "Run queued.",
    );
    if (r) setIds([(r as { id: number }).id]);
  }
  return (
    <>
      <Panel title="Start an assistant run">
        <div className={styles.actions}>
          <select
            aria-label="Assistant type"
            value={kind}
            onChange={(e) => setKind(e.target.value)}
          >
            <option value="meeting">Meeting notes</option>
            <option value="presentation">Presentation</option>
            <option value="email">Email draft</option>
          </select>
          <Button
            disabled={!text.trim() || c.isLoading}
            onClick={() => void start(kind, text)}
          >
            Start run
          </Button>
        </div>
        <Field label="Transcript, topic or email">
          <textarea
            rows={6}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </Field>
        <p className={styles.muted}>
          Email runs create drafts only. Presentations are escaped and
          sandboxed.
        </p>
      </Panel>
      <Panel title="Run history">
        <Status loading={q.isLoading} error={q.isError} empty={!list.length} />
        {list.map((r) => (
          <div className={styles.row} key={r.id}>
            <div>
              <strong>
                #{r.id} · {r.title}
              </strong>
              <small>
                {r.state} · {r.progress}%{" "}
                {r.run.parent_id ? " · parent " + r.run.parent_id : ""}
              </small>
              {r.error && <small>{r.error}</small>}
            </div>
            <progress value={r.progress} max={100} />
            <Button
              secondary
              onClick={() =>
                setIds((old) =>
                  old.includes(r.id)
                    ? old.filter((x) => x !== r.id)
                    : [...old.slice(-1), r.id],
                )
              }
            >
              {ids.includes(r.id) ? "Close" : "View / compare"}
            </Button>
            <Button
              secondary
              disabled={c.isLoading}
              onClick={() =>
                void start(r.run.kind, r.run.text, r.id, r.run.simulate)
              }
            >
              Replay
            </Button>
          </div>
        ))}
      </Panel>
      <div className={styles.grid}>
        {ids.map((id) => {
          const r = list.find((x) => x.id === id);
          return (
            r && (
              <Panel key={id} title={"Run #" + id}>
                <p>
                  {r.state} · {r.progress}%
                </p>
                {r.run.kind === "presentation" && r.state === "succeeded" ? (
                  <>
                    <iframe
                      title={"Presentation " + id}
                      sandbox=""
                      srcDoc={r.output}
                    />
                    <Button
                      onClick={() =>
                        download(
                          "lumi-presentation.html",
                          r.output,
                          "text/html",
                        )
                      }
                    >
                      Download HTML
                    </Button>
                  </>
                ) : (
                  <pre className={styles.pre}>
                    {r.output || "Waiting for job…"}
                  </pre>
                )}
                <Link to="/jobs">Resume or stop in Jobs</Link>
                <Link to="/approvals">Review task proposals</Link>
              </Panel>
            )
          );
        })}
      </div>
      <Note message={c.message} />
    </>
  );
}
function MemoryPage() {
  const q = useData<{ items: Memory[] }>("memory"),
    c = useCommand();
  const [title, setTitle] = useState(""),
    [fact, setFact] = useState(""),
    [source, setSource] = useState(""),
    [confidence, setConfidence] = useState(1),
    [search, setSearch] = useState("");
  return (
    <div className={styles.grid}>
      <Panel title="Remembered facts">
        <Field label="Search">
          <input value={search} onChange={(e) => setSearch(e.target.value)} />
        </Field>
        <Status
          loading={q.isLoading}
          error={q.isError}
          empty={!q.data?.items.length}
        />
        {q.data?.items
          .filter((m) =>
            (m.data.title + " " + m.data.fact)
              .toLowerCase()
              .includes(search.toLowerCase()),
          )
          .map((m) => (
            <div className={styles.entry} key={m.id}>
              <strong>{m.data.title}</strong>
              <p>{m.data.fact}</p>
              <details>
                <summary>Why do you know this?</summary>
                {m.data.source} · confidence{" "}
                {Math.round(m.data.confidence * 100)}%
              </details>
              <div className={styles.actions}>
                <Button
                  secondary
                  onClick={() => {
                    setTitle(m.data.title);
                    setFact(m.data.fact);
                    setSource(m.data.source);
                    setConfidence(m.data.confidence);
                  }}
                >
                  Edit
                </Button>
                <Button
                  secondary
                  onClick={() => {
                    if (
                      window.confirm(
                        "Permanently remove this memory and its versions?",
                      )
                    )
                      void c.run("memory/" + m.id + "/delete", {});
                  }}
                >
                  Delete
                </Button>
              </div>
            </div>
          ))}
      </Panel>
      <Panel title="Add or revise memory">
        <Field label="Title">
          <input value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label="Fact">
          <textarea value={fact} onChange={(e) => setFact(e.target.value)} />
        </Field>
        <Field label="Source / provenance">
          <input value={source} onChange={(e) => setSource(e.target.value)} />
        </Field>
        <Field label="Confidence">
          <input
            type="number"
            min="0"
            max="1"
            step=".1"
            value={confidence}
            onChange={(e) => setConfidence(+e.target.value)}
          />
        </Field>
        <Button
          disabled={!title || !fact || !source || c.isLoading}
          onClick={() =>
            void c.run("memory", { title, fact, source, confidence })
          }
        >
          Save memory
        </Button>
        <Note message={c.message} />
      </Panel>
    </div>
  );
}
function RulesPage() {
  const q = useData<Rules>("rules"),
    c = useCommand(),
    [draft, setDraft] = useState<Rules | null>(null);
  const r = draft ?? q.data;
  return (
    <Panel title="Assistant action policy">
      <Status loading={q.isLoading} error={q.isError} />
      {r && (
        <>
          <label>
            <input
              type="checkbox"
              checked={r.dry_run}
              onChange={(e) => setDraft({ ...r, dry_run: e.target.checked })}
            />{" "}
            Dry run — preview only
          </label>
          <Field label="Task creation">
            <select
              value={r.task_create}
              onChange={(e) =>
                setDraft({
                  ...r,
                  task_create: e.target.value as Rules["task_create"],
                })
              }
            >
              <option value="approval">Require approval</option>
              <option value="deny">Deny</option>
              <option value="allow">
                Allow proposals (confirmation still required)
              </option>
            </select>
          </Field>
          <Field label="Calendar event creation">
            <select
              value={r.event_create}
              onChange={(e) =>
                setDraft({
                  ...r,
                  event_create: e.target.value as Rules["event_create"],
                })
              }
            >
              <option value="approval">Require approval</option>
              <option value="deny">Deny</option>
              <option value="allow">
                Allow proposals (confirmation still required)
              </option>
            </select>
          </Field>
          <label>
            <input
              type="checkbox"
              checked={r.redact}
              onChange={(e) => setDraft({ ...r, redact: e.target.checked })}
            />{" "}
            Hide recognized personal identifiers before model calls
          </label>
          <Button disabled={c.isLoading} onClick={() => void c.run("rules", r)}>
            Save rules
          </Button>
          <p className={styles.muted}>
            Folder access is controlled in Files. Models cannot execute
            arbitrary tools.
          </p>
        </>
      )}
      <Note message={c.message} />
    </Panel>
  );
}
function Approvals() {
  const [eventTitle, setEventTitle] = useState(""),
    [start, setStart] = useState(""),
    [end, setEnd] = useState(""),
    [zone, setZone] = useState(
      Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata",
    );
  const q = useData<{ items: Approval[] }>("approvals", 3000),
    c = useCommand(),
    [title, setTitle] = useState(""),
    [body, setBody] = useState("");
  return (
    <>
      <Panel title="Pending and past requests">
        <Status
          loading={q.isLoading}
          error={q.isError}
          empty={!q.data?.items.length}
        />
        {q.data?.items.map((a) => (
          <div className={styles.entry} key={a.name}>
            <strong>{a.title}</strong>
            <span className={styles.pill}>{a.state}</span>
            <p>{a.body}</p>
            <small>
              Expires {new Date(a.expires_at * 1000).toLocaleString()}
            </small>
            <div className={styles.actions}>
              {a.state === "pending" && (
                <>
                  <Button
                    disabled={c.isLoading}
                    onClick={() =>
                      void c.run("approvals/" + a.name, { approve: true })
                    }
                  >
                    {a.action === "gate"
                      ? "Approve workflow step"
                      : a.action === "event"
                        ? "Approve event creation"
                        : "Approve task creation"}
                  </Button>
                  <Button
                    secondary
                    disabled={c.isLoading}
                    onClick={() =>
                      void c.run("approvals/" + a.name, { approve: false })
                    }
                  >
                    Deny
                  </Button>
                </>
              )}
              {a.record_id && (
                <Link to={a.action === "event" ? "/calendar" : "/tasks"}>
                  Created record #{a.record_id}
                </Link>
              )}
            </div>
          </div>
        ))}
      </Panel>
      <Panel title="Test policy with a task proposal">
        <Field label="Task title">
          <input value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label="Details">
          <textarea value={body} onChange={(e) => setBody(e.target.value)} />
        </Field>
        <Button
          disabled={!title || c.isLoading}
          onClick={() => void c.run("approvals", { title, body })}
        >
          Preview request
        </Button>
      </Panel>
      <Panel title="Propose a calendar event">
        <Field label="Event title">
          <input
            value={eventTitle}
            onChange={(e) => setEventTitle(e.target.value)}
          />
        </Field>
        <div className={styles.grid}>
          <Field label="Starts">
            <input
              type="datetime-local"
              value={start}
              onChange={(e) => setStart(e.target.value)}
            />
          </Field>
          <Field label="Ends">
            <input
              type="datetime-local"
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </Field>
        </div>
        <Field label="Timezone">
          <input value={zone} onChange={(e) => setZone(e.target.value)} />
        </Field>
        <Button
          disabled={!eventTitle || !start || !end || !zone || c.isLoading}
          onClick={() =>
            void c.run("approvals/event", {
              title: eventTitle,
              start_local: start,
              end_local: end,
              timezone: zone,
            })
          }
        >
          Preview event
        </Button>
      </Panel>
      <Note message={c.message} />
    </>
  );
}
function AuditPage() {
  const q = useData<Audit>("audit"),
    [query, setQuery] = useState("");
  return (
    <Panel title="Audit trail">
      <div className={styles.actions}>
        <input
          aria-label="Search audit"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search action"
        />
        <Button secondary onClick={() => void q.refetch()}>
          Verify chain
        </Button>
      </div>
      <Status loading={q.isLoading} error={q.isError} />
      {q.data && (
        <>
          <p role="status">
            {q.data.valid ? "Integrity verified" : "Integrity failed"} ·{" "}
            {q.data.checked} entries checked
          </p>
          {q.data.items
            .filter((a) => a.action.includes(query))
            .map((a) => (
              <details className={styles.source} key={a.id}>
                <summary>
                  #{a.id} · {a.action} ·{" "}
                  {new Date(a.created_at * 1000).toLocaleString()}
                </summary>
                <pre>{JSON.stringify(a.detail, null, 2)}</pre>
                <small>{a.digest}</small>
              </details>
            ))}
        </>
      )}
    </Panel>
  );
}
function AssistantCatalog() {
  const q = useData<{ items: Stored<Custom>[] }>("assistants"),
    c = useCommand();
  const [name, setName] = useState(""),
    [instructions, setInstructions] = useState(""),
    [keywords, setKeywords] = useState(""),
    [question, setQuestion] = useState(""),
    [result, setResult] = useState<{
      assistant: string;
      reason: string;
    } | null>(null),
    [correction, setCorrection] = useState("general");
  return (
    <>
      <div className={styles.grid}>
        <Panel title="Available assistants">
          {["general", "personal", "calendar", "task"].map((a) => (
            <div className={styles.row} key={a}>
              <strong>{a}</strong>
              <Link to="/chat">Chat</Link>
            </div>
          ))}
          {q.data?.items.map((a) => (
            <div className={styles.row} key={a.id}>
              <div>
                <strong>{a.name}</strong>
                <small>{a.data.keywords.join(", ")}</small>
              </div>
              <Button
                secondary
                onClick={() => {
                  setName(a.name);
                  setInstructions(a.data.instructions);
                  setKeywords(a.data.keywords.join(","));
                }}
              >
                Edit
              </Button>
            </div>
          ))}
        </Panel>
        <Panel title="Custom assistant">
          <Field label="Name">
            <input value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Instructions">
            <textarea
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
            />
          </Field>
          <Field label="Routing keywords">
            <input
              value={keywords}
              onChange={(e) => setKeywords(e.target.value)}
            />
          </Field>
          <Button
            disabled={!name || !instructions || c.isLoading}
            onClick={() =>
              void c.run("assistants", {
                name,
                instructions,
                keywords: keywords
                  .split(",")
                  .map((x) => x.trim())
                  .filter(Boolean),
              })
            }
          >
            Save assistant
          </Button>
        </Panel>
      </div>
      <Panel title="Route a request">
        <Field label="Request">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
        </Field>
        <Button
          disabled={!question || c.isLoading}
          onClick={async () => {
            const r = await c.run(
              "route",
              { text: question },
              "Routing complete.",
            );
            if (r) setResult(r as { assistant: string; reason: string });
          }}
        >
          Find assistant
        </Button>
        {result && (
          <>
            <p>
              {result.assistant} · {result.reason}
            </p>
            <div className={styles.actions}>
              <select
                aria-label="Correct assistant"
                value={correction}
                onChange={(e) => setCorrection(e.target.value)}
              >
                {[
                  "general",
                  "personal",
                  "calendar",
                  "task",
                  ...(q.data?.items.map((x) => x.name) ?? []),
                ].map((a) => (
                  <option key={a}>{a}</option>
                ))}
              </select>
              <Button
                secondary
                onClick={() =>
                  void c.run("route/correction", {
                    text: question,
                    assistant: correction,
                  })
                }
              >
                Wrong assistant — correct
              </Button>
              <Link to="/chat">Open chat</Link>
            </div>
          </>
        )}
      </Panel>
      <Note message={c.message} />
    </>
  );
}
const newStep = (): Step => ({
  kind: "text",
  value: "",
  count: 1,
  condition: "",
});
function Workflows() {
  const versions = useData<{ items: Stored<Workflow>[] }>("workflow-versions");
  const q = useData<{ items: Stored<Workflow>[] }>("workflows"),
    c = useCommand();
  const [title, setTitle] = useState(""),
    [steps, setSteps] = useState<Step[]>([newStep()]),
    [version, setVersion] = useState(0),
    [past, setPast] = useState<Step[][]>([]),
    [future, setFuture] = useState<Step[][]>([]);
  function change(next: Step[]) {
    setPast((p) => [...p.slice(-29), steps]);
    setFuture([]);
    setSteps(next);
  }
  function edit(i: number, patch: Partial<Step>) {
    change(steps.map((x, n) => (n === i ? { ...x, ...patch } : x)));
  }
  return (
    <>
      <Panel title="Saved workflows">
        {q.data?.items.map((w) => (
          <div className={styles.row} key={w.id}>
            <div>
              <strong>{w.name}</strong>
              <small>
                Version {w.version} · {w.data.steps.length} steps
              </small>
            </div>
            <Button
              secondary
              onClick={() => {
                setTitle(w.name);
                setSteps(w.data.steps);
                setVersion(w.version);
                setPast([]);
                setFuture([]);
              }}
            >
              Edit
            </Button>
            <Button
              secondary
              onClick={() =>
                void c.run(
                  "runs",
                  { kind: "workflow", text: w.name, simulate: true },
                  "Simulation queued. See Runs.",
                )
              }
            >
              Simulate
            </Button>
            <Button
              onClick={() =>
                void c.run(
                  "runs",
                  { kind: "workflow", text: w.name, simulate: false },
                  "Run queued. See Runs.",
                )
              }
            >
              Run
            </Button>
          </div>
        ))}
        <Link to="/runs">Workflow run history</Link>
        <details>
          <summary>Version history</summary>
          {versions.data?.items.map((v) => (
            <div className={styles.row} key={v.id}>
              <div>
                <strong>{v.name}</strong>
                <small>
                  {v.data.steps.map((s) => s.kind + ": " + s.value).join(" → ")}
                </small>
              </div>
              <Button
                secondary
                onClick={() => {
                  setTitle(v.data.title);
                  setSteps(v.data.steps);
                  setVersion(
                    q.data?.items.find((x) => x.name === v.data.title)
                      ?.version ?? 0,
                  );
                  setPast([]);
                  setFuture([]);
                }}
              >
                Load as new revision
              </Button>
            </div>
          ))}
        </details>
      </Panel>
      <Panel title="Workflow builder">
        <Field label="Workflow name">
          <input value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <div className={styles.actions}>
          <Button
            secondary
            disabled={!past.length}
            onClick={() => {
              setFuture((f) => [steps, ...f]);
              setSteps(past.at(-1)!);
              setPast(past.slice(0, -1));
            }}
          >
            Undo
          </Button>
          <Button
            secondary
            disabled={!future.length}
            onClick={() => {
              setPast((p) => [...p, steps]);
              setSteps(future[0]);
              setFuture(future.slice(1));
            }}
          >
            Redo
          </Button>
          <Button
            secondary
            onClick={() => {
              setTitle("");
              setSteps([newStep()]);
              setVersion(0);
              setPast([]);
              setFuture([]);
            }}
          >
            New workflow
          </Button>
        </div>
        {steps.map((step, i) => (
          <div className={styles.step} key={i}>
            <strong>Step {i + 1}</strong>
            <select
              aria-label={"Step " + (i + 1) + " type"}
              value={step.kind}
              onChange={(e) =>
                edit(i, { kind: e.target.value as Step["kind"] })
              }
            >
              {[
                "text",
                "task",
                "approval",
                "repeat",
                "condition",
                "subworkflow",
              ].map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
            <input
              aria-label={"Step " + (i + 1) + " value"}
              value={step.value}
              onChange={(e) => edit(i, { value: e.target.value })}
              placeholder="Step value"
            />
            {step.kind === "repeat" && (
              <input
                aria-label="Repeat count"
                type="number"
                min="1"
                max="10"
                value={step.count}
                onChange={(e) => edit(i, { count: +e.target.value })}
              />
            )}{" "}
            {step.kind === "condition" && (
              <input
                aria-label="Condition text"
                value={step.condition}
                onChange={(e) => edit(i, { condition: e.target.value })}
              />
            )}
            <Button
              secondary
              disabled={i === 0}
              onClick={() =>
                change(
                  steps.map((s, j) =>
                    j === i - 1 ? step : j === i ? steps[i - 1] : s,
                  ),
                )
              }
            >
              Up
            </Button>
            <Button
              secondary
              disabled={steps.length === 1}
              onClick={() => change(steps.filter((_, n) => n !== i))}
            >
              Remove
            </Button>
          </div>
        ))}
        <div className={styles.actions}>
          <Button
            secondary
            disabled={steps.length >= 30}
            onClick={() => change([...steps, newStep()])}
          >
            + Add step
          </Button>
          <Button
            disabled={!title || steps.some((x) => !x.value) || c.isLoading}
            onClick={async () => {
              const r = await c.run("workflows", {
                title,
                steps,
                expected_version: version,
              });
              if (r) setVersion((r as { version: number }).version);
            }}
          >
            Save version
          </Button>
        </div>
        <Note message={c.message} />
      </Panel>
    </>
  );
}
function QualityPage() {
  const q = useData<Quality>("quality"),
    c = useCommand();
  const [question, setQuestion] = useState(""),
    [expected, setExpected] = useState("");
  return (
    <>
      <Panel title="Retrieval evaluation">
        <div className={styles.actions}>
          <Button
            disabled={c.isLoading || !q.data?.cases.length}
            onClick={() =>
              void c.run("quality/evaluate", {}, "Evaluation saved.")
            }
          >
            Run question set
          </Button>
          <Link to="/jobs">Job health</Link>
          <Link to="/usage">Model health and usage</Link>
        </div>
        {q.data?.results.map((r) => (
          <div className={styles.row} key={r.id}>
            <div>
              <strong>
                {r.data.score === null
                  ? "No cases"
                  : Math.round(r.data.score * 100) + "%"}{" "}
                · {r.data.count} cases
              </strong>
              <small>{new Date(r.updated_at * 1000).toLocaleString()}</small>
            </div>
            <progress value={r.data.score ?? 0} max={1} />
          </div>
        ))}
        <p className={styles.muted}>
          Measured exact expected-text retrieval hit rate, not an LLM quality
          judgement.
        </p>
      </Panel>
      <Panel title="Question set">
        {q.data?.cases.map((x) => (
          <div key={x.id} className={styles.entry}>
            <strong>{x.data.question}</strong>
            <p>Expected: {x.data.expected}</p>
          </div>
        ))}
        <Field label="Question">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
        </Field>
        <Field label="Expected source text">
          <input
            value={expected}
            onChange={(e) => setExpected(e.target.value)}
          />
        </Field>
        <Button
          disabled={!question || !expected || c.isLoading}
          onClick={() => void c.run("quality/cases", { question, expected })}
        >
          Add test case
        </Button>
      </Panel>
      <Note message={c.message} />
    </>
  );
}
function Privacy() {
  const c = useCommand(),
    [confirm, setConfirm] = useState("");
  const [fetch, { isFetching }] = useLazyAssistantReadQuery();
  const [message, setMessage] = useState("");
  return (
    <>
      <Panel title="Local data and privacy">
        <p>
          Model requests use configured providers only. Crash reporting is
          local. Keys never appear in exports.
        </p>
        <Link to="/rules">Manage redaction and dry run</Link>
        <Link to="/memory">Review or remove remembered facts</Link>
        <Link to="/files">Revoke folder access</Link>
      </Panel>
      <Panel title="Export your records">
        <p>
          Download your stored workspace and assistant records as JSON. Keep
          this file private.
        </p>
        <Button
          disabled={isFetching}
          onClick={async () => {
            try {
              const data = await fetch("privacy/export").unwrap();
              download("lumi-export.json", JSON.stringify(data, null, 2));
              setMessage("Export prepared.");
            } catch (e) {
              setMessage(messageOf(e));
            }
          }}
        >
          Export data
        </Button>
        <Note message={message} />
        <p className={styles.muted}>
          The primary store can be cleared below. Source folders, exports,
          backups, and metadata logs remain yours to remove.
        </p>
      </Panel>
      <Panel title="Erase local records">
        <p>
          This permanently clears tasks, notes, calendar events, messages, runs,
          models, memories, uploads, knowledge, rules and audit records from the
          primary database. Stop all jobs first.
        </p>
        <Field label="Type ERASE LOCAL DATA to confirm">
          <input value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        </Field>
        <Button
          disabled={confirm !== "ERASE LOCAL DATA" || c.isLoading}
          onClick={async () => {
            const r = await c.run(
              "privacy/erase",
              { confirmation: confirm },
              "Primary data cleared. Backups and source files are not erased.",
            );
            if (r) setConfirm("");
          }}
        >
          Erase primary data
        </Button>
        <Note message={c.message} />
      </Panel>
    </>
  );
}
const pages: Record<
  string,
  { title: string; sub: string; component: () => ReactNode }
> = {
  models: {
    title: "Models",
    sub: "Providers, model selection and fallback policy",
    component: ModelsPage,
  },
  usage: {
    title: "Usage & cost",
    sub: "Exact recorded model usage and spend",
    component: UsagePage,
  },
  documents: {
    title: "Documents",
    sub: "Index your local knowledge and search with evidence",
    component: Documents,
  },
  runs: {
    title: "Runs",
    sub: "Meeting notes, presentations, drafts and workflow runs",
    component: Runs,
  },
  memory: {
    title: "Memory",
    sub: "Review facts, provenance and confidence",
    component: MemoryPage,
  },
  rules: {
    title: "Rules",
    sub: "Control assistant permissions",
    component: RulesPage,
  },
  approvals: {
    title: "Approvals",
    sub: "Review actions before they change your workspace",
    component: Approvals,
  },
  audit: {
    title: "Audit log",
    sub: "Inspect and verify assistant actions",
    component: AuditPage,
  },
  assistants: {
    title: "Assistants",
    sub: "Choose or create specialized assistants",
    component: AssistantCatalog,
  },
  workflows: {
    title: "Workflows",
    sub: "Build and simulate bounded local routines",
    component: Workflows,
  },
  quality: {
    title: "Quality & health",
    sub: "Track retrieval quality and operational health",
    component: QualityPage,
  },
  privacy: {
    title: "Privacy",
    sub: "Control your local data",
    component: Privacy,
  },
};
export function AssistantPage({ page }: { page: string }) {
  const p = pages[page];
  const Content = p.component;
  return (
    <main className={styles.page}>
      <header>
        <h2>{p.title}</h2>
        <p>{p.sub}</p>
      </header>
      <Content />
    </main>
  );
}
