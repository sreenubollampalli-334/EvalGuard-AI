import { NavLink } from "react-router-dom";

export function ProjectNav({ projectId }: { projectId: string }) {
  const linkStyle = ({ isActive }: { isActive: boolean }) => ({
    padding: "0.4rem 0.78rem",
    borderRadius: "6px",
    fontWeight: 600,
    fontSize: "0.85rem",
    textDecoration: "none",
    background: isActive ? "var(--color-teal)" : "transparent",
    color: isActive ? "#ffffff" : "var(--color-text)",
    border: isActive ? "1px solid var(--color-teal)" : "1px solid var(--color-border)",
  });

  return (
    <nav
      aria-label="Project sections"
      className="project-nav-fallback"
    >
      <NavLink to={`/projects/${projectId}/overview`} style={linkStyle}>
        Overview
      </NavLink>
      <NavLink end to={`/projects/${projectId}`} style={linkStyle}>
        Members & Settings
      </NavLink>
      <NavLink to={`/projects/${projectId}/targets`} style={linkStyle}>
        Targets
      </NavLink>
      <NavLink to={`/projects/${projectId}/datasets`} style={linkStyle}>
        Datasets
      </NavLink>
      <NavLink to={`/projects/${projectId}/evaluators`} style={linkStyle}>
        Evaluators
      </NavLink>
      <NavLink to={`/projects/${projectId}/runs`} style={linkStyle}>
        Runs
      </NavLink>
      <NavLink to={`/projects/${projectId}/comparisons`} style={linkStyle}>
        Comparisons
      </NavLink>
      <NavLink to={`/projects/${projectId}/policies`} style={linkStyle}>
        Release Policies
      </NavLink>
      <NavLink to={`/projects/${projectId}/mutations`} style={linkStyle}>
        Mutation Testing
      </NavLink>
      <NavLink to={`/projects/${projectId}/consistency`} style={linkStyle}>
        Consistency Testing
      </NavLink>
      <NavLink to={`/projects/${projectId}/advanced-eval`} style={linkStyle}>
        Advanced Eval
      </NavLink>
      <NavLink to={`/projects/${projectId}/analytics`} style={linkStyle}>
        Live & Analytics
      </NavLink>
      <NavLink to={`/projects/${projectId}/integrations`} style={linkStyle}>
        Developer Integrations
      </NavLink>
    </nav>
  );
}
