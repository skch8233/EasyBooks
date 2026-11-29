import { useState } from "react";
import { Check, ChevronsUpDown } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from "@/components/ui/command";

export const SearchSelect = ({ options, value, onChange, placeholder = "Select", empty = "Nothing found.", testid, disabled, className = "h-10" }) => {
  const [open, setOpen] = useState(false);
  const sel = options.find((o) => o.value === value);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" disabled={disabled} data-testid={testid}
          className={`flex w-full items-center justify-between rounded-md border border-input bg-white px-3 text-left text-sm hover:border-slate-400 focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60 ${className}`}>
          <span className={sel ? "text-slate-900 truncate" : "text-slate-400"}>{sel ? sel.label : placeholder}</span>
          <ChevronsUpDown className="h-4 w-4 shrink-0 text-slate-400" />
        </button>
      </PopoverTrigger>
      <PopoverContent className="p-0 w-[--radix-popover-trigger-width] min-w-[260px]" align="start">
        <Command filter={(v, s) => (v.toLowerCase().includes(s.toLowerCase()) ? 1 : 0)}>
          <CommandInput placeholder="Type to search..." data-testid={testid && `${testid}-search`} />
          <CommandList>
            <CommandEmpty>{empty}</CommandEmpty>
            {options.map((o, i) => (
              <CommandItem key={o.value || `none-${i}`} value={`${o.label} ${o.sub || ""} ${o.value}`} onSelect={() => { onChange(o.value); setOpen(false); }}
                data-testid={testid && `${testid}-option-${o.value || "none"}`}>
                <Check className={`h-4 w-4 mr-2 ${value === o.value ? "opacity-100" : "opacity-0"}`} />
                <span className="truncate">{o.label}{o.sub && <span className="block text-[11px] text-slate-500">{o.sub}</span>}</span>
              </CommandItem>
            ))}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
};
