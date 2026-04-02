import React from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { modules } from '../../data/moduleData';
import { useEhr } from '../../context/EhrContext';

const AppLayout = () => {
  const { state, roleOptions, setRole, allowedModulePaths, roleLabels, logout } = useEhr();
  const visibleModules = modules.filter((module) => allowedModulePaths.has(module.path));
  const canSwitchRole = state.auth.role === 'superadmin';

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <h1>MedBay HMS</h1>
          <p>Unified EHR Platform</p>
        </div>
        <div className="role-switcher">
          <label htmlFor="role-selector">Active Dashboard</label>
          <select
            id="role-selector"
            value={state.currentRole}
            onChange={(event) => setRole(event.target.value)}
            disabled={!canSwitchRole}
          >
            {roleOptions.map((role) => (
              <option key={role.value} value={role.value}>
                {role.label}
              </option>
            ))}
          </select>
          {!canSwitchRole ? <p className="inline-note">Role switching is enabled for Super Admin only.</p> : null}
        </div>
        <nav className="nav-menu">
          <NavLink end to="/" className="nav-item">
            Overview
          </NavLink>
          {visibleModules.map((module) => (
            <NavLink key={module.path} to={module.path} className="nav-item">
              {module.label}
            </NavLink>
          ))}
        </nav>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div>
            <h2>Hospital Operations Command Center</h2>
            <p>Real-time view of front desk, clinical operations, diagnostics, and financial workflows.</p>
          </div>
          <div className="topbar-meta">
            <span>User: {state.auth.username} ({roleLabels[state.currentRole]})</span>
            <span>Sync: {new Date(state.lastUpdatedAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</span>
            <span>Facility: MedBay Multispeciality</span>
            <span>Timezone: IST (UTC+5:30)</span>
            <button type="button" className="action-btn danger" onClick={logout}>Logout</button>
          </div>
        </header>
        <section className="workspace-content">
          <Outlet />
        </section>
      </main>
    </div>
  );
};

export default AppLayout;
