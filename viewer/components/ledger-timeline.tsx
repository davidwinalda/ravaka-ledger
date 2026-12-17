import { Badge } from "@/components/ui/badge";
import {
  linesOf,
  preview,
  type LedgerEvent,
  type ReceiptTarget,
} from "@/lib/runs";

const KIND_STYLE: Record<
  string,
  { label: string; badge: string; dot: string }
> = {
  user: {
    label: "You",
    badge: "border-primary text-primary",
    dot: "bg-primary",
  },
  assistant: {
    label: "Agent",
    badge: "border-foreground bg-foreground text-background",
    dot: "bg-foreground",
  },
  tool_result: {
    label: "Tool output",
    badge: "border-border text-muted-foreground",
    dot: "bg-muted-foreground",
  },
  screen: {
    label: "Screen",
    badge: "border-dashed border-muted-foreground text-muted-foreground",
    dot: "bg-muted-foreground",
  },
  observation: {
    label: "Workspace",
    badge: "border-border text-muted-foreground",
    dot: "bg-border",
  },
  note: {
    label: "Note",
    badge: "border-border text-muted-foreground",
    dot: "bg-border",
  },
  system: {
    label: "System",
    badge: "border-border text-muted-foreground",
    dot: "bg-border",
  },
};

type ToolCall = {
  id: string;
  type?: string;
  function?: { name?: string; arguments?: string };
};

const SKIP_META = new Set(["tool_calls", "usage", "args", "tool_call_id"]);

const MAX_LINES = 140;

type Block =
  | { kind: "lines"; from: number; to: number }
  | { kind: "gap"; count: number };

function visibleBlocks(content: string, ranges: ReceiptTarget[]): Block[] {
  const lines = linesOf(content);
  if (lines.length <= MAX_LINES) {
    return [{ kind: "lines", from: 1, to: lines.length }];
  }
  const show = new Set<number>();
  for (let n = 1; n <= Math.min(6, lines.length); n += 1) show.add(n);
  for (let n = Math.max(1, lines.length - 2); n <= lines.length; n += 1) {
    show.add(n);
  }
  for (const range of ranges) {
    const start = Math.max(1, (range.start ?? 1) - 8);
    const end = Math.min(lines.length, (range.end ?? range.start ?? 1) + 8);
    for (let n = start; n <= end; n += 1) show.add(n);
  }
  if (!ranges.length) {
    for (let n = 1; n <= Math.min(60, lines.length); n += 1) show.add(n);
  }
  const sorted = [...show].sort((a, b) => a - b);
  const blocks: Block[] = [];
  let previous = 0;
  for (const number of sorted) {
    if (number > previous + 1) {
      blocks.push({ kind: "gap", count: number - previous - 1 });
    }
    const last = blocks[blocks.length - 1];
    if (last?.kind === "lines" && last.to === number - 1) last.to = number;
    else blocks.push({ kind: "lines", from: number, to: number });
    previous = number;
  }
  if (previous < lines.length) {
    blocks.push({ kind: "gap", count: lines.length - previous });
  }
  return blocks;
}

function eventPreview(event: LedgerEvent): string {
  if (event.kind === "assistant") {
    const calls = (event.meta.tool_calls ?? []) as ToolCall[];
    if (calls.length) {
      return calls.map((call) => call.function?.name ?? "?").join(" · ");
    }
  }
  if (event.kind === "tool_result") {
    const name = typeof event.meta.name === "string" ? event.meta.name : null;
    const exit =
      typeof event.meta.exit_code === "number"
        ? `exit ${event.meta.exit_code}`
        : null;
    return [name, exit, preview(event.content, 70)].filter(Boolean).join(" · ");
  }
  return preview(event.content, 110);
}

function metaRows(event: LedgerEvent): Array<[string, string]> {
  return Object.entries(event.meta)
    .filter(
      ([key, value]) =>
        !SKIP_META.has(key) &&
        (typeof value === "string" ||
          typeof value === "number" ||
          typeof value === "boolean"),
    )
    .map(([key, value]) => [key, String(value)]);
}

