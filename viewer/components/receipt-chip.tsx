import Link from "next/link";
import { receiptAnchor } from "@/lib/runs";

export function ReceiptChip({
  raw,
  ok = true,
}: {
  raw: string;
  ok?: boolean;
}) {
  return (
    <Link
      href={`#${receiptAnchor(raw)}`}
      className="receipt-chip"
      data-ok={ok}
      title={ok ? "Resolves against the ledger" : "Does not resolve"}
    >
      {raw}
    </Link>
  );
}
