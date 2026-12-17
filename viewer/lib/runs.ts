import fs from "node:fs";
import path from "node:path";

import { verifyChain } from "@/lib/chain";

const DEFAULT_RUNS_DIR = path.resolve(process.cwd(), "../runs");

export function runsDir(): string {
  return process.env.RUNS_DIR
    ? path.resolve(process.env.RUNS_DIR)
    : DEFAULT_RUNS_DIR;
}

export type LedgerEvent = {
  id: string;
  seq: number;
  ts: string;
  kind: string;
  source: string;
  content: string;
  meta: Record<string, unknown>;
  prev_hash: string;
  hash: string;
};

export type ReceiptCheck = {
  raw: string;
  event_id: string;
  start: number | null;
  end: number | null;
  ok: boolean;
  reason: string;
  excerpt: string;
  meta?: Record<string, unknown>;
};

export type RecallAnswer = {
  question_id: string;
  mode: "full" | "rag" | "recent" | string;
  answer: string;
  score: number;
  receipts: string[];
  checks?: Array<ReceiptCheck | string>;
  citation_hit: boolean;
  prompt_tokens: number;
  cached_tokens: number;
  completion_tokens: number;
  error: string;
};

export type RecallQuestion = {
  id: string;
  question: string;
  expect?: string[][];
  expected_events?: string[];
};

export type Usage = {
  prompt_tokens?: number;
  completion_tokens?: number;
  prompt_tokens_details?: { cached_tokens?: number };
};

export type RunResults = {
  run_id?: string;
  created_at?: string;
  live?: boolean;
  /** This session stopped once and continued from its own ledger. */
  resumed?: boolean;
  ledger?: string;
  stats?: {
    session_id?: string;
    events?: number;
    chars?: number;
    approx_tokens?: number;
    kinds?: Record<string, number>;
  };
  agent?: {
    finished?: boolean;
    summary?: string;
    receipts?: string[];
    checks?: Array<ReceiptCheck | string>;
    steps?: number;
  };
  questions?: RecallQuestion[];
  recall?: RecallAnswer[];
};

export type Run = {
  id: string;
  events: LedgerEvent[];
  results: RunResults;
};

export type DeepQuestion = {
  id: string;
  question: string;
  full: number;
  rag: number;
  recent: number;
  /** Data rows in the file that answered it, when the evidence is tabular. */
  rows: number | null;
};

export type RunSummary = {
  id: string;
  live: boolean;
  resumed: boolean;
  createdAt: string;
  events: number;
  /** Largest request in tokens: measured from usage when the run has it. */
  approxTokens: number;
  tokensMeasured: boolean;
  steps: number;
  finished: boolean;
  summary: string;
  task: string;
  questionCount: number;
  receiptsOk: number;
  receiptsTotal: number;
  fullAccuracy: number;
  ragAccuracy: number;
  recentAccuracy: number;
  receiptValidity: number;
  cacheRate: number;
  avgPromptTokens: number;
  /** The question full recall answered and short memory missed. */
  deepQuestion: DeepQuestion | null;
  /** Rebuilt hash chain, not the stored one. */
  chainOk: boolean;
  chainBrokenAt: string | null;
  chainReason: string;
};

export function linesOf(content: string): string[] {
  const lines = content.split("\n");
  if (lines.length > 1 && lines[lines.length - 1] === "") lines.pop();
  return lines.length ? lines : [""];
}

function readLedger(file: string): LedgerEvent[] {
  const events: LedgerEvent[] = [];
  for (const line of fs.readFileSync(file, "utf8").split("\n")) {
    if (!line.trim()) continue;
    try {
      events.push(JSON.parse(line) as LedgerEvent);
    } catch {
      // A corrupt line should not take the whole viewer down.
    }
  }
  return events.sort((a, b) => a.seq - b.seq);
}

export function listRunIds(): string[] {
  const dir = runsDir();
  if (!fs.existsSync(dir)) return [];
  return fs
    .readdirSync(dir, { withFileTypes: true })
    .filter(
      (entry) =>
        entry.isDirectory() &&
        fs.existsSync(path.join(dir, entry.name, "ledger.jsonl")),
    )
    .map((entry) => entry.name)
    .sort()
    .reverse();
}

export function loadRun(id: string): Run | null {
  if (!/^[A-Za-z0-9._-]+$/.test(id)) return null;
  const dir = path.join(runsDir(), id);
  const ledgerPath = path.join(dir, "ledger.jsonl");
  if (!fs.existsSync(ledgerPath)) return null;
  const events = readLedger(ledgerPath);
  let results: RunResults = {};
  const resultsPath = path.join(dir, "results.json");
  if (fs.existsSync(resultsPath)) {
    try {
      results = JSON.parse(fs.readFileSync(resultsPath, "utf8")) as RunResults;
    } catch {
      results = {};
    }
  }
  return { id, events, results };
}

