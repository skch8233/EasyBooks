import { useState } from "react";
import { toast } from "sonner";
import { Plus } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, PageHead, useList } from "@/components/industry/common";
import { CheckInForm, StayFolio } from "@/components/hotel/Stay";

const AddRoom = ({ reload }) => {
  const [f, setF] = useState({ number: "", room_type: "Deluxe", tariff: "" });
  const go = async () => { try { await api.post("/hotel/rooms", { ...f, tariff: Number(f.tariff) }); setF({ ...f, number: "" }); reload(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="flex items-end gap-2" data-testid="room-add-form"><Input className="w-24" placeholder="101" value={f.number} onChange={(e) => setF({ ...f, number: e.target.value })} data-testid="room-number-input" />
      <Input className="w-28" value={f.room_type} onChange={(e) => setF({ ...f, room_type: e.target.value })} data-testid="room-type-input" />
      <Input className="w-28" type="number" placeholder="Tariff" value={f.tariff} onChange={(e) => setF({ ...f, tariff: e.target.value })} data-testid="room-tariff-input" />
      <Button variant="outline" onClick={go} disabled={!f.number || !f.tariff} data-testid="room-add-button"><Plus className="h-4 w-4 mr-1" />Room</Button></div>
  );
};

export default function HotelRooms() {
  const { canWrite } = useApp();
  const [rooms, load] = useList("/hotel/rooms");
  const [sel, setSel] = useState(null);
  const room = (rooms || []).find((r) => r.id === sel);
  const occ = (rooms || []).filter((r) => r.status === "occupied").length;
  return (
    <div className="space-y-6" data-testid="hotel-rooms-page">
      <PageHead title="Rooms & Guests" sub={`${occ} of ${(rooms || []).length} rooms occupied. Room GST is 5% up to ₹7,500 a night and 18% above.`}>{canWrite && <AddRoom reload={load} />}</PageHead>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-6" data-testid="rooms-grid">
        {(rooms || []).map((r) => <button key={r.id} onClick={() => setSel(r.id)} data-testid={`room-card-${r.number}`}
          className={`rounded-xl border p-4 text-left transition-colors ${sel === r.id ? "ring-2 ring-primary" : ""} ${r.status === "occupied" ? "border-sky-300 bg-sky-50" : "bg-white hover:bg-slate-50"}`}>
          <div className="font-heading text-lg font-bold">{r.number}</div><div className="text-xs text-slate-500">{r.room_type} · {inr(r.tariff)}</div>
          <div className="mt-1 truncate text-xs font-medium" data-testid={`room-status-${r.number}`}>{r.status === "occupied" ? r.guest_name : "Vacant"}</div></button>)}
        {rooms && !rooms.length && <Card className="col-span-full text-center text-slate-400">Add your rooms to start</Card>}
      </div>
      {room && (room.stay_id ? <StayFolio key={room.stay_id} sid={room.stay_id} canWrite={canWrite} onClosed={() => { load(); }} />
        : canWrite && <CheckInForm key={room.id} room={room} onDone={load} />)}
    </div>
  );
}
