import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  CircleDashed,
  History,
  ShieldCheck,
  Stamp,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import {
  formatCompact,
  formatNumber,
  formatPercent,
  formatShortTimestamp,
  type RunSummary,
} from "@/lib/runs";

function Beat({
  number,
  title,
  icon: Icon,
  children,
}: {
  number: string;
  title: string;
  icon: typeof BookOpen;
  children: React.ReactNode;
}) {
  return (
    <div className="bg-background p-5">
      <div className="flex items-center gap-2 text-[10px] uppercase tracking-[0.22em] text-muted-foreground">
        <Icon className="size-3.5 text-primary" />
        <span>{number}</span>
        <span className="text-foreground">{title}</span>
      </div>
      <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
        {children}
      </p>
    </div>
  );
}

function Stage({
  label,
  title,
  children,
}: {
  label: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="border border-border bg-card p-5">
      <div className="text-[10px] uppercase tracking-[0.24em] text-muted-foreground">
        {label}
      </div>
      <h3 className="mt-1 font-sans text-lg leading-tight font-semibold">
        {title}
      </h3>
      <div className="mt-3 space-y-2 text-xs leading-relaxed text-muted-foreground">
        {children}
      </div>
    </div>
  );
}

function ScoreRow({
  label,
  note,
  value,
  count,
  primary = false,
}: {
  label: string;
  note: string;
  value: number;
  count?: string;
  primary?: boolean;
}) {
  return (
    <div className="bg-background p-4">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
          {label}
        </span>
        {count && <span className="text-[10px] tabular text-muted-foreground">{count}</span>}
      </div>
      <div className="mt-1 font-sans text-3xl font-semibold tabular">
        {formatPercent(value)}
      </div>
      <div className="mt-2 h-1 w-full bg-muted">
        <div
          className={primary ? "h-full bg-primary" : "h-full bg-muted-foreground/40"}
          style={{ width: `${Math.max(2, Math.round(value * 100))}%` }}
        />
      </div>
      <p className="mt-2 text-[11px] leading-relaxed text-muted-foreground">{note}</p>
    </div>
  );
}

function TrustLine({ run }: { run: RunSummary }) {
  if (run.receiptsTotal === 0) {
    return (
      <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
        <AlertTriangle className="size-3.5" />
        No receipts recorded
      </span>
    );
  }
  const ok = run.receiptsOk === run.receiptsTotal;
  return (
    <span
      className={`inline-flex items-center gap-1.5 text-[11px] ${
        ok ? "text-foreground" : "text-destructive"
      }`}
    >
      {ok ? (
        <CheckCircle2 className="size-3.5 text-primary" />
      ) : (
        <AlertTriangle className="size-3.5" />
      )}
      {run.receiptsOk}/{run.receiptsTotal} claims point to a real line
    </span>
  );
}

function ChainLine({ run }: { run: RunSummary }) {
  if (run.chainOk) {
    return (
      <span className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
        <ShieldCheck className="size-3.5 text-primary" />
        chain intact · {run.events} events hashed
      </span>
    );
  }
  return (
    <span className="flex items-center gap-1.5 text-[11px] font-semibold text-destructive">
      <AlertTriangle className="size-3.5" />
      chain broken at {run.chainBrokenAt}
    </span>
  );
}

