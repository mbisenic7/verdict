import { useState, useEffect, useRef, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  ChevronRight,
  Check,
  CheckCircle2,
  CircleSlash,
  Clock3,
  FileCode2,
  Layers,
  ListFilter,
  Plus,
  Search,
  X,
  Play,
  Square,
  Shuffle,
  RotateCcw,
  Send,
  TriangleAlert,
} from "lucide-react";
import "./style.css";
const outcomes = ["approve", "review", "decline"] as const;
type Action = (typeof outcomes)[number];
type Counts = Record<Action, number>;
type Tx = {
  id: string;
  account: string;
  merchant: string;
  cents: number;
  foreign: boolean;
  channel: string;
  ts: number;
  outcome: Action;
  reason: string;
  version: number;
  prior_5m: number;
  elapsed_us: number;
};
type Policy = { version: number; source: string; published: number };
type Report = {
  evaluated: number;
  counts: Counts;
  changed: number;
  examples: { id: string; before: Action; after: Action; reason: string }[];
};
const labels = { approve: "Approved", review: "Review", decline: "Declined" };
const colors = { approve: "#0e947b", review: "#dd9434", decline: "#dc5b61" };
const icons = { approve: CheckCircle2, review: Clock3, decline: CircleSlash };
const dollars = (n: number) =>
  (n / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });
const stamp = (t: number) =>
  new Date(t / 1000).toLocaleTimeString("en-GB", { hour12: false });
