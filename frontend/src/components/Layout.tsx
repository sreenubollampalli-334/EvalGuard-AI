import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  BookOpen,
  Code2,
  Database,
  FlaskConical,
  FolderKanban,
  GitCompare,
  LayoutDashboard,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Repeat2,
  Scale,
  ShieldCheck,
  Sparkles,
  Sun,
  Target,
  X,
} from "lucide-react";
import { Link, NavLink, Outlet, useMatch, useNavigate } from "react-router-dom";
import { listProjects } from "../api/projects";
import { useAuth } from "../context/AuthContext";
import type { Project } from "../types/api";

function getInitialTheme(): "light" | "dark" {
  try {
    const saved = window.localStorage.getItem("evalguard_theme");
    return saved === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const projectMatch = useMatch("/projects/:projectId/*");
  const projectRootMatch = useMatch("/projects/:projectId");
  const activeProjectId = projectMatch?.params.projectId ?? projectRootMatch?.params.projectId ?? null;

  const [theme, setTheme] = useState<"light" | "dark">(getInitialTheme);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      window.localStorage.setItem("evalguard_theme", theme);
    } catch {
      // Ignore storage restrictions.
    }
  }, [theme]);

  useEffect(() => {
    if (!user) {
      setProjects([]);
      return;
    }
    let alive = true;
    listProjects(false)
      .then((res) => {
        if (alive) setProjects(Array.isArray(res?.items) ? res.items : []);
      })
      .catch(() => {
        if (alive) setProjects([]);
      });
    return () => {
      alive = false;
    };
  }, [user, activeProjectId]);

  useEffect(() => {
    setMobileOpen(false);
  }, [activeProjectId]);

  async function handleLogout() {
    await logout();
    navigate("/login");
  }

  const showSidebar = Boolean(user && activeProjectId);
  const linkClass = ({ isActive }: { isActive: boolean }) =>
    isActive ? "sidebar-link active" : "sidebar-link";

  return (
    <div className={`app-shell ${showSidebar ? "shell-has-sidebar" : ""}`}>
      <header className="topbar">
        <div className="topbar-left">
          {showSidebar && (
            <>
              <button
                type="button"
                className="btn btn-topbar mobile-menu-btn"
                aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
                aria-expanded={mobileOpen}
                onClick={() => setMobileOpen((o) => !o)}
              >
                {mobileOpen ? <X size={16} /> : <Menu size={16} />}
              </button>
              <button
                type="button"
                className="btn btn-topbar desktop-collapse-btn"
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                onClick={() => setCollapsed((c) => !c)}
              >
                {collapsed ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
              </button>
            </>
          )}

          <Link to={user ? "/projects" : "/login"} className="brand" aria-label="EvalGuard AI Home">
            <span className="brand-mark" aria-hidden="true">
              E
            </span>
            <span>EvalGuard AI</span>
          </Link>

          {user && projects.length > 0 && (
            <select
              className="project-switcher"
              aria-label="Switch project"
              value={activeProjectId ?? ""}
              onChange={(e) => {
                if (e.target.value) {
                  navigate(`/projects/${e.target.value}/overview`);
                }
              }}
            >
              <option value="" disabled>
                Select project...
              </option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          )}
        </div>

        <nav className="topbar-nav" aria-label="Primary navigation">
          {user ? (
            <>
              <NavLink to="/projects">Projects</NavLink>
              <span className="topbar-user">{user.display_name}</span>
              <button type="button" className="btn btn-topbar" onClick={handleLogout}>
                Sign out
              </button>
            </>
          ) : (
            <>
              <NavLink to="/login">Sign in</NavLink>
              <NavLink to="/register">Register</NavLink>
            </>
          )}
          <button
            type="button"
            className="btn btn-topbar"
            aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
            onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
          >
            {theme === "light" ? <Moon size={14} /> : <Sun size={14} />}
            <span>{theme === "light" ? "Dark" : "Light"}</span>
          </button>
        </nav>
      </header>

      <div className="shell-body">
        {showSidebar && activeProjectId && (
          <>
            <div
              className={`sidebar-backdrop ${mobileOpen ? "open" : ""}`}
              aria-hidden="true"
              onClick={() => setMobileOpen(false)}
            />
            <aside
              className={`sidebar ${collapsed ? "sidebar-collapsed" : ""} ${mobileOpen ? "sidebar-mobile-open" : ""}`}
              aria-label="Project navigation"
            >
              <div>
                {!collapsed && <div className="sidebar-group-label">Workspace</div>}
                <div className="sidebar-links">
                  <NavLink to={`/projects/${activeProjectId}/overview`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <LayoutDashboard size={16} aria-hidden="true" />
                    {!collapsed && <span>Overview</span>}
                  </NavLink>
                  <NavLink end to={`/projects/${activeProjectId}`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <FolderKanban size={16} aria-hidden="true" />
                    {!collapsed && <span>Members & Settings</span>}
                  </NavLink>
                  <NavLink to={`/projects/${activeProjectId}/targets`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <Target size={16} aria-hidden="true" />
                    {!collapsed && <span>Targets</span>}
                  </NavLink>
                  <NavLink to={`/projects/${activeProjectId}/datasets`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <Database size={16} aria-hidden="true" />
                    {!collapsed && <span>Datasets</span>}
                  </NavLink>
                  <NavLink to={`/projects/${activeProjectId}/evaluators`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <BookOpen size={16} aria-hidden="true" />
                    {!collapsed && <span>Evaluators</span>}
                  </NavLink>
                </div>
              </div>

              <div>
                {!collapsed && <div className="sidebar-group-label">Evaluation</div>}
                <div className="sidebar-links">
                  <NavLink to={`/projects/${activeProjectId}/runs`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <Activity size={16} aria-hidden="true" />
                    {!collapsed && <span>Runs</span>}
                  </NavLink>
                  <NavLink to={`/projects/${activeProjectId}/comparisons`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <GitCompare size={16} aria-hidden="true" />
                    {!collapsed && <span>Comparisons</span>}
                  </NavLink>
                  <NavLink to={`/projects/${activeProjectId}/mutations`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <FlaskConical size={16} aria-hidden="true" />
                    {!collapsed && <span>Mutation Testing</span>}
                  </NavLink>
                  <NavLink to={`/projects/${activeProjectId}/consistency`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <Repeat2 size={16} aria-hidden="true" />
                    {!collapsed && <span>Consistency Testing</span>}
                  </NavLink>
                  <NavLink to={`/projects/${activeProjectId}/advanced-eval`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <Sparkles size={16} aria-hidden="true" />
                    {!collapsed && <span>Advanced Eval</span>}
                  </NavLink>
                </div>
              </div>

              <div>
                {!collapsed && <div className="sidebar-group-label">Governance</div>}
                <div className="sidebar-links">
                  <NavLink to={`/projects/${activeProjectId}/policies`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <ShieldCheck size={16} aria-hidden="true" />
                    {!collapsed && <span>Release Policies</span>}
                  </NavLink>
                </div>
              </div>

              <div>
                {!collapsed && <div className="sidebar-group-label">Developer</div>}
                <div className="sidebar-links">
                  <NavLink to={`/projects/${activeProjectId}/analytics`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <BarChart3 size={16} aria-hidden="true" />
                    {!collapsed && <span>Live & Analytics</span>}
                  </NavLink>
                  <NavLink to={`/projects/${activeProjectId}/integrations`} className={linkClass} onClick={() => setMobileOpen(false)}>
                    <Code2 size={16} aria-hidden="true" />
                    {!collapsed && <span>SDK & Integrations</span>}
                  </NavLink>
                  <NavLink to="/projects" className={linkClass} onClick={() => setMobileOpen(false)}>
                    <Scale size={16} aria-hidden="true" />
                    {!collapsed && <span>All Projects</span>}
                  </NavLink>
                </div>
              </div>
            </aside>
          </>
        )}

        <main className="container">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