function SessionCard({ run }: { run: RunSummary }) {
  const answered = Math.round(run.fullAccuracy * run.questionCount);
  return (
    <Link
      href={`/runs/${run.id}`}
      className="group flex flex-col border border-border bg-card transition-colors hover:border-primary/60 focus-visible:border-primary focus-visible:outline-none"
    >
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-dashed border-border px-4 py-2.5">
        <div className="flex items-center gap-2">
          <span className="text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
            {formatShortTimestamp(run.id)}
          </span>
          <Badge
            variant={run.live ? "default" : "outline"}
            className="rounded-none font-mono text-[9px] uppercase tracking-wider"
          >
            {run.live ? "real AI" : "no AI"}
          </Badge>
        </div>
        <span className="font-mono text-[9px] text-muted-foreground">{run.id}</span>
      </div>

      <div className="flex flex-1 flex-col px-4 py-4">
        <p className="line-clamp-2 font-sans text-[15px] leading-snug">
          {run.summary || run.task || "Session without a summary."}
        </p>

        <div className="mt-3 flex flex-wrap gap-x-2 text-[10px] uppercase tracking-[0.12em] text-muted-foreground">
          <span>{run.events} steps recorded</span>
          <span aria-hidden>·</span>
          <span>{formatCompact(run.approxTokens)} tokens of memory</span>
          <span aria-hidden>·</span>
          <span>{run.steps} decisions</span>
        </div>

        {run.live ? (
          <div className="mt-4 border-t border-dashed border-border pt-3">
            <div className="flex items-baseline gap-2">
              <span className="font-sans text-2xl font-semibold tabular">
                {answered}/{run.questionCount}
              </span>
              <span className="text-[10px] leading-tight uppercase tracking-[0.12em] text-muted-foreground">
                questions answered
                <br />
                from the whole record
              </span>
            </div>
            <p className="mt-1.5 text-[10px] text-muted-foreground">
              search: {formatPercent(run.ragAccuracy)} · last few minutes:{" "}
              {formatPercent(run.recentAccuracy)}
            </p>
          </div>
        ) : (
          <div className="mt-4 border-t border-dashed border-border pt-3">
            <div className="flex items-start gap-2 text-[10px] leading-relaxed text-muted-foreground">
              <CircleDashed className="mt-0.5 size-3.5 shrink-0" />
              <span>
                Scripted answers. This run checks the notebook and the website,
                not the AI. Do not quote its scores.
              </span>
            </div>
          </div>
        )}

        <div className="mt-auto flex flex-wrap items-end justify-between gap-3 pt-4">
          <div className="space-y-1">
            <TrustLine run={run} />
            <ChainLine run={run} />
          </div>
          <span className="inline-flex items-center gap-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-primary">
            Open session
            <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" />
          </span>
        </div>
      </div>
    </Link>
  );
}

function SessionGroup({
  title,
  note,
  runs,
}: {
  title: string;
  note: string;
  runs: RunSummary[];
}) {
  if (!runs.length) return null;
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-sans text-[11px] font-semibold uppercase tracking-[0.18em]">
          {title}
        </h3>
        <span className="text-[10px] text-muted-foreground">{note}</span>
      </div>
      <div className="mt-3 grid gap-4 lg:grid-cols-2">
        {runs.map((run) => (
          <SessionCard key={run.id} run={run} />
        ))}
      </div>
    </div>
  );
}

