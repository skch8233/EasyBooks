import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export const KIND_LABEL = { factory: "Factory", godown: "Godown / warehouse", shop: "Shop / showroom", office: "Office", site: "Site", other: "Other" };

export const LocationDialog = ({ loc, onClose, onSaved }) => {
  const [f, setF] = useState({ name: loc.name || "", kind: loc.kind || "godown", address: loc.address || "" });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try { await (loc.id ? api.put(`/stock-locations/${loc.id}`, f) : api.post("/stock-locations", f)); toast.success("Location saved"); onSaved(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-md" data-testid="location-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">{loc.id ? "Edit location" : "Add location"}</DialogTitle></DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1"><Label>Name</Label><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Factory - Unit 2, Godown Bhiwandi" data-testid="location-name-input" /></div>
          <div className="space-y-1"><Label>Type</Label><select className="h-10 w-full rounded-md border bg-white px-3 text-sm" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })} data-testid="location-kind-select">
            {Object.entries(KIND_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
          <div className="space-y-1"><Label>Address (optional)</Label><Input value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} data-testid="location-address-input" /></div>
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button onClick={save} disabled={busy || !f.name.trim()} data-testid="location-save-btn">Save</Button></div>
        </div>
      </DialogContent>
    </Dialog>
  );
};
