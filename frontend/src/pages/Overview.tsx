import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  getOverview,
  listChanges,
  startDetectRun,
  type ChangeListItem,
  type DistrictLatestScanSummary,
  type OverviewResponse,
} from "../api";
import { Sparkline } from "../components/aegis/widgets";
import { humanizeSnake } from "../format";

function sparkFromEnd(n: number, steps = 7): number[] {
  const base = Math.max(1, Math.floor(n * 0.35));
  const out: number[] = [];
  for (let i = 0; i < steps - 1; i++) {
    const t = i / (steps - 2);
    out.push(Math.round(base + (n - base) * t * 0.92));
  }
  out.push(n);
  return out;
}

function pickLatestDistrict(rows: DistrictLatestScanSummary[]): DistrictLatestScanSummary | null {
  const withRun = rows.filter((d) => d.run_completed_at || d.run_created_at);
  if (!withRun.length) return rows[0] ?? null;
  return [...withRun].sort((a, b) => {
    const ta = new Date(a.run_completed_at ?? a.run_created_at ?? 0).getTime();
    const tb = new Date(b.run_completed_at ?? b.run_created_at ?? 0).getTime();
    return tb - ta;
  })[0]!;
}

function bucketConfidence(items: ChangeListItem[]) {
  let high = 0;
  let med = 0;
  let low = 0;
  for (const c of items) {
    const v = c.confidence_score;
    if (v == null || !Number.isFinite(v)) continue;
    if (v >= 0.9) high++;
    else if (v >= 0.65) med++;
    else low++;
  }
  const total = high + med + low;
  return { high, med, low, total };
}

function typePriorityCount(d: DistrictLatestScanSummary): number {
  const t = d.by_change_type;
  return (t.new_construction ?? 0) + (t.demolition ?? 0) + (t.encroachment ?? 0);
}

