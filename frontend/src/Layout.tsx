import { NavLink, Outlet } from "react-router-dom";

export function Layout() {
  return (
    <div className="layout">
      <header className="topnav">
        <div className="brand">
          <span className="product">AP-AEGIS</span>
          <small>Geospatial intelligence · MVP</small>
        </div>
        <nav className="nav-links">
          <NavLink to="/" end className={({ isActive }) => (isActive ? "active" : "")}>
            Overview
          </NavLink>
          <NavLink to="/reviews" className={({ isActive }) => (isActive ? "active" : "")}>
            Reviews
          </NavLink>
          <NavLink to="/history" className={({ isActive }) => (isActive ? "active" : "")}>
            Scan history
          </NavLink>
        </nav>
      </header>
      <Outlet />
    </div>
  );
}
