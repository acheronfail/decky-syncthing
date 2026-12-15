import { ButtonItem, PanelSectionRow } from "@decky/ui";

type Progress = {
  name: string;
  state: string;
  items?: number;
  bytes?: number;
  total?: number;
};

type LastFile = { file: string; at: string; deleted: boolean };
export type Snapshot = {
  sampleTime: number;
  received: number;
  sent: number;
  folders: (Progress & { last?: LastFile; errors?: number })[];
  devices: (Progress & { connected: boolean })[];
};

type Rates = { down: number; up: number };

export function transferRates(prev: Snapshot | undefined, next: Snapshot | undefined) {
  if (!prev || !next) return;
  const elapsed = next.sampleTime - prev.sampleTime;
  if (elapsed <= 0 || elapsed > 15 || next.received < prev.received || next.sent < prev.sent) return;
  return {
    down: (next.received - prev.received) / elapsed,
    up: (next.sent - prev.sent) / elapsed,
  };
}

function size(bytes: number) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let unit = 0;
  while (bytes >= 1000 && unit < units.length - 1) {
    bytes /= 1000;
    unit++;
  }
  return `${Number(bytes.toFixed(bytes < 10 && unit ? 1 : 0))} ${units[unit]}`;
}

const green = "#85dbaa";
const blue = "#72c7ff";
const amber = "#ffcc80";
const red = "#ff9696";
const muted = "#b8c5d1";

const labels: Record<string, string> = {
  current: "Up to date",
  offline: "Offline",
  paused: "Paused",
  error: "Sync error",
  changed: "Local changes",
  pending: "Pending",
  syncing: "Syncing",
  scanning: "Scanning",
  "scan-waiting": "Scan queued",
  "sync-waiting": "Sync queued",
  "sync-preparing": "Preparing",
  "clean-waiting": "Cleanup queued",
  cleaning: "Cleaning",
  notSharing: "Not sharing",
  unshared: "No shares",
};

function color(state: string) {
  if (state === "error") return red;
  if (state === "current") return green;
  if (["offline", "paused", "changed", "notSharing", "unshared"].includes(state)) return amber;
  return blue;
}

function summary({ folders, devices }: Snapshot) {
  const all = [...folders, ...devices];
  const has = (state: string) => all.some(row => row.state === state);
  if (has("error")) return ["Folder error", red];
  if (!folders.length) return ["No folders configured", amber];
  if (!devices.length) return ["No paired devices", amber];
  if (has("offline")) return [devices.length === 1 ? "Device offline" : "Device disconnected", amber];
  if (has("paused")) return ["Sync paused", amber];
  if (has("notSharing") || has("unshared")) return ["Check folder sharing", amber];
  if (has("changed")) return ["Local changes", amber];
  if (has("scanning") || has("scan-waiting")) return ["Scanning folders", blue];
  if (has("syncing")) return ["Syncing", blue];
  if (folders.some(f => f.state === "pending")) return ["Changes pending", blue];
  if (devices.some(d => d.state === "pending")) return ["Waiting for device", blue];
  if (all.every(row => row.state === "current")) return ["Up to date", green];
  return ["Checking sync", blue];
}

const paths = {
  folder: "M3 6a1 1 0 0 1 1-1h6l2 2h8a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z M3 10h18",
  device: "M3 4h18v13H3z M12 17v3 M8 20h8",
  down: "M12 3v17m-7-7 7 7 7-7",
  up: "M12 21V4m-7 7 7-7 7 7",
};

function Icon({ kind }: { kind: keyof typeof paths }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={paths[kind]} />
    </svg>
  );
}

