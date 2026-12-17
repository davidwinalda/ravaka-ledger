import { createHash } from "node:crypto";

import type { LedgerEvent } from "@/lib/runs";

const GENESIS = "0".repeat(64);

/**
 * Python's json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False).
 * Keys are sorted at every level; numbers are the only place JS and Python can
 * disagree, and the ledger only writes integers.
 */
function canonical(value: unknown): string {
  if (value === null || value === undefined) return "null";
  if (Array.isArray(value)) {
    return `[${value.map(canonical).join(",")}]`;
  }
  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    const body = Object.keys(record)
      .sort()
      .map((key) => `${JSON.stringify(key)}:${canonical(record[key])}`)
      .join(",");
    return `{${body}}`;
  }
  if (typeof value === "number") {
    return Number.isInteger(value) ? String(value) : JSON.stringify(value);
  }
  return JSON.stringify(value);
}

export type ChainCheck = {
  ok: boolean;
  brokenAt: string | null;
  reason: string;
  checked: number;
};

/**
 * Recomputes the hash chain from the file itself. The viewer never trusts the
 * stored hash: it rebuilds every digest the way `ravaka_ledger.events` does.
 */
export function verifyChain(events: LedgerEvent[]): ChainCheck {
  let prev = GENESIS;
  for (let index = 0; index < events.length; index += 1) {
    const event = events[index];
    if (event.seq !== index + 1) {
      return {
        ok: false,
        brokenAt: event.id,
        reason: `expected event ${index + 1}, found ${event.seq}`,
        checked: index,
      };
    }
    if (event.prev_hash !== prev) {
      return {
        ok: false,
        brokenAt: event.id,
        reason: "this event does not point at the previous hash",
        checked: index,
      };
    }
    const body = {
      seq: event.seq,
      ts: event.ts,
      kind: event.kind,
      source: event.source,
      content: event.content,
      meta: event.meta ?? {},
    };
    const digest = createHash("sha256")
      .update(prev + canonical(body), "utf8")
      .digest("hex");
    if (digest !== event.hash) {
      return {
        ok: false,
        brokenAt: event.id,
        reason: "content no longer matches its hash",
        checked: index,
      };
    }
    prev = event.hash;
  }
  return { ok: true, brokenAt: null, reason: "", checked: events.length };
}
