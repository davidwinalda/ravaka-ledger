import Link from "next/link";
import { AlertTriangle, ArrowLeft, ShieldCheck } from "lucide-react";

import { LedgerTimeline } from "@/components/ledger-timeline";
import { ReceiptChip } from "@/components/receipt-chip";
import { ReceiptNav } from "@/components/receipt-nav";
import { RecallAudit } from "@/components/recall-audit";
import { RunTabs } from "@/components/run-tabs";
import { UsagePanel } from "@/components/usage-panel";
import { Badge } from "@/components/ui/badge";
import {
  average,
  checksFor,
  citedRanges,
  formatNumber,
  formatPercent,
  formatTimestamp,
  linesOf,
  parseReceipt,
  questionIndex,
  summarize,
  type LedgerEvent,
  type Run,
} from "@/lib/runs";

function Stat({
  label,
  value,
  note,
  className = "",
}: {
  label: string;
  value: string;
  note?: string;
  className?: string;
}) {
  return (
    <div className={`bg-background px-4 py-3 ${className}`}>
      <div className="text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
        {label}
      </div>
      <div className="mt-1 font-sans text-2xl font-semibold tabular">{value}</div>
      {note && <div className="text-[10px] text-muted-foreground">{note}</div>}
    </div>
  );
}

function ReceiptExcerpt({
  raw,
  events,
}: {
  raw: string;
  events: LedgerEvent[];
}) {
  const target = parseReceipt(raw);
  const event = target
    ? events.find((candidate) => candidate.id === target.eventId)
    : undefined;
  if (!target || !event) {
    return (
      <p className="text-xs text-destructive">
        This receipt does not resolve against the ledger.
      </p>
    );
  }
  const lines = linesOf(event.content);
  const start = target.start ?? 1;
  const end = target.end ?? Math.min(lines.length, start + 7);
  return (
    <div className="border border-border bg-background px-3 py-2 text-xs">
      {lines.slice(start - 1, end).map((line, index) => (
        <span key={index} className="ledger-line" data-cited="true">
          <span className="line-no">{start + index}</span>
          <span>{line || " "}</span>
        </span>
      ))}
    </div>
  );
}

function Evidence({
  checks,
  events,
}: {
  checks: ReturnType<typeof checksFor>;
  events: LedgerEvent[];
}) {
  if (checks.length === 0) {
    return (
      <p className="border border-dashed border-border p-6 text-sm text-muted-foreground">
        This session recorded no closing claims to check.
      </p>
    );
  }
  return (
    <div className="border border-border">
      {checks.map((check, index) => (
        <div
          key={`${check.raw}-${index}`}
          className="border-b border-dashed border-border p-4 last:border-b-0"
        >
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[10px] tabular text-muted-foreground">
              {String(index + 1).padStart(2, "0")}
            </span>
            <ReceiptChip raw={check.raw} ok={check.ok} />
            <Badge
              variant={check.ok ? "outline" : "destructive"}
              className="rounded-none font-mono text-[9px] uppercase tracking-wider"
            >
              {check.ok ? "resolves" : "rejected"}
            </Badge>
            {check.reason && (
              <span className="text-[10px] text-destructive">{check.reason}</span>
            )}
          </div>
          <div className="mt-2">
            <ReceiptExcerpt raw={check.raw} events={events} />
          </div>
        </div>
      ))}
    </div>
  );
}

const CONCLUSION_MARKERS: Record<string, string> = {
  cause: "Cause",
  fix: "Fix",
};

function splitConclusion(text: string): Array<{ label: string | null; text: string }> {
  const marker = /(?:^|\s)(Cause|Fix):\s+/g;
  const matches = [...text.matchAll(marker)];
  if (!matches.length) return [{ label: null, text: text.trim() }];
  const blocks: Array<{ label: string | null; text: string }> = [];
  const lead = text.slice(0, matches[0].index).trim();
  if (lead) blocks.push({ label: "Problem", text: lead });
  matches.forEach((match, index) => {
    const start = (match.index ?? 0) + match[0].length;
    const end =
      index + 1 < matches.length
        ? (matches[index + 1].index ?? text.length)
        : text.length;
    blocks.push({
      label: CONCLUSION_MARKERS[match[1].toLowerCase()] ?? match[1],
      text: text.slice(start, end).trim(),
    });
  });
  return blocks;
}