const fmt = (n: number) => n.toLocaleString("en-US");
async function api<T>(route: string, body?: object): Promise<T> {
  const r = await fetch(
    "/api/" + route,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : data.detail?.[0]?.msg || "Request failed",
    );
  return data;
}
function Badge({ a }: { a: Action }) {
  const Icon = icons[a];
  return (
    <span className={"badge " + a}>
      <Icon size={13} />
      {labels[a]}
    </span>
  );
}
function Graph({ rows }: { rows: Tx[] }) {
  const groups = Array.from(
    { length: Math.ceil(Math.min(rows.length, 150) / 5) },
    () => ({
      approve: 0,
      review: 0,
      decline: 0,
    }),
  );
  rows
    .slice(0, 150)
    .reverse()
    .forEach((t, i) => (groups[Math.floor(i / 5)][t.outcome] += t.cents));
  const total = (g: Counts) => g.approve + g.review + g.decline;
  const top = Math.max(
    100000,
    Math.ceil(Math.max(...groups.map(total)) / 100000) * 100000,
  );
  return (
    <section className="panel graph">
      <div className="line">
        <h2>Transaction volume</h2>
        <small>Latest {Math.min(rows.length, 150)} · USD</small>
      </div>
      <div className="plot">
        {[1, 0.5, 0].map((x) => (
          <div key={x} className="gridline" style={{ bottom: x * 100 + "%" }}>
            <span>{x ? "$" + (top * x) / 100000 + "k" : "$0"}</span>
          </div>
        ))}
        {groups.map((g, i) => (
          <div
            className="bar"
            key={i}
            title={"Batch " + (i + 1) + " · " + dollars(total(g))}
          >
            {outcomes.map((a) => (
              <i
                key={a}
                style={{
                  height: (g[a] / top) * 100 + "%",
                  background: colors[a],
                }}
              />
            ))}
          </div>
        ))}
      </div>
      <div className="line legend">
        <small>Older</small>
        <small>Up to 5 transactions per bar</small>
        <small>Latest</small>
      </div>
    </section>
  );
}
function Editor({
  policies,
  reload,
}: {
  policies: Policy[];
  reload: () => Promise<void>;
}) {
  const [base, setBase] = useState(policies[0].version);
  const [source, setSource] = useState(policies[0].source);
  const [report, setReport] = useState<Report>();
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  function edit(s: string) {
    setSource(s);
    setReport(undefined);
    setNotice("");
  }
  async function submit(publish: boolean) {
    setBusy(true);
    setNotice("");
    try {
      if (publish) {
        const r = await api<Policy>("policies", { base, source });
        setBase(r.version);
        setReport(undefined);
        setNotice("Published v" + r.version);
        await reload();
      } else setReport(await api<Report>("replay", { source }));
    } catch (e) {
      setNotice(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="heading">
        <div>
          <h1>Policy lab</h1>
          <p>
            Replay your draft against up to 1,000 recent decisions before
            publishing.
          </p>
        </div>
        <label>
          Load version{" "}
          <select
            disabled={busy}
            value={policies.find((v) => v.source === source)?.version ?? 0}
            onChange={(e) => {
              const v = policies.find((v) => v.version === +e.target.value);
              if (v) {
                edit(v.source);
                setBase(policies[0].version);
              }
            }}
          >
            <option disabled value={0}>
              Draft
            </option>
            {policies.map((p) => (
              <option key={p.version} value={p.version}>
                v{p.version}
                {p === policies[0] ? " · Live" : ""}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="editor">
        <section className="panel pane">
          <div className="line">
            <h2>Decision rules</h2>
            <small>Based on v{base}</small>
          </div>
          <textarea
            aria-label="Decision rules"
            spellCheck={false}
            disabled={busy}
            value={source}
            onChange={(e) => edit(e.target.value)}
          />
          <div className="line">
            <button disabled={busy} onClick={() => submit(false)}>
              <RotateCcw />
              Replay draft
            </button>
            <button
              className="solid"
              disabled={busy || !report || source === policies[0].source}
              onClick={() => submit(true)}
            >
              <Send />
              Publish version
            </button>
          </div>
          {notice && <p role="status">{notice}</p>}
          <details>
            <summary>Rule syntax</summary>
            <p>
              First matching rule wins. Use approve, review or decline, a unique
              lowercase name, then “when” and one or more checks joined by
              “and”. Finish with an action and “otherwise”.
            </p>
            <p>
              Compare cents or prior_5m with ==, !=, &lt;, &gt;, &lt;= or &gt;=.
              For channel (web, mobile, store) and foreign (true, false), use ==
              or !=.
            </p>
          </details>
        </section>
        <section className="panel pane">
          <h2>Replay results</h2>
          {!report ? (
            <div className="empty">
              <Shuffle />
              <p>Run a replay to see which outcomes would change.</p>
            </div>
          ) : (
            <>
              <h1>
                {fmt(report.changed)}{" "}
                <small>of {fmt(report.evaluated)} changed</small>
              </h1>
              {outcomes.map((o) => (
                <div className="line result" key={o}>
                  <Badge a={o} />
                  <b>{report.counts[o]}</b>
                </div>
              ))}
              {report.examples.map((r) => (
                <div className="line change" key={r.id}>
                  <code>{r.id}</code>
                  <Badge a={r.before} />
                  <ArrowRight size={14} />
                  <Badge a={r.after} />
                </div>
              ))}
            </>
          )}
        </section>
      </div>
    </>
  );
}
function App() {
  const [rows, setRows] = useState<Tx[]>([]);
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [counts, setCounts] = useState<Counts>({
    approve: 0,
    review: 0,
    decline: 0,
  });
  const [tab, setTab] = useState("Decisions");
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [selected, select] = useState<Tx | "new" | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState(false);
  const [page, setPage] = useState(0);
  const counter = useRef(0);
  const dialog = useRef<HTMLDialogElement>(null);
  async function load() {
    const id = ++counter.current;
    try {
      const [r, v, c] = await Promise.all([
        api<Tx[]>("decisions"),
        api<Policy[]>("policies"),
        api<Counts>("stats"),
      ]);
      if (id === counter.current) {
        setRows(r);
        setPolicies(v);
        setCounts(c);
        setError("");
      }
    } catch (e) {
      setError(String(e));
    }
  }
  async function simulate(n: number) {
    setBusy(true);
    try {
      await api("simulate?n=" + n, {});
      await load();
      setPage(0);
    } catch (e) {
      setError(String(e));
      setLive(false);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    load();
    const timer = setInterval(load, 4500);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    if (!live || busy) return;
    const timer = setTimeout(() => simulate(4), 1000);
    return () => clearTimeout(timer);
  }, [live, busy]);
  useEffect(() => {
    if (selected) dialog.current?.showModal();
    else dialog.current?.close();
  }, [selected]);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    setBusy(true);
    try {
      const result = await api<Tx>("decisions", {
        id: "TX-" + crypto.randomUUID().slice(0, 12),
        account: data.get("account"),
        merchant: data.get("merchant"),
        channel: data.get("channel"),
        foreign: data.has("foreign"),
        cents: Math.round(Number(data.get("amount")) * 100),
      });
      select(result);
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  const visible = rows.filter(
    (t) =>
      (filter === "all" || t.outcome === filter) &&
      [t.id, t.merchant, t.account, t.reason]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  const total = counts.approve + counts.review + counts.decline;
  const current = policies[0];
  const pages = Math.max(1, Math.ceil(visible.length / 10)),
    index = Math.min(page, pages - 1);
  const p99 = rows.map((t) => t.elapsed_us).sort((a, b) => a - b)[
    Math.ceil(0.99 * rows.length) - 1
  ];
  return (
    <>
      <header>
        <nav>
          <div className="brand">
            <span>
              <Layers size={21} strokeWidth={2.6} />
            </span>
            Verdict
          </div>
          {["Decisions", "Policy lab"].map((t, i) => (
            <button
              key={t}
              className={tab === t ? "active" : ""}
              onClick={() => {
                setTab(t);
                setLive(false);
              }}
            >
              {i ? <FileCode2 /> : <Activity />}
              {t}
            </button>
          ))}
          <span className="mode">
            <i /> Simulation
          </span>
        </nav>
      </header>
      <main>
        {error && (
          <p role="alert">
            <TriangleAlert />
            {error}
          </p>
        )}
        {!current ? (
          <p>Connecting to the decision engine…</p>
        ) : tab === "Policy lab" ? (
          <Editor policies={policies} reload={load} />
        ) : (
          <>
            <div className="heading">
              <div>
                <h1>Decision overview</h1>
                <p>
                  Monitor transaction outcomes and inspect the rules behind
                  them.
                </p>
              </div>
              <div className="buttons">
                <button onClick={() => setLive(!live)}>
                  {live ? <Square /> : <Play />}
                  {live ? "Stop stream" : "Start stream"}
                </button>
                <button className="solid" onClick={() => select("new")}>
                  <Plus />
                  New transaction
                </button>
              </div>
            </div>
            <div className="cards">
              {(["total", ...outcomes] as const).map((a) => {
                const Icon = a === "total" ? Activity : icons[a];
                return (
                  <section className="panel stat" key={a}>
                    <div className="line">
                      <span>
                        {a === "total" ? "Total decisions" : labels[a]}
                      </span>
                      <Icon
                        size={18}
                        color={a === "total" ? "#42546c" : colors[a]}
                      />
                    </div>
                    <div>
                      <strong>{fmt(a === "total" ? total : counts[a])}</strong>
                      <small>
                        {a === "total"
                          ? "All time"
                          : (total ? (100 * counts[a]) / total : 0).toFixed(1) +
                            "%"}
                      </small>
                    </div>
                  </section>
                );
              })}
            </div>
            <div className="middle">
              <Graph rows={rows} />
              <section className="panel info">
                <div className="line">
                  <h2>Active policy</h2>
                  <button className="link" onClick={() => setTab("Policy lab")}>
                    Open lab
                    <ArrowUpRight />
                  </button>
                </div>
                <div className="line">
                  <span>Version</span>
                  <code>v{current.version}</code>
                </div>
                <div className="line">
                  <span>Rules</span>
                  <b>
                    {
                      current.source
                        .split("\n")
                        .filter((s) => s.trim() && !s.trim().startsWith("#"))
                        .length
                    }
                  </b>
                </div>
                <div className="line">
                  <span>p99 decision time</span>
                  <b title="Latest 200, before commit">
                    {p99 === undefined ? "—" : (p99 / 1000).toFixed(2) + " ms"}
                  </b>
                </div>
                <button onClick={() => simulate(100)} disabled={busy || live}>
                  <Shuffle />
                  Simulate 100 transactions
                </button>
              </section>
            </div>
            <section className="panel ledger">
              <div className="line tools">
                <h2>
                  Recent decisions <small>Last {rows.length}</small>
                </h2>
                <div className="buttons">
                  <label className="search">
                    <Search size={16} />
                    <input
                      placeholder="Search transactions"
                      value={query}
                      onChange={(e) => {
                        setQuery(e.target.value);
                        setPage(0);
                      }}
                    />
                  </label>
                  <label className="filter">
                    <ListFilter size={16} />
                    <select
                      aria-label="Outcome"
                      value={filter}
                      onChange={(e) => {
                        setFilter(e.target.value);
                        setPage(0);
                      }}
                    >
                      <option value="all">All outcomes</option>
                      {outcomes.map((a) => (
                        <option value={a} key={a}>
                          {labels[a]}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              </div>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      {[
                        "Merchant",
                        "Amount",
                        "Outcome",
                        "Rule",
                        "Policy",
                        "Time",
                        "",
                      ].map((h) => (
                        <th key={h}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {visible.slice(index * 10, index * 10 + 10).map((t) => (
                      <tr key={t.id} onClick={() => select(t)}>
                        <td>
                          <button className="merchant">{t.merchant}</button>
                          <small>{t.id}</small>
                        </td>
                        <td>{dollars(t.cents)}</td>
                        <td>
                          <Badge a={t.outcome} />
                        </td>
                        <td>
                          <code>{t.reason}</code>
                        </td>
                        <td>v{t.version}</td>
                        <td>{stamp(t.ts)}</td>
                        <td>
                          <ChevronRight size={16} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {!visible.length ? (
                <div className="empty">
                  {rows.length ? (
                    "No matching decisions."
                  ) : (
                    <>
                      <p>Generate sample activity to explore the dashboard.</p>
                      <button
                        className="solid"
                        disabled={busy || live}
                        onClick={() => simulate(100)}
                      >
                        Generate sample data
                      </button>
                    </>
                  )}
                </div>
              ) : (
                <div className="line pages">
                  <small>
                    Page {index + 1} of {pages}
                  </small>
                  <div className="buttons">
                    <button
                      disabled={!index}
                      onClick={() => setPage(index - 1)}
                    >
                      Previous
                    </button>
                    <button
                      disabled={index === pages - 1}
                      onClick={() => setPage(index + 1)}
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </section>
          </>
        )}
      </main>
      <dialog ref={dialog} onClose={() => select(null)}>
        <div className="line">
          <h2>{selected === "new" ? "New transaction" : "Decision details"}</h2>
          <button aria-label="Close" onClick={() => select(null)}>
            <X />
          </button>
        </div>
        {selected === "new" ? (
          <form onSubmit={submit}>
            <label>
              Account
              <input
                name="account"
                pattern="[A-Za-z0-9_\-]+"
                maxLength={40}
                defaultValue="A-021"
                required
              />
            </label>
            <label>
              Merchant
              <input
                name="merchant"
                maxLength={50}
                defaultValue="Atlas Rail"
                required
              />
            </label>
            <label>
              Amount (USD)
              <input
                name="amount"
                type="number"
                step=".01"
                min=".01"
                max="1000000"
                defaultValue="245.00"
                required
              />
            </label>
            <label>
              Channel
              <select name="channel">
                <option>web</option>
                <option>mobile</option>
                <option>store</option>
              </select>
            </label>
            <label className="check">
              <input type="checkbox" name="foreign" defaultChecked />
              International transaction
            </label>
            {error && <p>{error}</p>}
            <button className="solid" disabled={busy}>
              <Check />
              Evaluate
            </button>
          </form>
        ) : (
          selected && (
            <>
              <p>{selected.id}</p>
              <h1>{dollars(selected.cents)}</h1>
              <Badge a={selected.outcome} />
              {Object.entries({
                Merchant: selected.merchant,
                Account: selected.account,
                Channel: selected.channel,
                International: selected.foreign ? "Yes" : "No",
                "Prior attempts in 5 min": selected.prior_5m,
                Policy: "v" + selected.version,
                Rule: selected.reason,
                "Decision time": selected.elapsed_us + " μs",
              }).map(([k, v]) => (
                <div key={k} className="line result">
                  <span>{k}</span>
                  <b>{v}</b>
                </div>
              ))}
              <pre>
                {policies
                  .find((p) => p.version === selected.version)
                  ?.source.split("\n")
                  .find((s) => s.trim().split(" ")[1] === selected.reason)}
              </pre>
            </>
          )
        )}
      </dialog>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
