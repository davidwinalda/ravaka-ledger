import { Progress } from "@/components/ui/progress";
import {
  formatNumber,
  formatPercent,
  usageOf,
  type LedgerEvent,
  type RecallAnswer,
} from "@/lib/runs";

const MODE_ORDER = ["full", "rag", "recent"];
const MODE_LABEL: Record<string, string> = {
  full: "Whole notebook",
  rag: "Search",
  recent: "Last few minutes",
};

function Metric({
  label,
  value,
  note,
}: {
  label: string;
  value: string;
  note?: string;
}) {
  return (
    <div className="bg-background px-4 py-3">
      <div className="text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
        {label}
      </div>
      <div className="mt-1 font-sans text-2xl font-semibold tabular">
        {value}
      </div>
      {note && <div className="text-[10px] text-muted-foreground">{note}</div>}
    </div>
  );
}

export function UsagePanel({
  events,
  answers,
}: {
  events: LedgerEvent[];
  answers: RecallAnswer[];
}) {
  const turns = events
    .filter((event) => event.kind === "assistant")
    .map((event) => ({ id: event.id, usage: usageOf(event) ?? {} }));

  const prompts = turns.map((turn) => turn.usage.prompt_tokens ?? 0);
  const cached = turns.map(
    (turn) => turn.usage.prompt_tokens_details?.cached_tokens ?? 0,
  );
  const completions = turns.map((turn) => turn.usage.completion_tokens ?? 0);

  const totalPrompt = prompts.reduce((sum, value) => sum + value, 0);
  const totalCached = cached.reduce((sum, value) => sum + value, 0);
  const totalCompletion = completions.reduce((sum, value) => sum + value, 0);
  const cacheRate = totalPrompt ? totalCached / totalPrompt : 0;
  const peak = Math.max(0, ...prompts);

  const width = 640;
  const height = 96;
  const pad = 10;
  const max = Math.max(1, ...prompts);
  const x = (index: number) =>
    pad +
    (index * (width - 2 * pad)) / Math.max(1, turns.length - 1);
  const y = (value: number) => height - pad - (value / max) * (height - 2 * pad);
  const promptPoints = prompts
    .map((value, index) => `${x(index).toFixed(1)},${y(value).toFixed(1)}`)
    .join(" ");
  const cachedPoints = cached
    .map((value, index) => `${x(index).toFixed(1)},${y(value).toFixed(1)}`)
    .join(" ");

  const byMode = MODE_ORDER.map((mode) => {
    const rows = answers.filter((row) => row.mode === mode && !row.error);
    const prompt = rows.reduce((sum, row) => sum + row.prompt_tokens, 0);
    const hit = rows.reduce((sum, row) => sum + row.cached_tokens, 0);
    return {
      mode,
      count: rows.length,
      prompt: rows.length ? Math.round(prompt / rows.length) : 0,
      cache: prompt ? hit / prompt : 0,
    };
  });

  return (
    <div className="space-y-6">
      <p className="max-w-3xl text-xs leading-relaxed text-muted-foreground">
        Each turn re-reads the growing notebook. Cached text is charged at a
        discount, so most of the re-read is cheap.
      </p>
      <div className="grid grid-cols-2 gap-px border border-border bg-border md:grid-cols-4">
        <Metric label="Model turns" value={String(turns.length)} />
        <Metric
          label="Tokens read"
          value={formatNumber(totalPrompt)}
          note={`peak ${formatNumber(peak)} in one turn`}
        />
        <Metric
          label="Charged less (cache)"
          value={formatPercent(cacheRate)}
          note={`${formatNumber(totalCached)} tokens reused`}
        />
        <Metric
          label="Tokens written"
          value={formatNumber(totalCompletion)}
          note="thinking included"
        />
      </div>

      <section className="border border-border p-4">
        <div className="mb-3 flex items-baseline justify-between gap-4">
          <h3 className="font-sans text-sm font-semibold uppercase tracking-[0.16em]">
            What it read, turn by turn
          </h3>
          <div className="flex gap-4 text-[10px] text-muted-foreground">
            <span className="flex items-center gap-1">
              <span className="inline-block h-0.5 w-4 bg-primary" /> read
            </span>
            <span className="flex items-center gap-1">
              <span className="inline-block h-0.5 w-4 border-t border-dashed border-muted-foreground" />{" "}
              reused
            </span>
          </div>
        </div>
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="w-full"
          role="img"
          aria-label="Tokens read and reused per model turn"
        >
          <line
            x1={pad}
            y1={height - pad}
            x2={width - pad}
            y2={height - pad}
            stroke="var(--border)"
            strokeWidth="1"
          />
          <polyline
            points={promptPoints}
            fill="none"
            stroke="var(--primary)"
            strokeWidth="2"
          />
          <polyline
            points={cachedPoints}
            fill="none"
            stroke="var(--muted-foreground)"
            strokeWidth="1.5"
            strokeDasharray="4 4"
          />
        </svg>
        <div className="flex justify-between text-[10px] text-muted-foreground">
          <span>first turn</span>
          <span>max {formatNumber(max)} tokens</span>
          <span>last turn</span>
        </div>
      </section>

      <section className="border border-border p-4">
        <h3 className="mb-3 font-sans text-sm font-semibold uppercase tracking-[0.16em]">
          Why it stays cheap
        </h3>
        <Progress value={cacheRate * 100} className="h-2 rounded-none" />
        <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
          {formatPercent(cacheRate)} of all text sent came from cache. The
          notebook is only appended to, so earlier reads are reused — the model
          pays only for the new part.
        </p>
      </section>

      <section className="border border-border">
        <h3 className="border-b border-border px-4 py-3 font-sans text-sm font-semibold uppercase tracking-[0.16em]">
          What each kind of memory costs
        </h3>
        <table className="w-full text-left text-xs">
          <thead className="text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
            <tr className="border-b border-dashed border-border">
              <th className="px-4 py-2 font-normal">Memory</th>
              <th className="px-4 py-2 font-normal">Answers</th>
              <th className="px-4 py-2 text-right font-normal">Avg tokens read</th>
              <th className="px-4 py-2 text-right font-normal">From cache</th>
            </tr>
          </thead>
          <tbody>
            {byMode.map((row) => (
              <tr
                key={row.mode}
                className="border-b border-dashed border-border last:border-b-0"
              >
                <td className="px-4 py-2">
                  {MODE_LABEL[row.mode] ?? row.mode}
                </td>
                <td className="px-4 py-2 tabular">{row.count}</td>
                <td className="px-4 py-2 text-right tabular">
                  {formatNumber(row.prompt)}
                </td>
                <td className="px-4 py-2 text-right tabular">
                  {formatPercent(row.cache)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