function Achievement({ run }: { run: RunSummary }) {
  const deep = run.deepQuestion;
  return (
    <section className="mt-12">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2 border-b-2 border-double border-foreground/60 pb-2">
        <h2 className="font-sans text-sm font-semibold uppercase tracking-[0.2em]">
          What we measured
        </h2>
        <span className="text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
          {run.questionCount} questions · three kinds of memory
        </span>
      </div>

      <div className="grid gap-px border border-border bg-border md:grid-cols-3">
        <ScoreRow
          label="Whole notebook"
          note="This ledger. Every step is kept, and all of it is read before each answer — nothing is dropped or shrunk."
          value={run.fullAccuracy}
          count={`${Math.round(run.fullAccuracy * run.questionCount)} of ${run.questionCount}`}
          primary
        />
        <ScoreRow
          label="Search first (RAG)"
          note="The usual alternative. History is cut into chunks, a keyword search (BM25) picks the top few, and the AI sees only those. It has to guess what matters before it knows the answer."
          value={run.ragAccuracy}
        />
        <ScoreRow
          label="Last few minutes"
          note="The other usual alternative. The AI sees only the latest slice; anything read earlier is gone."
          value={run.recentAccuracy}
        />
      </div>
      <p className="mt-2 max-w-4xl text-[11px] leading-relaxed text-muted-foreground">
        <span className="font-semibold text-foreground">
          Search and last few minutes are not features of this product
        </span>{" "}
        — they are the control group. Same AI, same questions, same grading:
        the only difference is how much of the past each one gets to read.
      </p>

      {deep && (
        <div className="mt-3 border border-border bg-card p-5">
          <div className="flex items-center gap-2 text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
            <Stamp className="size-3.5 text-primary" />
            Why this matters
          </div>
          <p className="mt-2 max-w-3xl font-sans text-lg leading-snug">
            &ldquo;{deep.question}&rdquo;
          </p>
          <p className="mt-3 max-w-3xl text-xs leading-relaxed text-muted-foreground">
            The answer was{" "}
            <span className="text-foreground">
              one row out of {deep.rows ? formatNumber(deep.rows) : "thousands"}
            </span>{" "}
            in a file the agent had already read. That is what a summary or a
            search throws away.
          </p>
          <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-[10px] uppercase tracking-[0.14em]">
            <span className="text-foreground">
              whole notebook {formatPercent(deep.full)}
            </span>
            <span className="text-muted-foreground">
              search {formatPercent(deep.rag)}
            </span>
            <span className="text-muted-foreground">
              last few minutes {formatPercent(deep.recent)}
            </span>
          </div>
        </div>
      )}
      <p className="mt-3 max-w-4xl text-[11px] leading-relaxed text-muted-foreground">
        <span className="font-semibold text-foreground">
          Is it expensive?
        </span>{" "}
        It reads in full once, then reuses up to{" "}
        {formatPercent(run.cacheRate)} of the next read from cache. A session is
        scoped to its task, so the notebook stays within the window.
      </p>
    </section>
  );
}