export function usageOf(event: LedgerEvent): Usage | null {
  const usage = event.meta?.usage;
  return usage && typeof usage === "object" ? (usage as Usage) : null;
}

function deepestQuestion(
  recall: RecallAnswer[],
  questions: RecallQuestion[],
  events: LedgerEvent[],
): DeepQuestion | null {
  const score = (questionId: string, mode: string) => {
    const row = recall.find(
      (candidate) =>
        candidate.question_id === questionId &&
        candidate.mode === mode &&
        !candidate.error,
    );
    return row ? row.score : 0;
  };
  const citation = (questionId: string): number | null => {
    const row = recall.find(
      (candidate) => candidate.question_id === questionId && candidate.mode === "full",
    );
    for (const raw of row?.receipts ?? []) {
      const target = parseReceipt(raw);
      const event = target
        ? events.find((candidate) => candidate.id === target.eventId)
        : undefined;
      if (!event) continue;
      const rows = linesOf(event.content).length - 1;
      if (rows > 100) return rows;
    }
    return null;
  };
  const text = new Map(questions.map((question) => [question.id, question.question]));
  const candidates = recall
    .filter((row) => row.mode === "full" && !row.error)
    .map((row) => ({
      id: row.question_id,
      question: text.get(row.question_id) ?? row.question_id,
      full: row.score,
      rag: score(row.question_id, "rag"),
      recent: score(row.question_id, "recent"),
      rows: citation(row.question_id),
    }))
    // Full memory must have solved it, and both short memories must have missed.
    .filter((entry) => entry.full >= 0.99 && entry.rag < 0.5 && entry.recent < 0.5)
    .sort((a, b) => b.question.length - a.question.length);
  return candidates[0] ?? null;
}

export function summarize(run: Run): RunSummary {
  const { events, results } = run;
  const chain = verifyChain(events);
  const chars = events.reduce((total, event) => total + event.content.length, 0);
  const recall = results.recall ?? [];
  const full = recall.filter((row) => row.mode === "full" && !row.error);
  const checks = checksFor(
    results.agent?.checks,
    results.agent?.receipts ?? [],
    events,
  );
  // A timed-out question counts as a miss, not as excluded — otherwise the
  // score drifts away from the report and from the other baselines.
  const modeAccuracy = (mode: string) =>
    average(recall.filter((row) => row.mode === mode).map((row) => row.score));
  const cache = full.reduce(
    (acc, row) => ({
      cached: acc.cached + (row.cached_tokens ?? 0),
      prompt: acc.prompt + (row.prompt_tokens ?? 0),
    }),
    { cached: 0, prompt: 0 },
  );
  // The API's own prompt_tokens beat any local estimate. The estimate stays
  // as a fallback for scripted runs, which never call a tokenizer.
  const measuredTokens = Math.max(
    0,
    ...events
      .filter((event) => event.kind === "assistant")
      .map(
        (event) =>
          Number((event.meta?.usage as Usage | undefined)?.prompt_tokens) || 0,
      ),
  );
  return {
    id: run.id,
    live: Boolean(results.live),
    resumed: Boolean(results.resumed),
    createdAt: results.created_at ?? run.id,
    events: events.length,
    approxTokens: measuredTokens || Math.floor(chars / 3),
    tokensMeasured: measuredTokens > 0,
    steps:
      results.agent?.steps ??
      events.filter((event) => event.kind === "assistant").length,
    finished: Boolean(results.agent?.finished),
    summary: (results.agent?.summary ?? "").trim(),
    task: (events.find((event) => event.kind === "user")?.content ?? "").trim(),
    questionCount: new Set(recall.map((row) => row.question_id)).size,
    receiptsOk: checks.filter((check) => check.ok).length,
    receiptsTotal: checks.length,
    fullAccuracy: average(full.map((row) => row.score)),
    ragAccuracy: modeAccuracy("rag"),
    recentAccuracy: modeAccuracy("recent"),
    receiptValidity: checks.length
      ? checks.filter((check) => check.ok).length / checks.length
      : 0,
    cacheRate: cache.prompt ? cache.cached / cache.prompt : 0,
    avgPromptTokens: full.length
      ? Math.round(
          full.reduce((total, row) => total + (row.prompt_tokens ?? 0), 0) /
            full.length,
        )
      : 0,
    deepQuestion: deepestQuestion(recall, results.questions ?? [], events),
    chainOk: chain.ok,
    chainBrokenAt: chain.brokenAt,
    chainReason: chain.reason,
  };
}

