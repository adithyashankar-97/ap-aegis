/** Small presentational pieces shared by Overview / Reviews (AP-AEGIS dashboard style). */

export function Sparkline({ data, color }: { data: number[]; color: string }) {
  if (data.length < 2) return null;
  const max = Math.max(...data, 1e-9);
  const points = data.map((v, i) => `${(i / (data.length - 1)) * 80},${24 - (v / max) * 22}`).join(" ");
  const last = data[data.length - 1]!;
  return (
    <svg width="80" height="26" style={{ display: "block", flexShrink: 0 }}>
      <polyline points={points} fill="none" stroke={color} strokeWidth="1.5" strokeLinejoin="round" />
      <circle cx={80} cy={24 - (last / max) * 22} r="2.5" fill={color} />
    </svg>
  );
}

export function AegisConfidenceBar({ value }: { value: number | null | undefined }) {
  if (value == null || !Number.isFinite(value)) {
    return <span style={{ fontSize: "12px", color: "#64748b" }}>—</span>;
  }
  const color = value >= 0.85 ? "#22c55e" : value >= 0.65 ? "#f59e0b" : "#ef4444";
  return (
    <div style={{ display: "flex", alignItems: "center", gap: "8px", minWidth: 0 }}>
      <div
        style={{
          flex: 1,
          height: "6px",
          background: "rgba(255,255,255,0.08)",
          borderRadius: "3px",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            width: `${Math.min(100, Math.max(0, value * 100))}%`,
            height: "100%",
            background: color,
            borderRadius: "3px",
            transition: "width 0.45s ease",
          }}
        />
      </div>
      <span style={{ fontSize: "12px", color, fontFamily: "DM Mono, ui-monospace, monospace", minWidth: "38px" }}>
        {(value * 100).toFixed(0)}%
      </span>
    </div>
  );
}

export function sevFromChangeType(changeType: string): "critical" | "high" | "low" | "info" {
  const t = changeType.toLowerCase();
  if (t.includes("encroach")) return "critical";
  if (t === "new_construction" || t === "demolition") return "high";
  if (t === "expansion") return "low";
  return "info";
}

export function sevBadge(sev: "critical" | "high" | "low" | "info") {
  const map = {
    critical: { bg: "#7f1d1d", fg: "#fca5a5", label: "CRITICAL" },
    high: { bg: "#78350f", fg: "#fcd34d", label: "HIGH" },
    low: { bg: "#14532d", fg: "#86efac", label: "LOW" },
    info: { bg: "#1e3a5f", fg: "#93c5fd", label: "INFO" },
  } as const;
  return map[sev] ?? map.info;
}

export function changeTypeAccent(changeType: string): string {
  const t = changeType.toLowerCase();
  if (t.includes("new")) return "#1d4ed8";
  if (t.includes("encroach")) return "#9f1239";
  if (t.includes("expansion")) return "#7c3aed";
  if (t.includes("demolition")) return "#6b7280";
  return "#475569";
}