export function Landing({ runs }: { runs: RunSummary[] }) {
  const liveRuns = runs.filter((run) => run.live);
  const mockRuns = runs.filter((run) => !run.live);
  const featured = liveRuns[0];

  return (
    <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-10">
      <section className="max-w-3xl">
        <p className="text-[10px] uppercase tracking-[0.18em] text-muted-foreground md:tracking-[0.3em]">
          Contextmaxxing entry · built on SubQ Savant
        </p>
        <h1 className="mt-3 font-sans text-4xl leading-[1.02] font-semibold tracking-tight md:text-6xl">
          An AI that forgets nothing,
          <br />
          and can prove it.
        </h1>
        <p className="mt-5 max-w-2xl text-sm leading-relaxed text-muted-foreground md:text-base">
          The memory for an AI worker. <strong className="font-semibold text-foreground">It never compacts.</strong>{" "}
          Every step stays in one notebook, re-read before every answer — and
          each answer points to the exact line it used.
        </p>
      </section>

      <section className="mt-8 grid gap-px border border-border bg-border md:grid-cols-3">
        <Beat number="01" title="One notebook" icon={BookOpen}>
          Every message, command and result is written down. Nothing edited,
          nothing deleted, never compacted.
        </Beat>
        <Beat number="02" title="Read it all" icon={History}>
          Before each answer it re-reads the whole notebook — not a summary,
          not a search result.
        </Beat>
        <Beat number="03" title="Leave a receipt" icon={ShieldCheck}>
          Every claim points to a line like{" "}
          <span className="font-mono text-[10px] text-foreground">E000032:L4</span>{" "}
          — page 32, line 4. If the line does not exist, the claim is rejected.
        </Beat>
      </section>

      <section className="mt-12">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2 border-b-2 border-double border-foreground/60 pb-2">
          <h2 className="font-sans text-sm font-semibold uppercase tracking-[0.2em]">
            In, through, out
          </h2>
          <span className="text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
            {featured ? `one real session · ${formatShortTimestamp(featured.id)}` : "no session yet"}
          </span>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          <Stage label="Input" title="A task and a folder">
            <p className="text-foreground">
              &ldquo;The billing test suite is failing. Find the cause, fix it,
              and prove the fix. Do not change the tests.&rdquo;
            </p>
            <p>
              A small billing app, a manual, a changelog — and a{" "}
              {featured?.deepQuestion?.rows
                ? `${formatNumber(featured.deepQuestion.rows)}-row`
                : "huge"}{" "}
              spreadsheet.
            </p>
          </Stage>
          <Stage label="Process" title="Record, re-read, decide">
            <p>
              It runs the tests and logs the failure. It re-reads the notebook,
              changes one line, and runs the tests again.
            </p>
            <p>
              {featured ? `${featured.events} steps.` : "Every step."} Nothing
              skipped.
            </p>
          </Stage>
          <Stage label="Output" title="A fix, a recording, a proof">
            <p>
              The bug was real: tax was added before the discount. The tests
              now pass.
            </p>
            <p>
              Every step is in a folder you can re-check. This site is the
              window into it.
            </p>
          </Stage>
        </div>
      </section>

      {featured ? (
        <Achievement run={featured} />
      ) : (
        <section className="mt-12 border border-dashed border-border p-6">
          <p className="text-sm text-muted-foreground">
            No real run yet. Record one from the repo root:
          </p>
          <code className="mt-3 block border border-border bg-card px-3 py-2 text-xs text-foreground">
            python3 -m ravaka_ledger.cli demo --live --scale 5000
          </code>
        </section>
      )}

      <section className="mt-12 grid gap-4 border border-border p-5 md:grid-cols-3">
        <div>
          <h3 className="text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
            No chat window
          </h3>
          <p className="mt-1 text-xs leading-relaxed">
            It is the memory a worker runs on, not an app you talk to.
          </p>
        </div>
        <div>
          <h3 className="text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
            No new model
          </h3>
          <p className="mt-1 text-xs leading-relaxed">
            SubQ Savant does the reading. We built the memory around it — and
            the proof that it is real.
          </p>
        </div>
        <div>
          <h3 className="text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
            No summary
          </h3>
          <p className="mt-1 text-xs leading-relaxed">
            Summaries drop the row that answers the question. We keep the raw
            record.
          </p>
        </div>
      </section>

      <section className="mt-12">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2 border-b-2 border-double border-foreground/60 pb-2">
          <h2 className="font-sans text-sm font-semibold uppercase tracking-[0.2em]">
            Sessions
          </h2>
          <span className="text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
            {runs.length} recorded
          </span>
        </div>

        {runs.length === 0 ? (
          <div className="border border-dashed border-border p-8">
            <p className="text-sm text-muted-foreground">
              No sessions yet. Record one from the repo root:
            </p>
            <code className="mt-3 block border border-border bg-card px-3 py-2 text-xs text-foreground">
              python3 -m ravaka_ledger.cli demo --live --scale 5000
            </code>
          </div>
        ) : (
          <div className="mt-4 space-y-10">
            <SessionGroup
              title="Real runs — the AI actually did this"
              note="SubQ Savant · real tools · real receipts"
              runs={liveRuns}
            />
            {mockRuns.length > 0 && (
              <details className="group border-t border-dashed border-border pt-4">
                <summary className="flex cursor-pointer flex-wrap items-baseline justify-between gap-2">
                  <span className="flex items-center gap-1.5 font-sans text-[11px] font-semibold uppercase tracking-[0.18em]">
                    <ChevronRight className="size-3.5 text-muted-foreground transition-transform group-open:rotate-90" />
                    Practice runs — no AI
                  </span>
                  <span className="text-[10px] text-muted-foreground">
                    {mockRuns.length} stored · scripted answers · not results
                  </span>
                </summary>
                <p className="mt-2 max-w-2xl text-[11px] leading-relaxed text-muted-foreground">
                  For testing the notebook and this site without real API calls.
                  Steps and receipts are real; answers are fixed. Do not quote
                  their scores.
                </p>
                <div className="mt-3 grid gap-4 lg:grid-cols-2">
                  {mockRuns.map((run) => (
                    <SessionCard key={run.id} run={run} />
                  ))}
                </div>
              </details>
            )}
          </div>
        )}

        <p className="mt-4 flex items-center gap-1.5 text-[10px] text-muted-foreground">
          <ShieldCheck className="size-3" />
          Reading the runs folder of this repo · set RUNS_DIR to point elsewhere
        </p>
      </section>
    </main>
  );
}
