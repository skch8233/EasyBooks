const { app, BrowserWindow, dialog, shell } = require("electron");
const { execFile, spawn } = require("child_process");
const net = require("net");
const crypto = require("crypto");
const fs = require("fs");
const http = require("http");
const path = require("path");
// keep data folder of earlier "Easy Books" installs
app.setPath("userData", path.join(app.getPath("appData"), "Easy Books"));

// Public key used to verify activation codes (matches LICENCE_PUBLIC_KEY on the website server).
const LICENCE_PUBLIC_KEY = "G8Jy7VEVHgl6Vp6oRf645qoqsqcoEf3XqWXiJG8-E_g";
const API_PORT = 8765;
const DB_PORT = 27718;
const procs = [];

const res = (...p) => (app.isPackaged ? path.join(process.resourcesPath, ...p) : path.join(__dirname, "..", "dist-resources", ...p));

function secret(dataDir) {
  const f = path.join(dataDir, "secret.key");
  if (!fs.existsSync(f)) fs.writeFileSync(f, crypto.randomBytes(32).toString("hex"));
  return fs.readFileSync(f, "utf8").trim();
}

// Every start writes the server and database output here, so a failed start can be diagnosed on the customer's PC.
function logFile(dataDir, name) {
  const dir = path.join(dataDir, "logs");
  fs.mkdirSync(dir, { recursive: true });
  const f = path.join(dir, name);
  try { if (fs.existsSync(f) && fs.statSync(f).size > 5 * 1024 * 1024) fs.renameSync(f, `${f}.old`); } catch (e) { /* keep going */ }
  const out = fs.createWriteStream(f, { flags: "a" });
  out.write(`\n===== ${new Date().toISOString()} start (app ${app.getVersion()}) =====\n`);
  return { f, out };
}

function start(cmd, args, env, log) {
  const p = spawn(cmd, args, { env: { ...process.env, ...env }, windowsHide: true });
  p.stdout.pipe(log.out, { end: false });
  p.stderr.pipe(log.out, { end: false });
  p.on("error", (e) => { log.out.write(`could not start ${cmd}: ${e.message}\n`); p.exited = true; });
  p.on("exit", (code) => { log.out.write(`${path.basename(cmd)} exited with code ${code}\n`); p.exited = true; });
  procs.push(p);
  return p;
}

function portBusy(port) {
  return new Promise((resolve) => {
    const s = net.connect(port, "127.0.0.1");
    s.on("connect", () => { s.destroy(); resolve(true); });
    s.on("error", () => resolve(false));
  });
}

// A server left running by the previous version (e.g. during an update) would block the port: stop it first.
function stopLeftoverServer() {
  if (process.platform !== "win32") return Promise.resolve();
  return new Promise((resolve) => execFile("taskkill", ["/IM", "easybooks-server.exe", "/F"], { windowsHide: true }, () => setTimeout(resolve, 1500)));
}

function waitFor(url, server, ms = 120000) {
  const until = Date.now() + ms;
  return new Promise((resolve, reject) => {
    const tick = () => http.get(url, (r) => (r.statusCode < 500 ? resolve() : retry())).on("error", retry);
    const retry = () => {
      if (server.exited) return reject(new Error("EASYTALLY BOOKS server stopped while starting"));
      return Date.now() > until ? reject(new Error("EASYTALLY BOOKS server did not start")) : setTimeout(tick, 500);
    };
    tick();
  });
}

async function boot() {
  const dataDir = path.join(app.getPath("userData"), "data");
  const dbDir = path.join(dataDir, "db");
  fs.mkdirSync(dbDir, { recursive: true });

  const dbLog = logFile(dataDir, "database.log");
  const srvLog = logFile(dataDir, "server.log");
  // a database still running from before (same data folder) is reused instead of starting a second copy on the same files
  if (!(await portBusy(DB_PORT))) start(res("mongodb", "mongod.exe"), ["--dbpath", dbDir, "--port", String(DB_PORT), "--bind_ip", "127.0.0.1"], {}, dbLog);
  if (await portBusy(API_PORT)) await stopLeftoverServer();
  const server = start(res("server", "easybooks-server.exe"), [], {
    MONGO_URL: `mongodb://127.0.0.1:${DB_PORT}`, DB_NAME: "easybooks", JWT_SECRET: secret(dataDir),
    LICENCE_PUBLIC_KEY, EB_DATA_DIR: dataDir, FRONTEND_DIR: res("frontend"), EB_PORT: String(API_PORT), OFFLINE_MODE: "1",
  }, srvLog);

  const win = new BrowserWindow({ width: 1400, height: 900, title: "EASYTALLY BOOKS", icon: path.join(__dirname, "icon.ico"), autoHideMenuBar: true, show: false });
  allowSerial(win);
  win.loadURL(`data:text/html,<body style="font-family:Segoe UI;display:flex;align-items:center;justify-content:center;height:100vh">Starting EASYTALLY BOOKS...</body>`);
  win.show();
  try {
    await waitFor(`http://127.0.0.1:${API_PORT}/api/health`, server);
    win.loadURL(`http://127.0.0.1:${API_PORT}/`);
  } catch (e) {
    const logs = path.join(dataDir, "logs");
    const i = dialog.showMessageBoxSync(win, {
      type: "error", title: "EASYTALLY BOOKS", buttons: ["Open log folder", "Close"], defaultId: 0, cancelId: 1,
      message: `${e.message}.`,
      detail: `Your books are safe in:\n${dataDir}\n\nThe error details are saved in:\n${srvLog.f}\n${path.join(logs, "server-startup.log")}\n\nPlease send these files to support@hannusoft.com, or restart your computer and try again.`,
    });
    if (i === 0) await shell.openPath(logs);
    app.quit();
  }
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("http") && !url.startsWith(`http://127.0.0.1:${API_PORT}`)) { shell.openExternal(url); return { action: "deny" }; }
    if (url.startsWith(`http://127.0.0.1:${API_PORT}`)) { win.loadURL(url); return { action: "deny" }; }
    return { action: "allow" };
  });
}

const firstInstance = app.requestSingleInstanceLock();
if (!firstInstance) app.quit();
app.on("second-instance", () => {
  const w = BrowserWindow.getAllWindows()[0];
  if (w) { if (w.isMinimized()) w.restore(); w.focus(); }
});
// Round 41: direct serial access for receipt printer / cash drawer and weighing scale (Web Serial inside the desktop app)
function allowSerial(win) {
  const ses = win.webContents.session;
  ses.setPermissionCheckHandler((wc, permission) => permission === "serial" || permission === "clipboard-sanitized-write");
  ses.setDevicePermissionHandler((d) => d.deviceType === "serial");
  ses.on("select-serial-port", (event, ports, wc, callback) => {
    event.preventDefault();
    if (!ports.length) { dialog.showMessageBoxSync(win, { type: "info", message: "No serial / USB-serial device found. Connect the printer or scale and try again." }); return callback(""); }
    const names = ports.map((p) => `${p.displayName || p.portName || "Port"} (${p.portName || p.portId})`);
    const i = dialog.showMessageBoxSync(win, { type: "question", message: "Choose the device", buttons: [...names, "Cancel"], cancelId: names.length });
    callback(i < ports.length ? ports[i].portId : "");
  });
}

// only the first copy starts the server: a second double-click must never stop the running one
if (firstInstance) app.whenReady().then(boot);
app.on("window-all-closed", () => app.quit());
app.on("before-quit", () => procs.forEach((p) => { try { p.kill(); } catch (e) { /* already stopped */ } }));
