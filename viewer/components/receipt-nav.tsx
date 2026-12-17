"use client";

import { useEffect } from "react";

const RECEIPT_HASH = /^receipt-(E\d{6})(?:-L(\d+)-L(\d+))?$/;

function apply(hash: string): boolean {
  const match = RECEIPT_HASH.exec(hash);
  if (!match) return false;
  const [, eventId, start, end] = match;
  const startLine = start ? Number(start) : null;
  const endLine = end ? Number(end) : null;

  const details = document.getElementById(eventId);
  if (!(details instanceof HTMLDetailsElement)) return false;
  details.open = true;

  document
    .querySelectorAll<HTMLElement>("[data-line][data-cited]")
    .forEach((line) => line.removeAttribute("data-cited"));

  const lines = document.querySelectorAll<HTMLElement>(
    `[data-event="${eventId}"][data-line]`,
  );
  const matched: HTMLElement[] = [];
  lines.forEach((line) => {
    const number = Number(line.dataset.line);
    const inside =
      startLine === null
        ? true
        : number >= startLine && number <= (endLine ?? startLine);
    if (inside) {
      line.dataset.cited = "true";
      matched.push(line);
    }
  });
  matched[0]?.scrollIntoView({ block: "center", behavior: "smooth" });
  return true;
}

// The story tab can be unmounted while another tab is active. Switching tabs
// and scrolling both take a frame, so retry briefly instead of giving up.
function applyWithRetry(hash: string) {
  let attempts = 0;
  const attempt = () => {
    if (apply(hash) || attempts >= 4) return;
    attempts += 1;
    requestAnimationFrame(attempt);
  };
  requestAnimationFrame(attempt);
}

export function ReceiptNav() {
  useEffect(() => {
    const showEvidence = (hash: string) => {
      if (!hash.startsWith("receipt-")) return;
      window.dispatchEvent(new Event("ledger:story"));
      applyWithRetry(hash);
    };

    const handleHash = () => showEvidence(window.location.hash.slice(1));
    const handleClick = (click: MouseEvent) => {
      const target = click.target as HTMLElement | null;
      const anchor = target?.closest<HTMLAnchorElement>('a[href^="#receipt-"]');
      if (!anchor) return;
      click.preventDefault();
      const hash = anchor.getAttribute("href")!.slice(1);
      window.history.replaceState(null, "", `#${hash}`);
      showEvidence(hash);
    };

    handleHash();
    window.addEventListener("hashchange", handleHash);
    document.addEventListener("click", handleClick);
    return () => {
      window.removeEventListener("hashchange", handleHash);
      document.removeEventListener("click", handleClick);
    };
  }, []);

  return null;
}
