import { useState } from "react";
import { toast } from "sonner";
import { Banknote, CheckCircle2, ChefHat, Printer, ScanBarcode, Scale, XCircle } from "lucide-react";
import { Input } from "@/components/ui/input";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Card, PageHead, Pick } from "@/components/industry/common";
import { connectDrawerPort, connectScale, disconnectScale, drawerConnected, forgetDrawerPort, getHw, isDesktopApp, kickDrawer, lastWeight, scaleConnected, serialSupported, setHw, useBarcodeScanner } from "@/lib/hardware";
import { printKot, printThermal } from "@/lib/receipts";

const Ok = ({ ok, children }) => <div className="flex items-start gap-2 text-sm">{ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />}<span>{children}</span></div>;

const Support = () => (
  <Card className="space-y-2" data-testid="hw-support">
    <div className="font-semibold">What works where</div>
    <Ok ok>Barcode scanners (USB or Bluetooth, keyboard type) - every browser and the offline app.</Ok>
    <Ok ok>Thermal printer 58 mm / 80 mm - every browser and the offline app, through the normal print window. Set the paper size once in the printer driver.</Ok>
    <Ok ok={serialSupported()}>Cash drawer opened directly (drawer-kick through a serial / USB-serial receipt printer) - Chrome or Edge on a desktop, and the offline Windows app. {serialSupported() ? "This browser supports it." : "This browser does not support it."}</Ok>
    <Ok ok>Cash drawer through the printer driver ("open drawer after print" in the printer settings) - any browser, works with USB printers that are not serial.</Ok>
    <Ok ok={serialSupported()}>Weighing scale on a serial / USB-serial cable - Chrome or Edge on a desktop, and the offline Windows app.</Ok>
    <div className="text-sm font-medium text-slate-700" data-testid="hw-coverage">Used on: POS billing (retail and pharmacy counters - medicines are sold through POS), restaurant Tables & Billing and the Kitchen Orders screen.</div>
    <div className="text-xs text-slate-500">You are using {isDesktopApp() ? "the offline Windows app" : "a web browser"}. Nothing here is simulated: if a device is not connected, it says so.</div>
  </Card>
);

const ScanTest = ({ hw, upd }) => {
  const [last, setLast] = useState("");
  useBarcodeScanner((c) => setLast(c), hw.scanner);
  return (
    <Card className="space-y-2" data-testid="hw-scan-test"><div className="flex items-center gap-2 font-semibold"><ScanBarcode className="h-5 w-5" />Barcode scanner</div>
      <label className="flex items-center gap-3 text-sm"><Switch checked={hw.scanner} onCheckedChange={(v) => upd({ scanner: v })} data-testid="hw-scanner-switch" />Add items by scanning on billing screens</label>
      <div className="text-sm text-slate-600">Scan any barcode now. Scanners type very fast and press Enter, so a scan is told apart from normal typing.</div>
      <div className="rounded-lg border bg-slate-50 p-3 font-mono text-lg" data-testid="hw-scan-result">{hw.scanner ? last || "Waiting for a scan..." : "Scanner is switched off"}</div></Card>
  );
};

