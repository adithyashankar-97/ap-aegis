import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { listChanges } from "./api";

export function Layout() {
  const [pendingTotal, setPendingTotal] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    listChanges({ change_detection_status: "pending_review", limit: 1, offset: 0 })
      .then((r) => {
        if (!cancelled) setPendingTotal(r.total);
      })
      .catch(() => {
        if (!cancelled) setPendingTotal(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="layout">
      <header className="aegis-topnav">
        <div className="aegis-brand-mark" aria-hidden>
          AP
        </div>
        <div className="aegis-brand-text">
          <strong>AP-AEGIS</strong>
          <small>GEOSPATIAL INTELLIGENCE</small>
        </div>
        <NavLink to="/" end className={({ isActive }) => `aegis-nav-btn${isActive ? " active" : ""}`}>
          Overview
        </NavLink>
        <NavLink to="/reviews" className={({ isActive }) => `aegis-nav-btn${isActive ? " active" : ""}`}>
          Reviews
          {pendingTotal != null && pendingTotal > 0 ? (
            <span className="aegis-nav-badge" title={`${pendingTotal} pending`}>
              {pendingTotal > 99 ? "99+" : pendingTotal}
            </span>
          ) : null}
        </NavLink>
        <NavLink to="/history" className={({ isActive }) => `aegis-nav-btn${isActive ? " active" : ""}`}>
          Scan history
        </NavLink>
        <div className="aegis-live" title="Session connected to local API">
          <span className="aegis-live-dot" />
          <span className="aegis-live-label">LIVE</span>
        </div>
        <div className="aegis-user-chip">
          <div className="aegis-user-avatar">RK</div>
          <div className="aegis-user-meta">
            <strong>Ravi Kumar</strong>
            <small>ULB · Ward officer (demo)</small>
          </div>
        </div>
      </header>
      <Outlet />
    </div>
  );
}
