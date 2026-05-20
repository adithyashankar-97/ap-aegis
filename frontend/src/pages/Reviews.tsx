import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  fetchChangeReviewVisuals,
  listChanges,
  listDistricts,
  patchChangeReview,
  startDetectRun,
  type ChangeListItem,
  type ChangeReviewVisuals,
  type District,
} from "../api";
import { AegisConfidenceBar, changeTypeAccent, sevBadge, sevFromChangeType } from "../components/aegis/widgets";
import { ReviewBeforeAfterMaps } from "../components/ReviewBeforeAfterMaps";
import { humanizeSnake } from "../format";

const STATUSES = ["", "pending_review", "human_approved", "human_rejected", "auto_approved"];

function statusClass(s: string) {
  if (s === "pending_review") return "pending";
  if (s === "human_approved") return "approved";
  if (s === "human_rejected") return "rejected";
  if (s === "auto_approved") return "auto";
  return "pending";
}

export function ReviewsPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [districts, setDistricts] = useState<District[]>([]);
  const [districtId, setDistrictId] = useState(() => searchParams.get("district_id") ?? "");
  const [status, setStatus] = useState("");
  const [method, setMethod] = useState("");
  const [minConf, setMinConf] = useState("");
  const [maxConf, setMaxConf] = useState("");
  const [items, setItems] = useState<ChangeListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState<ChangeListItem | null>(null);
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [visuals, setVisuals] = useState<ChangeReviewVisuals | null>(null);
  const [visualsErr, setVisualsErr] = useState<string | null>(null);
  const [scanMsg, setScanMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [scanning, setScanning] = useState(false);

  useEffect(() => {
    listDistricts()
      .then(setDistricts)
      .catch((e: Error) => setErr(e.message));
  }, []);

  useEffect(() => {
    setDistrictId(searchParams.get("district_id") ?? "");
  }, [searchParams]);

  const load = useCallback(async () => {
    setErr(null);
    setBusy(true);
    try {
      const minV = minConf === "" ? undefined : Number(minConf);
      const maxV = maxConf === "" ? undefined : Number(maxConf);
      const res = await listChanges({
        district_id: districtId || undefined,
        change_detection_status: status || undefined,
        image_source: method || undefined,
        min_confidence: minV,
        max_confidence: maxV,
        limit: 200,
        offset: 0,
      });
      setItems(res.items);
      setTotal(res.total);
      setSelected((cur) => {
        if (!cur) return res.items[0] ?? null;
        const still = res.items.find((i) => i.log_id === cur.log_id);
        return still ?? res.items[0] ?? null;
      });
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, [districtId, status, method, minConf, maxConf]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!selected) {
      setVisuals(null);
      setVisualsErr(null);
      return;
    }
    let cancelled = false;
    setVisualsErr(null);
    setVisuals(null);
    void fetchChangeReviewVisuals(selected.log_id)
      .then((v) => {
        if (!cancelled) setVisuals(v);
      })
      .catch((e: Error) => {
        if (!cancelled) setVisualsErr(e.message);
      });
    return () => {
      cancelled = true;
    };
  }, [selected?.log_id]);

  const methods = useMemo(() => {
    const s = new Set<string>();
    items.forEach((i) => {
      if (i.image_source) s.add(i.image_source);
    });
    return [...s].sort();
  }, [items]);

  const applyDistrictToUrl = (id: string) => {
    setDistrictId(id);
    const next = new URLSearchParams(searchParams);
    if (id) next.set("district_id", id);
    else next.delete("district_id");
    setSearchParams(next);
  };

  const onPatch = async (nextStatus: string) => {
    if (!selected) return;
    setBusy(true);
    setErr(null);
    try {
      const updated = await patchChangeReview(selected.log_id, {
        change_detection_status: nextStatus,
        change_note: note || null,
      });
      setItems((prev) => prev.map((x) => (x.log_id === updated.log_id ? updated : x)));
      setSelected(updated);
      setNote("");
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const onRunScan = async () => {
    if (!districtId) return;
    setScanMsg(null);
    setScanning(true);
    try {
      await startDetectRun({ district_id: districtId });
      setScanMsg({ kind: "ok", text: "Scan completed. Refreshing the list…" });
      await load();
      setScanMsg({ kind: "ok", text: "Scan completed. List updated." });
    } catch (e) {
      setScanMsg({ kind: "err", text: (e as Error).message });
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="aegis-page">
      <div className="aegis-page-head" style={{ marginBottom: "20px" }}>
        <h1>Change detection review</h1>
        <p>Vector snapshot diffs routed for ULB officer verification · approve, reject, or return to pending.</p>
      </div>

      {err && <p className="error">{err}</p>}
      {scanMsg?.kind === "ok" && <div className="success-banner">{scanMsg.text}</div>}
      {scanMsg?.kind === "err" && <p className="error">{scanMsg.text}</p>}

      <div className="aegis-toolbar">
        <label>
          District
          <select
            value={districtId}
            onChange={(e) => applyDistrictToUrl(e.target.value)}
            style={{ minWidth: "12rem" }}
          >
            <option value="">All districts</option>
            {districts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.district_name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Review status
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUSES.map((s) => (
              <option key={s || "any"} value={s}>
                {s ? humanizeSnake(s) : "Any"}
              </option>
            ))}
          </select>
        </label>
        <label>
          Detection method
          <select value={method} onChange={(e) => setMethod(e.target.value)}>
            <option value="">Any</option>
            {methods.map((m) => (
              <option key={m} value={m}>
                {humanizeSnake(m)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Min confidence
          <input
            type="number"
            step="0.01"
            min={0}
            max={1}
            placeholder="0"
            value={minConf}
            onChange={(e) => setMinConf(e.target.value)}
          />
        </label>
        <label>
          Max confidence
          <input
            type="number"
            step="0.01"
            min={0}
            max={1}
            placeholder="1"
            value={maxConf}
            onChange={(e) => setMaxConf(e.target.value)}
          />
        </label>
        <button type="button" className="primary" onClick={() => void load()} disabled={busy}>
          Refresh list
        </button>
        <button
          type="button"
          className="secondary"
          disabled={busy || scanning || !districtId}
          title={districtId ? undefined : "Choose a district first"}
          onClick={() => void onRunScan()}
        >
          {scanning ? "Running scan…" : "Run vector scan"}
        </button>
      </div>

      <p className="muted" style={{ marginBottom: "12px", fontSize: "13px" }}>
        Showing {items.length} of {total} (server limit 200 per request).
      </p>

      <div className="split">
        <div className="aegis-review-list">
          {items.map((row) => {
            const sb = sevBadge(sevFromChangeType(row.change_type));
            const accent = changeTypeAccent(row.change_type);
            return (
              <div
                key={row.log_id}
                className={`aegis-review-row${selected?.log_id === row.log_id ? " selected" : ""}`}
                onClick={() => {
                  setSelected(row);
                  setNote(row.change_note ?? "");
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "6px" }}>
                  <span style={{ fontFamily: "DM Mono, ui-monospace, monospace", fontSize: "11px", color: "#60a5fa" }}>
                    {row.log_id.slice(0, 8)}…
                  </span>
                  <span
                    style={{
                      fontSize: "9px",
                      fontWeight: 700,
                      letterSpacing: "0.06em",
                      color: sb.fg,
                      background: sb.bg,
                      border: `1px solid ${sb.fg}33`,
                      padding: "2px 6px",
                      borderRadius: "3px",
                    }}
                  >
                    {sb.label}
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "6px", flexWrap: "wrap" }}>
                  <span className="aegis-type-chip" style={{ background: accent }}>
                    {humanizeSnake(row.change_type)}
                  </span>
                  <span className={`badge ${statusClass(row.change_detection_status)}`}>
                    {humanizeSnake(row.change_detection_status)}
                  </span>
                </div>
                <div style={{ fontSize: "12px", color: "#94a3b8", marginBottom: "8px" }}>{row.district_name}</div>
                <AegisConfidenceBar value={row.confidence_score} />
              </div>
            );
          })}
          {!items.length && (
            <div className="aegis-review-row muted" style={{ cursor: "default" }}>
              No rows match filters.
            </div>
          )}
        </div>

        <div className="aegis-detail-card">
          {!selected ? (
            <div
              style={{
                padding: "48px",
                textAlign: "center",
                color: "#475569",
                border: "1px dashed rgba(255,255,255,0.12)",
                borderRadius: "12px",
                background: "rgba(255,255,255,0.02)",
              }}
            >
              <div style={{ fontSize: "28px", marginBottom: "10px" }} aria-hidden>
                🛰
              </div>
              Select a detection event from the list to review
            </div>
          ) : (
            <>
              <h3 className="detail-title">{humanizeSnake(selected.change_type)}</h3>
              <p className="detail-kv" style={{ margin: "0.25rem 0 0.85rem" }}>
                {selected.district_name} · Property{" "}
                <code>{selected.property_id ? selected.property_id.slice(0, 8) + "…" : "—"}</code>
              </p>
              <div className="detail-kv">
                Confidence:{" "}
                <strong>
                  {selected.confidence_score != null
                    ? `${(selected.confidence_score * 100).toFixed(1)}%`
                    : "—"}
                </strong>
              </div>
              <div className="detail-kv">
                Method: <code>{selected.image_source ?? "—"}</code>
              </div>
              <div className="detail-kv">
                Model: <code>{selected.model_version ?? "—"}</code>
              </div>
              <div className="detail-kv muted" style={{ fontSize: "0.9rem" }}>
                Updated: {new Date(selected.record_update_date).toLocaleString()}
              </div>

              <div style={{ marginTop: "1.15rem" }}>
                <h4 className="section-title">Before and after</h4>
                {visualsErr && <p className="error" style={{ marginTop: "0.35rem" }}>{visualsErr}</p>}
                {!visualsErr && !visuals && <p className="muted" style={{ marginTop: "0.35rem" }}>Loading map…</p>}
                {!visualsErr && visuals && (
                  <ReviewBeforeAfterMaps
                    logId={visuals.log_id}
                    bbox={visuals.bbox}
                    beforeGeometry={visuals.before_geometry}
                    afterGeometry={visuals.after_geometry}
                    changeType={selected.change_type}
                    changeDetectionStatus={selected.change_detection_status}
                    confidenceScore={selected.confidence_score}
                    imageSource={selected.image_source}
                    modelVersion={selected.model_version}
                    detectionRunId={selected.detection_run_id}
                  />
                )}
              </div>

              {selected.constraint_violations && selected.constraint_violations.length > 0 && (
                <div style={{ marginTop: "1.15rem" }}>
                  <h4 className="section-title">Constraint context</h4>
                  <pre
                    style={{
                      fontSize: "0.75rem",
                      overflow: "auto",
                      maxHeight: "160px",
                      background: "#0b0d10",
                      padding: "0.5rem",
                      borderRadius: "8px",
                    }}
                  >
                    {JSON.stringify(selected.constraint_violations, null, 2)}
                  </pre>
                </div>
              )}

              <label style={{ display: "block", marginTop: "1.15rem" }}>
                <span className="section-title" style={{ display: "block", marginBottom: "0.35rem" }}>
                  Officer note
                </span>
                <span className="muted" style={{ fontSize: "0.88rem" }}>
                  Saved with the review action for the audit trail.
                </span>
                <textarea
                  rows={3}
                  style={{ width: "100%", marginTop: "0.35rem" }}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Optional note for audit trail"
                />
              </label>

              <div className="detail-actions">
                <button type="button" className="success" disabled={busy} onClick={() => void onPatch("human_approved")}>
                  Approve
                </button>
                <button type="button" className="danger" disabled={busy} onClick={() => void onPatch("human_rejected")}>
                  Reject (false positive)
                </button>
                <button type="button" disabled={busy} onClick={() => void onPatch("pending_review")}>
                  Mark pending
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