export default function Hardware() {
  const { settings } = useApp();
  const [hw, setState] = useState(getHw());
  const [conn, setConn] = useState(drawerConnected());
  const upd = (v) => { setHw(v); setState(getHw()); };
  const connect = async () => {
    try { await connectDrawerPort(); setConn(true); toast.success("Printer connected for the cash drawer"); } catch (e) { toast.error(e.message); }
  };
  const [wt, setWt] = useState(lastWeight());
  const [sc, setSc] = useState(scaleConnected());
  const scaleOn = async () => { try { await connectScale(setWt); setSc(true); toast.success("Scale connected"); } catch (e) { toast.error(e.message); } };
  const kotTest = () => printKot({ number: "KOT/TEST", table_name: "T1", order_no: "ORD/TEST", items: [{ name: "Paneer tikka", qty: 2, category: "Starters", note: "less spicy" }] }, hw.width, "");
  const test = () => printThermal(settings, { voucher_no: "TEST", date: new Date().toISOString().slice(0, 10), totals: { taxable: 100, cgst: 2.5, sgst: 2.5, total: 105 } },
    [{ name: "Test item", qty: 1, rate: 100, gst_rate: 5 }], "Cash", hw.width);
  const open = async () => { try { await kickDrawer(); toast.success("Drawer signal sent"); } catch (e) { toast.error(e.message); } };
  return (
    <div className="space-y-6" data-testid="hardware-page">
      <PageHead title="Hardware setup" sub="Thermal printer, barcode scanner and cash drawer for the billing counter. These settings are saved on this computer." />
      <Support />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="space-y-3" data-testid="hw-printer"><div className="flex items-center gap-2 font-semibold"><Printer className="h-5 w-5" />Thermal printer</div>
          <div className="flex items-center gap-3 text-sm">Paper width<Pick className="w-32" value={hw.width} onChange={(v) => upd({ width: v })} data-testid="hw-width-select"><option value="58">58 mm</option><option value="80">80 mm</option></Pick></div>
          <label className="flex items-center gap-3 text-sm"><Switch checked={hw.autoPrint} onCheckedChange={(v) => upd({ autoPrint: v })} data-testid="hw-autoprint-switch" />Print the receipt after every POS bill</label>
          <Button variant="outline" onClick={test} data-testid="hw-test-print-button">Print a test receipt</Button></Card>
        <Card className="space-y-3" data-testid="hw-drawer"><div className="flex items-center gap-2 font-semibold"><Banknote className="h-5 w-5" />Cash drawer</div>
          <div className="flex items-center gap-3 text-sm">Opens by<Pick className="w-64" value={hw.drawer} onChange={(v) => upd({ drawer: v })} data-testid="hw-drawer-select"><option value="none">No cash drawer</option><option value="serial">Direct signal (serial printer)</option><option value="driver">Printer driver setting</option></Pick></div>
          {hw.drawer === "serial" && <><div className="text-sm" data-testid="hw-drawer-status">{conn ? "Printer connected on this computer." : "Not connected yet. Connect once after opening the app."}</div>
            <div className="flex gap-2"><Button variant="outline" onClick={connect} disabled={!serialSupported()} data-testid="hw-connect-button">Connect printer</Button>
              <Button variant="outline" onClick={open} disabled={!conn} data-testid="hw-open-drawer-button">Open drawer now</Button>
              {conn && <Button variant="ghost" onClick={async () => { await forgetDrawerPort(); setConn(false); }} data-testid="hw-disconnect-button">Disconnect</Button>}</div></>}
          {hw.drawer === "driver" && <div className="text-sm text-slate-600">In Windows printer settings, turn on "Open cash drawer" (or "Cash drawer kick") for this printer. The drawer then opens whenever a receipt prints.</div>}
          {hw.drawer === "serial" && <label className="flex items-center gap-3 text-sm"><Switch checked={hw.kickAfterCash} onCheckedChange={(v) => upd({ kickAfterCash: v })} data-testid="hw-kick-switch" />Open after cash bills only</label>}</Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="space-y-3" data-testid="hw-scale"><div className="flex items-center gap-2 font-semibold"><Scale className="h-5 w-5" />Weighing scale</div>
          <div className="text-sm text-slate-600">Connect the scale once after opening the app. On POS, the Weigh button on a cart line puts the live weight (kg) as the quantity.</div>
          <div className="rounded-lg border bg-slate-50 p-3 font-mono text-2xl" data-testid="hw-scale-reading">{sc ? (wt === null ? "Waiting for weight..." : `${wt.toFixed(3)} kg`) : "Not connected"}</div>
          <div className="flex gap-2"><Button variant="outline" onClick={scaleOn} disabled={!serialSupported() || sc} data-testid="hw-scale-connect-button">Connect scale</Button>
            {sc && <Button variant="ghost" onClick={async () => { await disconnectScale(); setSc(false); setWt(null); }} data-testid="hw-scale-disconnect-button">Disconnect</Button>}</div></Card>
        <Card className="space-y-3" data-testid="hw-kot"><div className="flex items-center gap-2 font-semibold"><ChefHat className="h-5 w-5" />Restaurant printing on this counter</div>
          <div className="flex items-center gap-3 text-sm">KOT printing<Pick className="w-72" value={hw.kot} onChange={(v) => upd({ kot: v })} data-testid="hw-kot-select"><option value="off">This computer does not print KOTs</option><option value="send">Print the KOT when a waiter sends it here</option><option value="kitchen">Kitchen printer: print every new KOT automatically</option></Pick></div>
          {hw.kot !== "off" && <div className="space-y-1 text-sm"><div>Only these menu categories (blank = all), e.g. "Bar" for a bar printer</div><Input value={hw.kotCats} onChange={(e) => upd({ kotCats: e.target.value })} placeholder="Starters, Main course" data-testid="hw-kot-cats-input" /></div>}
          <label className="flex items-center gap-3 text-sm"><Switch checked={hw.billPrint} onCheckedChange={(v) => upd({ billPrint: v })} data-testid="hw-billprint-switch" />Print the table bill on this counter</label>
          <Button variant="outline" onClick={kotTest} data-testid="hw-kot-test-button">Print a test KOT</Button>
          <div className="text-xs text-slate-500">Each computer prints to its own default printer. Set the kitchen computer's default printer to the kitchen thermal printer.</div></Card>
      </div>
      <ScanTest hw={hw} upd={upd} />
    </div>
  );
}