function InlineCode({ text }: { text: string }) {
  return (
    <>
      {text.split(/(`[^`]+`)/g).map((part, index) =>
        part.length > 2 && part.startsWith("`") && part.endsWith("`") ? (
          <code
            key={index}
            className="bg-muted px-1 py-0.5 font-mono text-[0.85em] text-foreground"
          >
            {part.slice(1, -1)}
          </code>
        ) : (
          <span key={index}>{part}</span>
        ),
      )}
    </>
  );
}

export function RunView({ run }: { run: Run }) {
  const summary = summarize(run);
  const results = run.results;
  const questions = questionIndex(results);
  const recall = results.recall ?? [];

  const finishChecks = checksFor(
    results.agent?.checks,
    results.agent?.receipts ?? [],
    run.events,
  );
  const recallChecks = recall.flatMap((row) =>
    checksFor(row.checks, row.receipts, run.events),
  );
  // Render windows around every receipt (including recall answers) so a click
  // can always find its lines. Only the agent's closing claims are highlighted
  // and opened by default.
  const renderRanges = citedRanges([...finishChecks, ...recallChecks]);
  const highlightRanges = citedRanges(finishChecks);

  const fullRows = recall.filter((row) => row.mode === "full" && !row.error);
  const accuracy = average(fullRows.map((row) => row.score));
  const maxPrompt = Math.max(0, ...fullRows.map((row) => row.prompt_tokens));
  const receiptsOk = finishChecks.filter((check) => check.ok).length;
  const trustOk = finishChecks.length > 0 && receiptsOk === finishChecks.length;
  const trusted = summary.chainOk && trustOk;
  const task = (
    run.events.find((event) => event.kind === "user")?.content ?? ""
  ).trim();
  const conclusion = (results.agent?.summary ?? "").trim();
  const questionCount = new Set(recall.map((row) => row.question_id)).size;

  return (
    <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-8">
      <Link
        href="/"
        className="inline-flex items-center gap-1.5 text-[10px] uppercase tracking-[0.2em] text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-3" />
        All sessions
      </Link>

      <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
        <span>Session report</span>
        <span aria-hidden>·</span>
        <span>{formatTimestamp(run.id)}</span>
        <Badge
          variant={summary.live ? "default" : "outline"}
          className="rounded-none font-mono text-[9px] uppercase tracking-wider"
        >
          {summary.live ? "real AI" : "practice · no AI"}
        </Badge>
      </div>

      <h1 className="mt-3 max-w-3xl font-sans text-3xl leading-[1.05] font-semibold tracking-tight md:text-5xl">
        {summary.live
          ? "It read its whole history before answering."
          : "A practice run: real ledger, scripted AI."}
      </h1>

      <p className="mt-3 max-w-2xl text-sm leading-relaxed text-muted-foreground">
        One session, start to finish. Read what happened, check the proof, or
        test its memory.
      </p>

      {task && (
        <p className="mt-3 max-w-3xl text-sm leading-relaxed text-muted-foreground">
          <span className="font-semibold text-foreground">Task.</span> {task}
        </p>
      )}

      <section
        className={`mt-6 border px-4 py-3 ${
          trusted
            ? "border-primary/40 bg-primary/5"
            : "border-destructive/60 bg-destructive/10"
        }`}
      >
        <div className="flex items-start gap-2.5">
          {trusted ? (
            <ShieldCheck className="mt-0.5 size-4 shrink-0 text-primary" />
          ) : (
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive" />
          )}
          <div>
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
              <span className="text-sm font-semibold">
                {!summary.chainOk
                  ? `This record was edited after it was written. Chain broken at ${summary.chainBrokenAt}.`
                  : finishChecks.length === 0
                    ? "This session recorded no closing claims."
                    : `${receiptsOk} of ${finishChecks.length} claims point to a real line.`}
              </span>
              <span className="text-xs text-muted-foreground">
                {!summary.chainOk
                  ? summary.chainReason
                  : trustOk
                    ? "Nothing here is taken on trust."
                    : "A claim that cannot be checked stays visible."}
              </span>
            </div>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
              <span>
                {summary.chainOk
                  ? `tamper check passed · ${summary.events} events`
                  : `tamper check failed at ${summary.chainBrokenAt}`}
              </span>
              <span>largest read: {formatNumber(maxPrompt)} tokens</span>
              {summary.live ? (
                <span>
                  memory test: {formatPercent(accuracy)} ({questionCount}{" "}
                  questions)
                </span>
              ) : (
                <span>scripted answers — scores mean nothing</span>
              )}
              <span>cache: {formatPercent(summary.cacheRate)} reused</span>
              {summary.resumed && (
                <span className="text-primary">
                  stopped once, resumed from its ledger
                </span>
              )}
            </div>
            {!summary.live && (
              <p className="mt-2 text-[10px] text-muted-foreground">
                Scripted AI: the answers prove nothing about Savant. The
                notebook, tools and receipts are real.
              </p>
            )}
          </div>
        </div>
      </section>

      {conclusion && (
        <section className="mt-6 border border-border bg-card p-5">
          <h2 className="text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
            In its own words
          </h2>
          <div className="mt-3 space-y-3">
            {splitConclusion(conclusion).map((block, index) =>
              block.label ? (
                <div
                  key={index}
                  className="md:grid md:grid-cols-[5.5rem_1fr] md:gap-4"
                >
                  <div className="mb-0.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-primary md:mb-0 md:pt-1.5">
                    {block.label}
                  </div>
                  <p className="max-w-2xl font-sans text-[15px] leading-7">
                    <InlineCode text={block.text} />
                  </p>
                </div>
              ) : (
                <p
                  key={index}
                  className="max-w-2xl font-sans text-[15px] leading-7"
                >
                  <InlineCode text={block.text} />
                </p>
              ),
            )}
          </div>
        </section>
      )}

      <div className="mt-6 grid grid-cols-2 gap-px border border-border bg-border md:grid-cols-5">
        <Stat
          label="Steps recorded"
          value={String(summary.events)}
          note="everything it did"
        />
        <Stat
          label="Memory size"
          value={formatNumber(summary.approxTokens)}
          note={summary.tokensMeasured ? "largest request" : "estimated tokens"}
        />
        <Stat label="AI turns" value={String(summary.steps)} note="decisions made" />
        <Stat
          label="Claims with proof"
          value={`${receiptsOk}/${finishChecks.length}`}
          note="verified lines"
        />
        <Stat
          label="Cache reuse"
          value={formatPercent(summary.cacheRate)}
          note="served from cache"
          className="col-span-2 md:col-span-1"
        />
      </div>

      <RunTabs
        counts={{
          story: run.events.length,
          evidence: finishChecks.length,
          memory: questionCount,
        }}
        story={
          <LedgerTimeline
            events={run.events}
            ranges={renderRanges}
            highlight={highlightRanges}
          />
        }
        evidence={<Evidence checks={finishChecks} events={run.events} />}
        memory={
          <RecallAudit
            answers={recall}
            questions={questions}
            events={run.events}
            live={summary.live}
          />
        }
        cost={<UsagePanel events={run.events} answers={recall} />}
      />

      <div className="mt-8 border-t border-dashed border-border pt-3 text-[10px] text-muted-foreground">
        check the notebook yourself:{" "}
        <code className="text-foreground">
          python3 -m ravaka_ledger.cli verify runs/{run.id}/ledger.jsonl
        </code>
      </div>
      <ReceiptNav />
    </main>
  );
}
