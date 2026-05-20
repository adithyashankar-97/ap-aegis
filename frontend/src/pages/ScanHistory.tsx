import { useCallback, useEffect, useState } from "react";
import { listDistricts, listRunsHistory, startDetectRun, type DetectionRun, type District } from "../api";
import { humanizeSnake } from "../format";

function runStatusClass(status: string) {
  const s = status.toLowerCase();
  if (s === "completed") return "completed";
  if (s === "running") return "running";
  return "failed";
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
      setBanner({ kind: "ok", text: "Scan completed. Refreshing history…" });
      await loadRuns();
      setBanner({ kind: "ok", text: "Scan completed." });
    } catch (e) {
      setBanner({ kind: "err", text: (e as Error).message });
    } finally {
      setScanning(false);
    }
  };

  return (
    <div>
      <h1 className="page-title">Scan history</h1>
      <p className="page-sub">
        Detection runs, newest first. Filter by district or start a new vector scan for the selected district.
      </p>

      <div className="filters" style={{ marginBottom: "1rem" }}>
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
          Refresh table
        </button>
      </div>

      {banner?.kind === "ok" && <div className="success-banner">{banner.text}</div>}
      {banner?.kind === "err" && <p className="error">{banner.text}</p>}
      {err && <p className="error">{err}</p>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Created</th>
              <th>Status</th>
              <th>District</th>
              <th>Model</th>
              <th>Stats</th>
              <th>Run ID</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((run) => {
              const d = districts.find((x) => x.id === run.district_id);
              return (
                <tr key={run.id}>
                  <td>{new Date(run.created_at).toLocaleString()}</td>
                  <td>
                    <span className={`run-status ${runStatusClass(run.status)}`}>{humanizeSnake(run.status)}</span>
                  </td>
                  <td>{d?.district_name ?? run.district_id.slice(0, 8)}</td>
                  <td>{run.model_version ?? "—"}</td>
                  <td>
                    <code style={{ fontSize: "0.78rem" }}>{run.stats ? JSON.stringify(run.stats) : "—"}</code>
                  </td>
                  <td>
                    <code style={{ fontSize: "0.78rem" }}>{run.id}</code>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!runs.length && !err && (
          <p className="muted" style={{ padding: "1.25rem" }}>
            No runs match this filter. Choose a district and run a vector scan from this page or from the overview.
          </p>
        )}
      </div>
    </div>
  );
}