export function OverviewPage() {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [sampleChanges, setSampleChanges] = useState<ChangeListItem[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [scanningId, setScanningId] = useState<string | null>(null);

  const refresh = useCallback(() => {
    setErr(null);
    return Promise.all([getOverview(), listChanges({ limit: 250, offset: 0 })])
      .then(([o, list]) => {
        setData(o);
        setSampleChanges(list.items);
      })
      .catch((e: Error) => {
        setErr(e.message);
      });
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const agg = useMemo(() => {
    if (!data) return null;
    const districts = data.districts;
    const changesDetected = districts.reduce((s, d) => s + d.changes_total, 0);
    const pendingReviews = districts.reduce((s, d) => s + (d.by_status.pending_review ?? 0), 0);
    const autoApproved = districts.reduce((s, d) => s + (d.by_status.auto_approved ?? 0), 0);
    const encroachments = districts.reduce((s, d) => s + (d.by_change_type.encroachment ?? 0), 0);
    const priorityChanges = districts.reduce((s, d) => s + typePriorityCount(d), 0);
    const districtsWithRun = districts.filter((d) => d.run_id).length;
    return {
      changesDetected,
      pendingReviews,
      autoApproved,
      encroachments,
      priorityChanges,
      districtsWithRun,
      ulbCount: districts.length,
    };
  }, [data]);

  const latest = useMemo(() => (data ? pickLatestDistrict(data.districts) : null), [data]);

  const conf = useMemo(() => bucketConfidence(sampleChanges), [sampleChanges]);

  const confBar = useMemo(() => {
    const t = conf.total || agg?.changesDetected || 1;
    const high = conf.total ? conf.high : Math.round(t * 0.55);
    const med = conf.total ? conf.med : Math.round(t * 0.35);
    const low = conf.total ? conf.low : Math.max(0, t - high - med);
    const sum = high + med + low || 1;
    return { high, med, low, sum };
  }, [conf, agg]);

  const typeBoxes = useMemo(() => {
    if (!latest) return [];
    const t = latest.by_change_type;
    const order = ["new_construction", "expansion", "encroachment", "demolition"] as const;
    const colors: Record<string, string> = {
      new_construction: "#3b82f6",
      expansion: "#8b5cf6",
      encroachment: "#ef4444",
      demolition: "#6b7280",
    };
    return order.map((k) => ({
      key: k,
      label: humanizeSnake(k),
      count: t[k] ?? 0,
      color: colors[k] ?? "#64748b",
    }));
  }, [latest]);

  const alerts = useMemo(() => {
    return sampleChanges.slice(0, 6).map((c, i) => ({
      id: c.log_id + i,
      msg: `${humanizeSnake(c.change_type)} — ${c.district_name}`,
      time: new Date(c.record_update_date).toLocaleString(),
      sev: c.change_type.toLowerCase().includes("encroach")
        ? ("critical" as const)
        : c.change_type === "new_construction" || c.change_type === "demolition"
          ? ("high" as const)
          : ("info" as const),
    }));
  }, [sampleChanges]);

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
        text: `Scan finished. Run ${res.run_id.slice(0, 8)}…${statsBits ? ` · ${statsBits}` : ""}`,
      });
      await refresh();
    } catch (e) {
      setBanner({ kind: "err", text: (e as Error).message });
    } finally {
      setScanningId(null);
    }
  };

  if (err && !data) {
    return (
      <div className="aegis-page">
        <div className="aegis-page-head">
          <h1>Command overview</h1>
          <p>Could not load overview — {err}</p>
        </div>
        <p className="muted">Start the API (uvicorn) and ensure migrations are applied.</p>
      </div>
    );
  }

  if (!data || !agg) {
    return (
      <div className="aegis-page">
        <div className="aegis-page-head">
          <h1>Command overview</h1>
          <p>Loading dashboard…</p>
        </div>
      </div>
    );
  }

  const metrics = [
    {
      label: "Changes detected",
      value: String(agg.changesDetected),
      sub: "Across latest completed runs",
      color: "#3b82f6",
      spark: sparkFromEnd(Math.max(1, agg.changesDetected)),
    },
    {
      label: "Pending reviews",
      value: String(agg.pendingReviews),
      sub: "Awaiting officer decision",
      color: "#f59e0b",
      spark: sparkFromEnd(Math.max(1, agg.pendingReviews)),
    },
    {
      label: "Encroachments",
      value: String(agg.encroachments),
      sub: agg.encroachments ? "Flagged in vector summary" : "None in current summaries",
      color: "#ef4444",
      spark: sparkFromEnd(Math.max(1, agg.encroachments || agg.priorityChanges || 1)),
    },
    {
      label: "Auto-approved",
      value: String(agg.autoApproved),
      sub: "High-confidence queue",
      color: "#22c55e",
      spark: sparkFromEnd(Math.max(1, agg.autoApproved)),
    },
    {
      label: "ULBs with scan",
      value: String(agg.districtsWithRun),
      sub: `of ${agg.ulbCount} configured districts`,
      color: "#0ea5e9",
      spark: sparkFromEnd(Math.max(1, agg.districtsWithRun * 40)),
    },
    {
      label: "Priority footprint events",
      value: String(agg.priorityChanges),
      sub: "New build + demolition + encroachment",
      color: "#a78bfa",
      spark: sparkFromEnd(Math.max(1, agg.priorityChanges)),
    },
  ];

  const latestWhen = latest?.run_completed_at ?? latest?.run_created_at;
  const latestDateStr = latestWhen ? new Date(latestWhen).toLocaleString() : "—";

  return (
    <div className="aegis-page">
      <div className="aegis-page-head" style={{ marginBottom: "24px" }}>
        <h1>Command overview</h1>
        <p>
          {new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
          {latest ? ` · Latest activity: ${latest.district_name}` : ""}
        </p>
      </div>

      {banner?.kind === "ok" && <div className="success-banner">{banner.text}</div>}
      {banner?.kind === "err" && <p className="error">{banner.text}</p>}

      <div className="aegis-metric-grid">
        {metrics.map((s) => (
          <div key={s.label} className="aegis-metric-card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "8px" }}>
              <div style={{ minWidth: 0 }}>
                <div className="aegis-metric-label">{s.label}</div>
                <div className="aegis-metric-value" style={{ color: s.color }}>
                  {s.value}
                </div>
                <div className="aegis-metric-sub">{s.sub}</div>
              </div>
              <Sparkline data={s.spark} color={s.color} />
            </div>
          </div>
        ))}
      </div>

      <div className="aegis-two-col" style={{ marginBottom: "16px" }}>
        <div className="aegis-panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "18px" }}>
            <div>
              <div style={{ fontSize: "13px", fontWeight: 600, marginBottom: "2px" }}>
                Latest scan
                {latest?.run_id ? (
                  <>
                    {" "}
                    · <span style={{ fontFamily: "DM Mono, ui-monospace, monospace", color: "#60a5fa" }}>{latest.run_id.slice(0, 8)}…</span>
                  </>
                ) : null}
              </div>
              <div style={{ fontSize: "11px", color: "#64748b" }}>
                {latestDateStr}
                {latest ? ` · ${latest.district_name}` : ""}
                {latest?.model_version ? ` · ${latest.model_version}` : ""}
              </div>
            </div>
            <span className="aegis-status-pill ok">● Complete</span>
          </div>

          <div style={{ marginBottom: "16px" }}>
            <div style={{ fontSize: "11px", color: "#64748b", marginBottom: "8px", letterSpacing: "0.04em" }}>
              CONFIDENCE SAMPLE — {conf.total ? `${conf.total} events in sample` : "estimated from totals"}
            </div>
            <div style={{ height: "10px", borderRadius: "5px", overflow: "hidden", display: "flex" }}>
              <div style={{ width: `${(confBar.high / confBar.sum) * 100}%`, background: "#22c55e" }} />
              <div style={{ width: `${(confBar.med / confBar.sum) * 100}%`, background: "#f59e0b" }} />
              <div style={{ width: `${(confBar.low / confBar.sum) * 100}%`, background: "#ef4444" }} />
            </div>
            <div style={{ display: "flex", gap: "16px", marginTop: "8px", flexWrap: "wrap" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <div style={{ width: "8px", height: "8px", borderRadius: "2px", background: "#22c55e" }} />
                <span style={{ fontSize: "11px", color: "#94a3b8" }}>
                  High (≥90%): <strong style={{ color: "#e2e8f0" }}>{confBar.high}</strong>
                </span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <div style={{ width: "8px", height: "8px", borderRadius: "2px", background: "#f59e0b" }} />
                <span style={{ fontSize: "11px", color: "#94a3b8" }}>
                  Medium (65–90%): <strong style={{ color: "#e2e8f0" }}>{confBar.med}</strong>
                </span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <div style={{ width: "8px", height: "8px", borderRadius: "2px", background: "#ef4444" }} />
                <span style={{ fontSize: "11px", color: "#94a3b8" }}>
                  Low (&lt;65%): <strong style={{ color: "#e2e8f0" }}>{confBar.low}</strong>
                </span>
              </div>
            </div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: "10px", marginBottom: "14px" }}>
            {typeBoxes.map((t) => (
              <div
                key={t.key}
                style={{
                  background: "rgba(255,255,255,0.03)",
                  borderRadius: "8px",
                  padding: "12px",
                  border: `1px solid ${t.color}22`,
                }}
              >
                <div style={{ fontSize: "22px", fontWeight: 700, color: t.color }}>{t.count}</div>
                <div style={{ fontSize: "10px", color: "#64748b", marginTop: "4px" }}>{t.label}</div>
              </div>
            ))}
          </div>

          <div
            style={{
              padding: "12px",
              borderRadius: "8px",
              background: "rgba(255,255,255,0.02)",
              border: "1px solid rgba(255,255,255,0.05)",
              display: "grid",
              gridTemplateColumns: "repeat(3, 1fr)",
              gap: "12px",
            }}
          >
            <div>
              <div style={{ fontSize: "10px", color: "#64748b", letterSpacing: "0.04em" }}>Changes in run</div>
              <div style={{ fontSize: "12px", fontFamily: "DM Mono, ui-monospace, monospace", color: "#e2e8f0", marginTop: "2px" }}>
                {latest?.changes_total ?? "—"}
              </div>
            </div>
            <div>
              <div style={{ fontSize: "10px", color: "#64748b", letterSpacing: "0.04em" }}>Review mix</div>
              <div style={{ fontSize: "12px", color: "#94a3b8", marginTop: "2px", lineHeight: 1.45 }}>
                {latest
                  ? Object.entries(latest.by_status)
                      .filter(([, n]) => n > 0)
                      .map(([k, n]) => `${humanizeSnake(k)}: ${n}`)
                      .join(" · ") || "—"
                  : "—"}
              </div>
            </div>
            <div>
              <div style={{ fontSize: "10px", color: "#64748b", letterSpacing: "0.04em" }}>District code</div>
              <div style={{ fontSize: "12px", fontFamily: "DM Mono, ui-monospace, monospace", color: "#e2e8f0", marginTop: "2px" }}>
                {latest?.district_code ?? "—"}
              </div>
            </div>
          </div>
        </div>

        <div className="aegis-panel">
          <div style={{ fontSize: "13px", fontWeight: 600, marginBottom: "16px", display: "flex", justifyContent: "space-between" }}>
            Recent activity
            <span style={{ fontSize: "11px", color: "#64748b", fontWeight: 400 }}>From change log sample</span>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
            {alerts.length === 0 && <div style={{ fontSize: "12px", color: "#475569" }}>No rows in the sample yet.</div>}
            {alerts.map((a) => {
              const b =
                a.sev === "critical"
                  ? { bg: "#7f1d1d", fg: "#fca5a5", label: "CRITICAL" }
                  : a.sev === "high"
                    ? { bg: "#78350f", fg: "#fcd34d", label: "HIGH" }
                    : { bg: "#1e3a5f", fg: "#93c5fd", label: "INFO" };
              return (
                <div key={a.id} className="aegis-alert" style={{ background: `${b.bg}99`, borderColor: `${b.fg}22` }}>
                  <div style={{ display: "flex", gap: "8px", alignItems: "flex-start" }}>
                    <span
                      style={{
                        fontSize: "9px",
                        fontWeight: 700,
                        letterSpacing: "0.06em",
                        color: b.fg,
                        background: b.bg,
                        border: `1px solid ${b.fg}44`,
                        padding: "2px 5px",
                        borderRadius: "3px",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {b.label}
                    </span>
                    <span style={{ fontSize: "12px", color: "#cbd5e1", lineHeight: 1.4 }}>{a.msg}</span>
                  </div>
                  <div style={{ fontSize: "10px", color: "#475569", marginTop: "6px" }}>{a.time}</div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="aegis-panel" style={{ marginBottom: "16px" }}>
        <div style={{ fontSize: "13px", fontWeight: 600, marginBottom: "16px" }}>Districts · latest completed run</div>
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12px" }}>
            <thead>
              <tr style={{ borderBottom: "1px solid rgba(255,255,255,0.06)" }}>
                {["District", "Run", "Completed", "Changes", "Change types", "Actions"].map((h) => (
                  <th
                    key={h}
                    style={{
                      textAlign: "left",
                      padding: "0 12px 10px 0",
                      color: "#64748b",
                      fontWeight: 500,
                      letterSpacing: "0.04em",
                      fontSize: "10px",
                      textTransform: "uppercase",
                    }}
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.districts.map((d) => (
                <tr key={d.district_id} className="aegis-scan-row" style={{ borderBottom: "1px solid rgba(255,255,255,0.04)" }}>
                  <td style={{ padding: "11px 12px 11px 0", fontWeight: 600 }}>{d.district_name}</td>
                  <td style={{ padding: "11px 12px 11px 0", fontFamily: "DM Mono, ui-monospace, monospace", color: "#60a5fa" }}>
                    {d.run_id ? `${d.run_id.slice(0, 8)}…` : "—"}
                  </td>
                  <td style={{ padding: "11px 12px 11px 0", color: "#94a3b8" }}>
                    {d.run_completed_at ? new Date(d.run_completed_at).toLocaleString() : "—"}
                  </td>
                  <td style={{ padding: "11px 12px 11px 0", fontFamily: "DM Mono, ui-monospace, monospace", color: "#f59e0b" }}>{d.changes_total}</td>
                  <td style={{ padding: "11px 12px 11px 0", color: "#94a3b8", fontSize: "11px", maxWidth: "280px" }}>
                    {Object.entries(d.by_change_type)
                      .filter(([, n]) => n > 0)
                      .map(([k, n]) => `${humanizeSnake(k)} ${n}`)
                      .join(" · ") || "—"}
                  </td>
                  <td style={{ padding: "11px 0", whiteSpace: "nowrap" }}>
                    <button
                      type="button"
                      className="secondary"
                      style={{ marginRight: "8px", padding: "6px 12px", fontSize: "12px" }}
                      disabled={scanningId === d.district_id}
                      onClick={() => void runScan(d.district_id)}
                    >
                      {scanningId === d.district_id ? "Scanning…" : "Run scan"}
                    </button>
                    <Link className="link-pill" style={{ fontSize: "12px", padding: "6px 12px" }} to={`/reviews?district_id=${encodeURIComponent(d.district_id)}`}>
                      Reviews
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
