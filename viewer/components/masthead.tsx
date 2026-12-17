import Link from "next/link";

export function Masthead() {
  return (
    <header className="border-b-2 border-double border-foreground/60">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-end justify-between gap-x-6 gap-y-2 px-5 py-4">
        <Link
          href="/"
          className="font-sans text-lg font-semibold uppercase tracking-[0.22em]"
        >
          Ravaka Ledger
        </Link>
        <p className="hidden text-[10px] uppercase tracking-[0.32em] text-muted-foreground sm:block">
          an always-on agent&rsquo;s memory, with receipts
        </p>
      </div>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="mt-auto border-t border-dashed border-border">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap justify-between gap-2 px-5 py-4 text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
        <span>Ravaka Ledger · Contextmaxxing entry</span>
        <span>SubQ Savant · 4M context</span>
      </div>
    </footer>
  );
}
