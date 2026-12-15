import { callable, definePlugin, useQuickAccessVisible } from "@decky/api";
import { PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useState } from "react";
import { name } from "../plugin.json";

type Status = { enabled: boolean; running: boolean; error: string | null };

const getStatus = callable<[], Status>("get_status");
const setEnabled = callable<[enabled: boolean], Status>("set_enabled");
const restore = callable("restore");

// Older Decky API versions only mount the panel when it is open.
const usePanelVisible = useQuickAccessVisible ?? (() => true);

function Content() {
  const visible = usePanelVisible();
  const [status, setStatus] = useState<Status>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!visible || busy) return;
    let cancelled = false;
    let timer: number;
    async function refresh() {
      try {
        const next = await getStatus();
        if (!cancelled) {
          setStatus(next);
          setFailed(false);
        }
      } catch {
        if (!cancelled) setFailed(true);
      }
      if (!cancelled) timer = window.setTimeout(refresh, 5000);
    }
    void refresh();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [visible, busy]);

  async function toggle(enabled: boolean) {
    setBusy(true);
    try {
      setStatus(await setEnabled(enabled));
      setFailed(false);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  const checked = Boolean(status?.enabled || status?.running);
  function description() {
    if (busy) return checked ? "Stopping…" : "Starting…";
    if (failed) return "Cannot reach the plugin. Retrying…";
    if (!status) return "Checking Syncthing…";
    if (status.error) return status.error;
    if (status.running) return "Running with your Syncthing Tray settings.";
    if (status.enabled) return "Stopped unexpectedly. Switch off and on to retry.";
    return "Off. Your Desktop Mode settings stay the same.";
  }

  return (
    <PanelSection>
      <PanelSectionRow>
        <ToggleField
          label="Run in Game Mode"
          description={description()}
          checked={checked}
          disabled={!status || busy || failed}
          onChange={toggle}
        />
      </PanelSectionRow>
    </PanelSection>
  );
}

export default definePlugin(() => {
  void restore().catch((error) => console.error("Syncthing restore failed", error));
  return {
    name,
    titleView: <>{name}</>,
    icon: (
      <svg viewBox="0 0 24 24" width="1em" height="1em" fill="none"
        stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M3 10a9 9 0 0 1 16-3l2 3m0-6v6h-6" />
        <path d="M21 14a9 9 0 0 1-16 3l-2-3m0 6v-6h6" />
      </svg>
    ),
    content: <Content />,
  };
});