export function listRuns(): RunSummary[] {
  return listRunIds()
    .map((id) => loadRun(id))
    .filter((run): run is Run => run !== null)
    .map((run) => summarize(run));
}

export function questionIndex(results: RunResults): Record<string, RecallQuestion> {
  const index: Record<string, RecallQuestion> = {};
  for (const question of results.questions ?? []) index[question.id] = question;
  return index;
}

export type ReceiptTarget = {
  eventId: string;
  start: number | null;
  end: number | null;
};

export function parseReceipt(raw: string): ReceiptTarget | null {
  const match = /^(E\d{6})(?::L(\d+)(?:-L?(\d+))?)?$/.exec((raw ?? "").trim());
  if (!match) return null;
  const [, eventId, start, end] = match;
  if (start !== undefined) {
    const startLine = Number(start);
    const endLine = end !== undefined ? Number(end) : startLine;
    if (endLine < startLine) return null;
    return { eventId, start: startLine, end: endLine };
  }
  return { eventId, start: null, end: null };
}

export function receiptAnchor(raw: string): string {
  const target = parseReceipt(raw);
  if (!target) return "receipt-invalid";
  return target.start === null
    ? `receipt-${target.eventId}`
    : `receipt-${target.eventId}-L${target.start}-L${target.end}`;
}

export function resolveReceipt(
  events: LedgerEvent[],
  raw: string,
): ReceiptCheck {
  const target = parseReceipt(raw);
  const base = {
    raw,
    event_id: target?.eventId ?? "",
    start: target?.start ?? null,
    end: target?.end ?? null,
  };
  if (!target) {
    return { ...base, ok: false, reason: "malformed receipt", excerpt: "" };
  }
  const event = events.find((candidate) => candidate.id === target.eventId);
  if (!event) {
    return { ...base, ok: false, reason: "unknown event", excerpt: "" };
  }
  const lines = linesOf(event.content);
  if (target.start === null) {
    return {
      ...base,
      ok: true,
      reason: "",
      excerpt: lines.slice(0, 8).join("\n"),
    };
  }
  const end = target.end ?? target.start;
  if (target.start < 1 || end > lines.length) {
    return {
      ...base,
      ok: false,
      reason: `event has ${lines.length} lines`,
      excerpt: "",
    };
  }
  return {
    ...base,
    ok: true,
    reason: "",
    excerpt: lines.slice(target.start - 1, end).join("\n"),
  };
}

export function checksFor(
  rawChecks: unknown,
  receipts: string[],
  events: LedgerEvent[],
): ReceiptCheck[] {
  if (
    Array.isArray(rawChecks) &&
    rawChecks.every(
      (check) => check && typeof check === "object" && "ok" in check,
    )
  ) {
    return rawChecks as ReceiptCheck[];
  }
  return (receipts ?? []).map((raw) => resolveReceipt(events, raw));
}

export function citedRanges(checks: ReceiptCheck[]): Map<string, ReceiptTarget[]> {
  const ranges = new Map<string, ReceiptTarget[]>();
  for (const check of checks) {
    if (!check.ok) continue;
    const target = parseReceipt(check.raw);
    if (!target) continue;
    const list = ranges.get(target.eventId) ?? [];
    list.push(target);
    ranges.set(target.eventId, list);
  }
  return ranges;
}

export function average(values: number[]): number {
  if (!values.length) return 0;
  return values.reduce((total, value) => total + value, 0) / values.length;
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat("en-US").format(Math.round(value));
}

export function formatCompact(value: number): string {
  return new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(Math.round(value));
}

export function formatPercent(value: number, digits = 0): string {
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatTimestamp(id: string): string {
  const match = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z/.exec(id);
  if (!match) return id;
  const [, year, month, day, hour, minute] = match;
  return `${year}-${month}-${day} ${hour}:${minute} UTC`;
}

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

export function formatShortTimestamp(id: string): string {
  const match = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(id);
  if (!match) return id;
  const [, , month, day, hour, minute] = match;
  return `${Number(day)} ${MONTHS[Number(month) - 1] ?? month} · ${hour}:${minute} UTC`;
}

export function preview(content: string, max = 120): string {
  const flat = content.replace(/\s+/g, " ").trim();
  return flat.length > max ? `${flat.slice(0, max)}…` : flat;
}
