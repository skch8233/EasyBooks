import { useNavigate } from "react-router-dom";
import { Plus } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

const ITEMS = [["Sales invoice", "/voucher/sales"], ["Purchase bill", "/voucher/purchase"], ["Receipt", "/voucher/receipt"], ["Payment", "/voucher/payment"],
  ["Journal", "/voucher/journal"], ["Contra", "/voucher/contra"]];
const MASTERS = [["Ledger", "/ledgers?new=1"], ["Stock item", "/stock"], ["Group / cost centre", "/groups-centres"]];

export const QuickCreate = () => {
  const { canWrite, industry } = useApp();
  const nav = useNavigate();
  if (!canWrite || industry?.industry_mode === "billing") return null;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild><Button className="h-10" data-testid="quick-create-button"><Plus className="h-4 w-4 sm:mr-1" /><span className="hidden sm:inline">New</span></Button></DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52" data-testid="quick-create-menu">
        <DropdownMenuLabel>Voucher</DropdownMenuLabel>
        {ITEMS.map(([l, to]) => <DropdownMenuItem key={to} onSelect={() => nav(to)} data-testid={`quick-create-${to.split("/").pop()}`}>{l}</DropdownMenuItem>)}
        <DropdownMenuSeparator /><DropdownMenuLabel>Master</DropdownMenuLabel>
        {MASTERS.map(([l, to]) => <DropdownMenuItem key={to} onSelect={() => nav(to)} data-testid={`quick-create-${l.split(" ")[0].toLowerCase()}`}>{l}</DropdownMenuItem>)}
      </DropdownMenuContent>
    </DropdownMenu>
  );
};
