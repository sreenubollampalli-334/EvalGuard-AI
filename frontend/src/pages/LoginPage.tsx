import { useState, type FormEvent } from "react";
import { Eye, EyeOff, ShieldCheck } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    if (!email.trim() || !password) {
      setError("Please enter both your email address and password.");
      return;
    }

    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate("/projects", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in right now.");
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
              <ShieldCheck size={13} /> Local-first Reliability Platform
            </span>
            <h1>EvalGuard AI</h1>
            <p style={{ color: "#cbd5e1", fontSize: "0.9rem", margin: 0 }}>
              Evaluate AI applications deterministically, detect regressions, enforce business policies, and govern releases with evidence.
            </p>
          </div>
          <ul className="auth-brand-list">
            <li>Immutable target versions &amp; dataset snapshots</li>
            <li>Durable MySQL worker with LangGraph &amp; live SSE</li>
            <li>Non-overridable NO_GO release gates &amp; human sign-off</li>
            <li>Offline-first defaults — zero unapproved API spend</li>
          </ul>
        </aside>

        <section className="auth-form-panel" aria-labelledby="login-heading">
          <h2 id="login-heading" style={{ fontSize: "1.4rem", marginBottom: "0.25rem" }}>Sign in</h2>
          <p className="muted" style={{ marginBottom: "1.25rem" }}>
            Access your EvalGuard AI projects.
          </p>

          {error && (
            <div className="alert alert-error" role="alert">
              {error}
            </div>
          )}

          <form className="form-grid" onSubmit={handleSubmit} noValidate>
            <div className="field">
              <label htmlFor="login-email">Email address</label>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>

            <div className="field">
              <label htmlFor="login-password">Password</label>
              <div className="password-row">
                <input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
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
            </div>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? "Signing in..." : "Sign in"}
            </button>
          </form>

          <p className="muted" style={{ marginTop: "1rem" }}>
            Need an account? <Link to="/register">Create one</Link>
          </p>
        </section>
      </div>
    </div>
  );
}
