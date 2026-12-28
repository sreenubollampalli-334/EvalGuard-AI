import { useState, type FormEvent } from "react";
import { Eye, EyeOff, ShieldCheck } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function RegisterPage() {
  const { register, login } = useAuth();
  const navigate = useNavigate();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    if (displayName.trim().length < 2) {
      setError("Display name must be at least 2 characters long.");
      return;
    }
    if (!email.trim().includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }

    setSubmitting(true);
    try {
      await register(email.trim(), displayName.trim(), password);
      await login(email.trim(), password);
      navigate("/projects", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to create account right now.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-split">
        <aside className="auth-brand-panel" aria-label="About EvalGuard AI">
          <div>
            <span className="badge" style={{ background: "rgba(8,127,128,0.25)", color: "#dff4ef", borderColor: "#087f80" }}>
              <ShieldCheck size={13} /> Local-first Workspace
            </span>
            <h1>EvalGuard AI</h1>
            <p style={{ color: "#cbd5e1", fontSize: "0.9rem", margin: 0 }}>
              Create a local workspace account with Argon2id password hashing and project-scoped RBAC.
            </p>
          </div>
          <ul className="auth-brand-list">
            <li>Isolated project data in MySQL 8</li>
            <li>No external LLM keys required to get started</li>
            <li>Simulated &amp; replay benchmarks supported offline</li>
          </ul>
        </aside>

        <section className="auth-form-panel" aria-labelledby="register-heading">
          <h2 id="register-heading" style={{ fontSize: "1.4rem", marginBottom: "0.25rem" }}>Create account</h2>
          <p className="muted" style={{ marginBottom: "1.25rem" }}>
            Register for your local EvalGuard AI workspace.
          </p>

          {error && (
            <div className="alert alert-error" role="alert">
              {error}
            </div>
          )}

          <form className="form-grid" onSubmit={handleSubmit} noValidate>
            <div className="field">
              <label htmlFor="register-name">Display name</label>
              <input
                id="register-name"
                type="text"
                autoComplete="name"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                required
              />
            </div>

            <div className="field">
              <label htmlFor="register-email">Email address</label>
              <input
                id="register-email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>

            <div className="field">
              <label htmlFor="register-password">Password</label>
              <div className="password-row">
                <input
                  id="register-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <button
                  type="button"
                  className="password-toggle"
                  aria-label={showPassword ? "Hide field" : "Reveal field"}
                  onClick={() => setShowPassword((s) => !s)}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
              <span className="muted">At least 8 characters with letters and numbers.</span>
            </div>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? "Creating account..." : "Create account"}
            </button>
          </form>

          <p className="muted" style={{ marginTop: "1rem" }}>
            Already registered? <Link to="/login">Sign in</Link>
          </p>
        </section>
      </div>
    </div>
  );
}
