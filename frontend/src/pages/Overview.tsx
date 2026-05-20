import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getOverview, startDetectRun, type DistrictLatestScanSummary, type OverviewResponse } from "../api";
import { humanizeSnake } from "../format";

const CARD_ACCENTS = ["card-accent-a", "card-accent-b", "card-accent-c"] as const;

function typeSummary(d: DistrictLatestScanSummary) {
  const parts = Object.entries(d.by_change_type)
    .filter(([, n]) => n > 0)
    .map(([k, n]) => `${humanizeSnake(k)}: ${n}`);
  return parts.length ? parts.join(" · ") : "—";
}

function statusSummary(d: DistrictLatestScanSummary) {
  const parts = Object.entries(d.by_status)
    .filter(([, n]) => n > 0)
    .map(([k, n]) => `${humanizeSnake(k)}: ${n}`);
  return parts.length ? parts.join(" · ") : "—";
}

export function OverviewPage() {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [scanningId, setScanningId] = useState<string | null>(null);

  const refresh = useCallback(() => {
    return getOverview()
      .then(setData)
      .catch((e: Error) => {
        setErr(e.message);
      });
  }, []);

  useEffect(() => {
    let cancelled = false;
    getOverview()
      .then((o) => {
        if (!cancelled) setData(o);
      })
      .catch((e: Error) => {
        if (!cancelled) setErr(e.message);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const runScan = async (districtId: string) => {
    setBanner(null);
    setScanningId(districtId);
    try {
      const res = await startDetectRun({ district_id: districtId });
      const stats = res.stats as Record<string, unknown> | undefined;
      const statsBits =
        stats && typeof stats === "object"
          ? Object.entries(stats)
              .map(([k, v]) => `${humanizeSnake(k)}: ${String(v)}`)
              .join(" · ")
          : "";
      setBanner({
        kind: "ok",
        text: `Scan finished for this district. Run ${res.run_id.slice(0, 8)}…${statsBits ? ` · ${statsBits}` : ""}`,
      });
      await refresh();
    } catch (e) {
      setBanner({ kind: "err", text: (e as Error).message });
    } finally {
      setScanningId(null);
    }
  };

  if (err) {
    return (
      <div>
        <h1 className="page-title">Command overview</h1>
        <p className="error">Could not load overview: {err}</p>
        <p className="muted">Start the API (uvicorn) and ensure migrations are applied.</p>
      </div>
    );
  }

  if (!data) {
    return (
      <div>
        <h1 className="page-title">Command overview</h1>
        <p className="muted">Loading…</p>
      </div>
    );
  }

  return (
    <div>
      <h1 className="page-title">Command overview</h1>
      <p className="page-sub">
        Latest <strong>completed</strong> detection run per district, with change counts from{" "}
        <code>change_log</code> for that run. Run a fresh vector scan when you are ready to recompute footprints.
      </p>

      {banner?.kind === "ok" && <div className="success-banner">{banner.text}</div>}
      {banner?.kind === "err" && <p className="error">{banner.text}</p>}

      <div className="grid-cards">
        {data.districts.map((d, i) => (
          <div className={`card ${CARD_ACCENTS[i % CARD_ACCENTS.length]}`} key={d.district_id}>
            <h3>{d.district_name}</h3>
            <div className="meta">
              {d.run_id ? (
                <>
                  Last run <code>{d.run_id.slice(0, 8)}…</code>
                  {d.model_version ? ` · ${d.model_version}` : ""}
                  <br />
                  <span className="muted">{d.run_completed_at ?? d.run_created_at}</span>
                </>
              ) : (
                <>No completed runs yet for this district.</>
              )}
            </div>
            <div className="detail-kv">
              <strong>{d.changes_total}</strong> changes in latest run
            </div>
            <div className="pills">
              <span className="pill">{typeSummary(d)}</span>
            </div>
            <div className="detail-kv" style={{ marginTop: "0.65rem", fontSize: "0.88rem" }}>
              Review queue: {statusSummary(d)}
            </div>
            <div className="card-actions">
              <button
                type="button"
                className="primary"
                disabled={scanningId === d.district_id}
                onClick={() => void runScan(d.district_id)}
              >
                {scanningId === d.district_id ? "Running scan…" : "Run vector scan"}
              </button>
              <Link className="link-pill" to={`/reviews?district_id=${encodeURIComponent(d.district_id)}`}>
                Open reviews
              </Link>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
