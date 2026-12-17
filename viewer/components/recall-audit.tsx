import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ReceiptChip } from "@/components/receipt-chip";
import {
  checksFor,
  formatNumber,
  formatPercent,
  type LedgerEvent,
  type RecallAnswer,
  type RecallQuestion,
} from "@/lib/runs";

const MODE_ORDER = ["full", "rag", "recent"];
const MODE_LABEL: Record<string, string> = {
  full: "Whole notebook",
  rag: "Search",
  recent: "Last few minutes",
};

function ModeBadge({ mode }: { mode: string }) {
  if (mode === "full") {
    return (
      <Badge className="rounded-none font-mono text-[9px] uppercase tracking-wider">
        {MODE_LABEL.full}
      </Badge>
    );
  }
  return (
    <Badge
      variant="outline"
      className="rounded-none font-mono text-[9px] uppercase tracking-wider"
    >
      {MODE_LABEL[mode] ?? mode}
    </Badge>
  );
}

function expectedText(question: RecallQuestion | undefined): string {
  if (!question?.expect?.length) return "";
  const text = question.expect
    .map((group) => group.join(" or "))
    .filter(Boolean)
    .join(" · ");
  if (text.length > 60) return "";
  return text;
}

export function RecallAudit({
  answers,
  questions,
  events,
  live = true,
}: {
  answers: RecallAnswer[];
  questions: Record<string, RecallQuestion>;
  events: LedgerEvent[];
  live?: boolean;
}) {
  const groups = new Map<string, RecallAnswer[]>();
  for (const answer of answers) {
    const list = groups.get(answer.question_id) ?? [];
    list.push(answer);
    groups.set(answer.question_id, list);
  }
  const known = Object.keys(questions);
  const ids = [
    ...known.filter((id) => groups.has(id)),
    ...[...groups.keys()].filter((id) => !known.includes(id)),
  ];

  if (!ids.length) {
    return (
      <p className="border border-dashed border-border p-6 text-sm text-muted-foreground">
        This session has no memory test results.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <p className="max-w-3xl text-xs leading-relaxed text-muted-foreground">
        The same {ids.length} questions, answered three ways. Scored on facts,
        with proofs checked. Open a row for the answer and its receipts.
      </p>
      <div className="border border-border bg-card">
        <div className="grid gap-px bg-border md:grid-cols-3">
          <div className="bg-card p-4">
            <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-primary">
              Whole notebook
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
              This ledger. Every step is kept, and all of it is read before each
              answer.
            </p>
          </div>
          <div className="bg-card p-4">
            <div className="font-mono text-[10px] uppercase tracking-[0.16em]">
              Search first (RAG)
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
              The usual alternative. History is cut into chunks, a keyword
              search (BM25) picks the top few, and the AI sees only those. It
              has to guess what matters before it knows the answer.
            </p>
          </div>
          <div className="bg-card p-4">
            <div className="font-mono text-[10px] uppercase tracking-[0.16em]">
              Last few minutes
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
              The other usual alternative. The AI sees only the latest slice;
              anything read earlier is gone.
            </p>
          </div>
        </div>
        <p className="border-t border-dashed border-border px-4 py-2.5 text-[11px] leading-relaxed text-muted-foreground">
          Search and last few minutes are the control group, not features.
          Same AI, same questions, same grading — only how much of the past
          they can read differs.
        </p>
      </div>
      {!live && (
        <p className="max-w-3xl border border-dashed border-destructive/40 bg-destructive/5 px-3 py-2 text-xs leading-relaxed text-muted-foreground">
          <span className="font-semibold text-foreground">Scripted AI.</span>{" "}
          These answers came from a lookup table, so the scores test this page,
          not the model. Receipts still point at real lines.
        </p>
      )}
      {ids.map((id, index) => {
        const rows = [...(groups.get(id) ?? [])].sort(
          (a, b) => MODE_ORDER.indexOf(a.mode) - MODE_ORDER.indexOf(b.mode),
        );
        const expected = expectedText(questions[id]);
        return (
          <Card key={id} className="rounded-none border-border bg-card">
            <CardHeader className="border-b border-dashed border-border">
              <div className="flex flex-wrap items-center gap-2 text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
                <span>Question {String(index + 1).padStart(2, "0")}</span>
                <Badge
                  variant="outline"
                  className="rounded-none font-mono text-[9px] tracking-normal"
                >
                  {id}
                </Badge>
                {expected && (
                  <span className="normal-case tracking-normal">
                    expected{" "}
                    <span className="font-mono text-foreground">{expected}</span>
                  </span>
                )}
              </div>
              <CardTitle className="font-sans text-lg leading-snug">
                {questions[id]?.question ?? id}
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-2">
              <div className="divide-y divide-dashed divide-border">
                {rows.map((row) => {
                  const checks = checksFor(row.checks, row.receipts, events);
                  const ok = checks.filter((check) => check.ok).length;
                  const cacheRate = row.prompt_tokens
                    ? row.cached_tokens / row.prompt_tokens
                    : 0;
                  return (
                    <details key={row.mode} className="py-2">
                      <summary className="grid grid-cols-[7.5rem_1fr_2.75rem] items-center gap-3 text-xs md:grid-cols-[9rem_1fr_3rem_7.5rem_9rem]">
                        <ModeBadge mode={row.mode} />
                        <span
                          className="score-bar"
                          data-mode={row.mode}
                          aria-label={`score ${row.score.toFixed(2)}`}
                        >
                          <span
                            style={{
                              width: `${Math.round(row.score * 100)}%`,
                            }}
                          />
                        </span>
                        <span className="tabular text-right font-semibold">
                          {row.error ? "err" : formatPercent(row.score)}
                        </span>
                        <span className="hidden whitespace-nowrap text-[10px] text-muted-foreground md:block">
                          {ok}/{checks.length} claims verified
                        </span>
                        <span className="hidden whitespace-nowrap text-[10px] text-muted-foreground md:block">
                          {formatNumber(row.prompt_tokens)} tok ·{" "}
                          {formatPercent(cacheRate)} cached
                        </span>
                      </summary>
                      <div className="mt-2 border-l-2 border-primary/40 pl-3 text-xs leading-relaxed">
                        {row.error ? (
                          <p className="text-destructive">{row.error}</p>
                        ) : (
                          <p className="whitespace-pre-wrap">{row.answer}</p>
                        )}
                        {checks.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1">
                            {checks.map((check, checkIndex) => (
                              <ReceiptChip
                                key={`${check.raw}-${checkIndex}`}
                                raw={check.raw}
                                ok={check.ok}
                              />
                            ))}
                          </div>
                        )}
                      </div>
                    </details>
                  );
                })}
              </div>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
