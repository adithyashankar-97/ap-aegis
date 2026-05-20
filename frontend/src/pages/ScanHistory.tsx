import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { listDistricts, listRunsHistory, startDetectRun, type DetectionRun, type District } from "../api";
import { Sparkline } from "../components/aegis/widgets";
import { humanizeSnake } from "../format";

function runStatusClass(status: string) {
  const s = status.toLowerCase();
  if (s === "completed") return "completed";
  if (s === "running") return "running";
  return "failed";
}

function sparkFromEnd(n: number, steps = 7): number[] {
  const v = Math.max(1, Math.floor(n));
  const base = Math.max(1, Math.floor(v * 0.4));
  const out: number[] = [];
  for (let i = 0; i < steps - 1; i++) {
    const t = i / (steps - 2);
    out.push(Math.round(base + (v - base) * t * 0.9));
  }
  out.push(v);
  return out;
}

export function ScanHistoryPage() {
  const [districts, setDistricts] = useState<District[]>([]);
  const [districtId, setDistrictId] = useState("");
  const [runs, setRuns] = useState<DetectionRun[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [scanning, setScanning] = useState(false);

  const loadRuns = useCallback(() => {
    setErr(null);
    return listRunsHistory({ district_id: districtId || undefined, limit: 150 })
      .then(setRuns)
      .catch((e: Error) => setErr(e.message));
  }, [districtId]);

  useEffect(() => {
    listDistricts().then(setDistricts).catch((e: Error) => setErr(e.message));
  }, []);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);

  const onRunScan = async () => {
    if (!districtId) return;
    setBanner(null);
    setScanning(true);
    try {
      await startDetectRun({ district_id: districtId });
      setBanner({ kind: "ok", text: "Scan completed." });
      await loadRuns();
    } catch (e) {
      setBanner({ kind: "err", text: (e as Error).message });
    } finally {
      setScanning(false);
    }
  };

  const statFromRun = (run: DetectionRun, key: string): number => {
    const st = run.stats;
    if (!st || typeof st !== "object") return 0;
    const v = st[key];
    return typeof v === "number" ? v : 0;
  };

  return (
    <div className="aegis-page">
      <div className="aegis-page-head" style={{ marginBottom: "24px" }}>
        <h1>Scan history</h1>
        <p>Detection runs newest first · open reviews for a district to triage change events from that ULB.</p>
      </div>

      <div className="aegis-toolbar">
        <label>
          District
          <select value={districtId} onChange={(e) => setDistrictId(e.target.value)} style={{ minWidth: "14rem" }}>
            <option value="">All districts</option>
            {districts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.district_name}
              </option>
            ))}
          </select>
        </label>
        <button type="button" className="secondary" disabled={!districtId || scanning} onClick={() => void onRunScan()}>
          {scanning ? "Running scan…" : "Run vector scan"}
        </button>
        <button type="button" className="primary" onClick={() => void loadRuns()} disabled={scanning}>
          Refresh
        </button>
      </div>

      {banner?.kind === "ok" && <div className="success-banner">{banner.text}</div>}
      {banner?.kind === "err" && <p className="error">{banner.text}</p>}
      {err && <p className="error">{err}</p>}

      <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
        {runs.map((run) => {
          const d = districts.find((x) => x.id === run.district_id);
          const changes = statFromRun(run, "changes_written");
          const byType = run.stats && typeof run.stats === "object" ? (run.stats as Record<string, unknown>).by_type : null;
          const expansion =
            byType && typeof byType === "object" ? Number((byType as Record<string, unknown>).expansion ?? 0) : 0;
          const demolition =
            byType && typeof byType === "object" ? Number((byType as Record<string, unknown>).demolition ?? 0) : 0;
          const newCon =
            byType && typeof byType === "object" ? Number((byType as Record<string, unknown>).new_construction ?? 0) : 0;
          const spark = sparkFromEnd(changes || 1);
          return (
            <div key={run.id} className="aegis-scan-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "16px", gap: "12px", flexWrap: "wrap" }}>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "4px", flexWrap: "wrap" }}>
                    <span style={{ fontFamily: "DM Mono, ui-monospace, monospace", fontSize: "14px", color: "#60a5fa" }}>
                      {run.id.slice(0, 8)}…
                    </span>
                    <span className={`run-status ${runStatusClass(run.status)}`}>{humanizeSnake(run.status)}</span>
                  </div>
                  <div style={{ fontSize: "16px", fontWeight: 600 }}>{d?.district_name ?? run.district_id.slice(0, 8)}</div>
                  <div style={{ fontSize: "12px", color: "#64748b", marginTop: "2px" }}>
                    {new Date(run.created_at).toLocaleString()}
                    {run.model_version ? ` · ${run.model_version}` : ""}
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
                  <div style={{ textAlign: "right" }}>
                    <div style={{ fontSize: "11px", color: "#64748b" }}>
                      Changes written{" "}
                      <span style={{ color: "#f59e0b", fontFamily: "DM Mono, ui-monospace, monospace", fontWeight: 700 }}>{changes || "—"}</span>
                    </div>
                  </div>
                  <Sparkline data={spark} color="#3b82f6" />
                  <Link
                    to={`/reviews?district_id=${encodeURIComponent(run.district_id)}`}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "6px",
                      fontSize: "12px",
                      color: "#60a5fa",
                      background: "rgba(59,130,246,0.1)",
                      padding: "8px 14px",
                      borderRadius: "8px",
                      border: "1px solid rgba(59,130,246,0.25)",
                      fontWeight: 600,
                      textDecoration: "none",
                    }}
                  >
                    Open reviews →
                  </Link>
                </div>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(120px, 1fr))", gap: "10px" }}>
                {[
                  { label: "New construction", val: newCon, color: "#3b82f6" },
                  { label: "Expansion", val: expansion, color: "#8b5cf6" },
                  { label: "Demolition", val: demolition, color: "#6b7280" },
                ].map((m) => (
                  <div key={m.label} style={{ background: "rgba(255,255,255,0.02)", borderRadius: "8px", padding: "10px" }}>
                    <div style={{ fontSize: "9px", color: "#64748b", marginBottom: "5px", letterSpacing: "0.04em", textTransform: "uppercase" }}>
                      {m.label}
                    </div>
                    <div style={{ fontSize: "18px", fontWeight: 700, color: m.color, fontFamily: "DM Mono, ui-monospace, monospace" }}>{m.val}</div>
                  </div>
                ))}
              </div>
              {run.stats && (
                <div style={{ marginTop: "12px", fontSize: "11px", color: "#475569" }}>
                  <code style={{ fontSize: "10px", color: "#64748b" }}>{JSON.stringify(run.stats)}</code>
                </div>
              )}
            </div>
          );
        })}
        {!runs.length && !err && (
          <div className="aegis-panel" style={{ color: "#64748b", fontSize: "13px" }}>
            No runs match this filter. Choose a district and run a vector scan from here or from the overview.
          </div>
        )}
      </div>
    </div>
  );
}