export function LedgerTimeline({
  events,
  ranges,
  highlight,
}: {
  events: LedgerEvent[];
  ranges: Map<string, ReceiptTarget[]>;
  highlight: Map<string, ReceiptTarget[]>;
}) {
  return (
    <div className="border border-border">
      {events.map((event) => {
        const lines = linesOf(event.content);
        const eventRanges = ranges.get(event.id) ?? [];
        const eventHighlight = highlight.get(event.id) ?? [];
        const calls = (event.meta.tool_calls ?? []) as ToolCall[];
        const style = KIND_STYLE[event.kind] ?? {
          label: event.kind,
          badge: "border-border text-muted-foreground",
          dot: "bg-border",
        };
        return (
          <details
            key={event.id}
            id={event.id}
            open={eventHighlight.length > 0}
            className="group border-b border-dashed border-border last:border-b-0 target:bg-primary/5"
          >
            <summary className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2.5 hover:bg-muted/50">
              <span
                className={`size-1.5 shrink-0 rounded-full ${style.dot}`}
                aria-hidden
              />
              <span className="w-20 shrink-0 text-[11px] font-semibold">
                {style.label}
              </span>
              <Badge
                variant="outline"
                className={`hidden rounded-none font-mono text-[9px] uppercase tracking-wider sm:inline-flex ${style.badge}`}
              >
                {event.kind}
              </Badge>
              <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
                {eventPreview(event)}
              </span>
              {eventHighlight.length > 0 && (
                <span className="shrink-0 text-[9px] font-semibold uppercase tracking-[0.14em] text-primary">
                  cited
                </span>
              )}
              <span className="shrink-0 font-mono text-[9px] text-muted-foreground max-sm:hidden">
                {event.id}
              </span>
              <span className="shrink-0 text-[9px] text-muted-foreground tabular max-sm:hidden">
                {lines.length} ln · {event.ts.slice(11, 19)}
              </span>
            </summary>

            <div className="border-t border-dashed border-border bg-card px-3 py-3">
              <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-[10px] text-muted-foreground">
                <span>source: {event.source}</span>
                <span>{event.ts}</span>
                {metaRows(event).map(([key, value]) => (
                  <span key={key}>
                    {key}: {value}
                  </span>
                ))}
              </div>

              {calls.length > 0 && (
                <div className="mb-2 flex flex-wrap gap-2">
                  {calls.map((call) => (
                    <span
                      key={call.id}
                      className="border border-border bg-background px-2 py-1 text-[11px]"
                    >
                      <strong className="text-primary">
                        {call.function?.name}
                      </strong>
                      <span className="text-muted-foreground">
                        {" "}
                        {preview(call.function?.arguments ?? "", 90)}
                      </span>
                    </span>
                  ))}
                </div>
              )}

              <div className="text-xs leading-relaxed">
                {visibleBlocks(event.content, eventRanges).map((block, index) =>
                  block.kind === "gap" ? (
                    <div key={`gap-${index}`} className="ledger-gap">
                      … {block.count} lines not shown (the full event is in the
                      ledger) …
                    </div>
                  ) : (
                    <div key={`lines-${block.from}`}>
                      {Array.from(
                        { length: block.to - block.from + 1 },
                        (_, offset) => block.from + offset,
                      ).map((number) => {
                        const cited = eventHighlight.some((range) => {
                          if (range.start === null) return true;
                          return (
                            number >= range.start &&
                            number <= (range.end ?? range.start)
                          );
                        });
                        return (
                          <span
                            key={number}
                            className="ledger-line"
                            data-event={event.id}
                            data-line={number}
                            data-cited={cited ? "true" : undefined}
                          >
                            <span className="line-no">{number}</span>
                            <span>{lines[number - 1] || " "}</span>
                          </span>
                        );
                      })}
                    </div>
                  ),
                )}
              </div>
            </div>
          </details>
        );
      })}
    </div>
  );
}