function Row({ row, device = false }: { row: Progress & { errors?: number }; device?: boolean }) {
  const remaining = row.bytes ?? 0;
  const items = row.items ?? 0;
  const pending = remaining > 0 || items > 0;
  const percent = remaining > 0 && row.total
    ? Math.max(0, Math.min(99, Math.floor(100 * (row.total - remaining) / row.total)))
    : null;
  const label = row.errors ? `${row.errors} sync error${row.errors > 1 ? "s" : ""}` : labels[row.state] ?? "Checking";
  return (
    <div style={{ marginTop: 4 }}>
      <div style={{ display: "flex", gap: 7, alignItems: "center" }}>
        <Icon kind={device ? "device" : "folder"} />
        <span style={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{row.name}</span>
        <span style={{ color: color(row.state), fontSize: 13 }}>
          {label}{percent !== null ? ` · ${percent}%` : ""}
        </span>
      </div>
      {pending && (
        <div style={{ margin: "5px 0 0 23px", color: muted, fontSize: 12 }}>
          {percent !== null && (
            <div style={{ height: 4, background: "#ffffff26", marginBottom: 4, borderRadius: 3 }}>
              <div style={{ width: `${percent}%`, background: blue, height: "100%", borderRadius: 3 }} />
            </div>
          )}
          {[items ? `${items} item${items === 1 ? "" : "s"}` : "", remaining ? size(remaining) : ""]
            .filter(Boolean).join(" · ")} left
        </div>
      )}
    </div>
  );
}

const heading = { fontSize: 11, fontWeight: 600, color: muted, letterSpacing: 1.1, marginTop: 10 };

function lastTime(at: string) {
  const date = new Date(at);
  const today = date.toDateString() === new Date().toDateString();
  return date.toLocaleString(undefined, {
    ...(today ? {} : { day: "numeric", month: "short" }),
    hour: "numeric", minute: "2-digit",
  });
}

export function SyncPanel({ sync, rates, onScan, scanning, feedback }: {
  sync: Snapshot;
  rates?: Rates;
  onScan: () => void;
  scanning: boolean;
  feedback?: string | null;
}) {
  const [title, tint] = summary(sync);
  const connected = sync.devices.filter(d => d.connected).length;
  const last = sync.folders.map(f => f.last).filter((item): item is LastFile => !!item)
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at))[0];

  return (
    <>
      <PanelSectionRow>
        <div style={{ fontSize: 14, lineHeight: 1.3, padding: "6px 0", width: "100%" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ width: 9, height: 9, background: tint, borderRadius: "50%" }} />
            <strong style={{ fontSize: 17 }}>{title}</strong>
          </div>
          <div style={{ fontSize: 13, color: muted, margin: "1px 0 7px 17px" }}>
            {connected} of {sync.devices.length} device{sync.devices.length === 1 ? "" : "s"} connected
          </div>
          <div style={{ display: "flex", padding: "6px 0", background: "#0003", borderRadius: 4 }}>
            {(["down", "up"] as const).map(dir => (
              <div key={dir} aria-label={dir === "down" ? "Download" : "Upload"}
                style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center",
                  gap: 5, borderLeft: dir === "up" ? "1px solid #ffffff24" : undefined }}>
                <span style={{ color: dir === "down" ? blue : green, display: "flex" }}><Icon kind={dir} /></span>
                {rates ? size(rates[dir]) + "/s" : "—"}
              </div>
            ))}
          </div>
          <div style={heading}>FOLDERS ON DECK</div>
          {sync.folders.map((f, i) => <Row key={i} row={f} />)}
          <div style={heading}>PAIRED DEVICES</div>
          {sync.devices.map((d, i) => <Row key={i} row={d} device />)}
          {last && (
            <>
              <div style={{ ...heading, display: "flex", justifyContent: "space-between" }}>
                {last.deleted ? "LAST DELETION" : "LAST RECEIVED"}
                <time dateTime={last.at} style={{ fontWeight: 400, letterSpacing: 0 }}>{lastTime(last.at)}</time>
              </div>
              <div style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{last.file}</div>
            </>
          )}
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={onScan} disabled={scanning || !sync.folders.length}
          description={feedback ?? undefined}>
          {scanning ? "Scanning…" : feedback === null ? "Scan complete" : "Rescan folders"}
        </ButtonItem>
      </PanelSectionRow>
    </>
  );
}
