import { useState } from "react";
import { MoreHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { LinkDialog } from "./LinkDialog";
import { BookDialog } from "./BookDialog";

export const RowActions = ({ base, run, r, call }) => {
  const [dlg, setDlg] = useState(null);
  const busy = ["pending", "approved"].includes(r.draft?.status);
  const accept = () => { const note = window.prompt("Note for accepting this row (optional)", ""); if (note !== null) call("accept", { key: r.key, note }, "Accepted"); };
  const items = [
    r.portal && r.status !== "duplicate" && ["link", "Link to a bill...", () => setDlg("link")],
    r.manual && ["unlink", "Remove manual link", () => call("link", { key: r.key, voucher_id: null }, "Link removed")],
    r.status !== "matched" && !r.accepted && ["accept", "Accept as is", accept],
    r.accepted && ["unaccept", "Undo accept", () => call("accept", { key: r.key, accept: false }, "Accept removed")],
    r.status === "missing_in_books" && !busy && ["book", "Book this bill (for approval)", () => setDlg("book")],
    ["missing_in_portal", "mismatch"].includes(r.status) && r.books && r.books.tax > 0 && (r.status === "missing_in_portal" || r.diff.tax > 0) && !busy &&
      ["hold", "Hold ITC (for approval)", () => window.confirm("Send a journal moving this ITC to 'ITC on Hold' for approval?") && call("propose", { key: r.key, action: "hold" }, "Sent for approval")],
  ].filter(Boolean);
  if (!items.length) return null;
  return (
    <>
      <DropdownMenu><DropdownMenuTrigger asChild><Button size="sm" variant="outline" data-testid={`recon-actions-${r.key}`}><MoreHorizontal className="h-4 w-4" /></Button></DropdownMenuTrigger>
        <DropdownMenuContent align="end">{items.map(([k, l, fn]) => <DropdownMenuItem key={k} onClick={fn} data-testid={`recon-act-${k}-${r.key}`}>{l}</DropdownMenuItem>)}</DropdownMenuContent></DropdownMenu>
      {dlg === "link" && <LinkDialog base={base} run={run} r={r} onClose={() => setDlg(null)} call={call} />}
      {dlg === "book" && <BookDialog base={base} r={r} onClose={() => setDlg(null)} call={call} />}
    </>
  );
};
