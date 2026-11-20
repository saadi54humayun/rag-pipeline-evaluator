import { useEffect, useMemo, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

type IconName = "grid" | "flask" | "search" | "spark" | "reports" | "logs" | "users";
type NavItem = { to: string; label: string; detail: string; icon: IconName };

const primaryNavigation: NavItem[] = [
  { to: "/home", label: "Overview", detail: "Workspace", icon: "grid" },
  { to: "/test-evaluation", label: "Evaluation run", detail: "Full RAG audit", icon: "flask" },
  { to: "/retrieval-evaluation", label: "Retrieval", detail: "Evidence quality", icon: "search" },
  { to: "/generation-evaluation", label: "Generation", detail: "Faithfulness", icon: "spark" },
  { to: "/my-reports", label: "Reports", detail: "Saved analyses", icon: "reports" },
];

const adminNavigation: NavItem[] = [
  { to: "/system-logs", label: "System logs", detail: "Audit trail", icon: "logs" },
  { to: "/user-management", label: "User management", detail: "Access control", icon: "users" },
];

const pageTitles: Record<string, { title: string; description: string }> = {
  "/home": { title: "Research workspace", description: "Monitor, evaluate, and improve your RAG systems." },
  "/test-evaluation": { title: "Evaluation run", description: "Assess retrieval evidence and answer faithfulness in one workflow." },
  "/retrieval-evaluation": { title: "Retrieval evaluation", description: "Inspect retrieval quality, coverage, and relevance signals." },
  "/generation-evaluation": { title: "Generation evaluation", description: "Measure claim-level grounding against retrieved evidence." },
  "/my-reports": { title: "Evaluation reports", description: "Search, compare, and export saved research evidence." },
  "/account-settings": { title: "Account settings", description: "Manage your credentials and account preferences." },
  "/system-logs": { title: "System logs", description: "Review platform activity and operational signals." },
  "/user-management": { title: "User management", description: "Administer research workspace access." },
};

function NavIcon({ name }: { name: IconName }) {
  const paths: Record<IconName, string> = {
    grid: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
    flask: "M9 3h6M10 3v6l-5 8a3 3 0 0 0 3 4h8a3 3 0 0 0 3-4l-5-8V3M8 15h8",
    search: "m20 20-4.4-4.4M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15Z",
    spark: "m12 2 1.7 6.3L20 10l-6.3 1.7L12 18l-1.7-6.3L4 10l6.3-1.7L12 2ZM19 16l.7 2.3L22 19l-2.3.7L19 22l-.7-2.3L16 19l2.3-.7L19 16Z",
    reports: "M6 3h9l4 4v14H6zM15 3v5h5M9 12h6M9 16h6",
    logs: "M5 5h14M5 12h14M5 19h14M3 5h.01M3 12h.01M3 19h.01",
    users: "M16 20v-1.5A3.5 3.5 0 0 0 12.5 15h-5A3.5 3.5 0 0 0 4 18.5V20M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM17 11a3 3 0 0 0 0-6M20 20v-1.5a3.5 3.5 0 0 0-2.5-3.35",
  };

  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>;
}

function readSession() {
  const token = localStorage.getItem("token");
  if (!token) return { isAdmin: false, email: "Researcher" };
  try {
    const payload = JSON.parse(atob(token.split(".")[1]));
    return { isAdmin: payload.role === "admin", email: payload.email || "Researcher" };
  } catch {
    return { isAdmin: false, email: "Researcher" };
  }
}

export default function AppShell() {
  const location = useLocation();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [session, setSession] = useState(readSession);

  useEffect(() => {
    setSession(readSession());
    setMenuOpen(false);
  }, [location.pathname]);

  const page = useMemo(() => pageTitles[location.pathname] ?? { title: "RAG Pipeline Evaluator", description: "Research-grade evaluation workspace." }, [location.pathname]);
  const navigation = session.isAdmin ? [...primaryNavigation, ...adminNavigation] : primaryNavigation;
  const displayName = session.email.split("@")[0] || "Researcher";

  const logout = () => {
    localStorage.removeItem("token");
    navigate("/login");
  };

  return (
    <div className="app-shell">
      <button className="mobile-nav-toggle" type="button" aria-label={menuOpen ? "Close navigation" : "Open navigation"} aria-expanded={menuOpen} onClick={() => setMenuOpen((open) => !open)}>
        <span /><span /><span />
      </button>
      <aside className={`app-sidebar ${menuOpen ? "is-open" : ""}`} aria-label="Application navigation">
        <div className="brand-lockup">
          <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
          <span><strong>RAG Atlas</strong><small>Evaluation studio</small></span>
        </div>
        <nav className="side-nav">
          <p className="nav-section-label">Workspace</p>
          {navigation.map((item) => (
            <NavLink key={item.to} to={item.to} className={({ isActive }) => `side-nav-link ${isActive ? "active" : ""}`}>
              <NavIcon name={item.icon} />
              <span><strong>{item.label}</strong><small>{item.detail}</small></span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <button type="button" className="account-summary" onClick={() => navigate("/account-settings")}>
            <span className="avatar" aria-hidden="true">{displayName.slice(0, 1).toUpperCase()}</span>
            <span><strong>{displayName}</strong><small>Account settings</small></span>
          </button>
          <button type="button" className="sidebar-logout" onClick={logout}>Sign out</button>
        </div>
      </aside>
      {menuOpen && <button className="nav-scrim" type="button" aria-label="Close navigation" onClick={() => setMenuOpen(false)} />}
      <main className="app-main">
        <header className="app-topbar">
          <div><p className="eyebrow">RAG PIPELINE EVALUATOR</p><h1>{page.title}</h1><p>{page.description}</p></div>
          <div className="workspace-status" title="The evaluator is ready for authenticated requests"><span aria-hidden="true" />Workspace ready</div>
        </header>
        <div className="app-content"><Outlet /></div>
      </main>
    </div>
  );
}
