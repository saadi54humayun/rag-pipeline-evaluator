// src/pages/Register.jsx
import { useState, type FormEvent } from "react";
import { useNavigate, Link } from "react-router-dom";
import "../styling/Login.css";
import "../styling/Auth.css";

interface APIResponse {
  message?: string;
  detail?: string;
  access_token?: string;
  token_type?: string;
}

export default function Login() {
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [message, setMessage] = useState<string>("");
  const navigate = useNavigate();

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();

  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");
  const response = await fetch(`${apiBase}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: email,
        password: password, 
      }),
    });
    
    const data: APIResponse = await response.json();
    if (response.ok) {
      // Store the access token in localStorage
      if (data.access_token) {
        localStorage.setItem("token", data.access_token);
      }
      setMessage(data.message ?? "Login Successful");
      navigate('/home')
    } else {
      setMessage(data.detail ?? "Invalid Credentials");
    }
  };

  return (
    <div className="login-container auth-page">
      <div className="auth-layout">
        <aside className="auth-showcase" aria-label="RAG Pipeline Evaluator overview">
          <Link to="/" className="auth-brand" aria-label="RAG Atlas home">
            <span className="auth-brand-mark" aria-hidden="true"><i /><i /><i /></span>
            <strong>RAG Atlas</strong>
          </Link>
          <div className="auth-showcase-copy">
            <p className="auth-kicker">Evaluation studio</p>
            <h1>Make every RAG result defensible.</h1>
            <p>Inspect retrieval evidence, evaluate answer faithfulness, and keep research-quality reports in one workspace.</p>
            <ul className="auth-benefits">
              <li>Evidence-first evaluation</li>
              <li>Claim-level answer analysis</li>
              <li>Private research workspace</li>
            </ul>
          </div>
          <p className="auth-showcase-footer">RAG Pipeline Evaluator</p>
        </aside>

        <main className="login-box auth-card">
          <Link to="/" className="auth-mobile-brand" aria-label="RAG Atlas home">
            <span className="auth-brand-mark" aria-hidden="true"><i /><i /><i /></span>
            <strong>RAG Atlas</strong>
          </Link>
          <header className="auth-card-header">
            <p className="auth-kicker">Welcome back</p>
            <h2>Sign in to your workspace</h2>
            <p>Continue your RAG evaluation work where you left off.</p>
          </header>

          <form className="auth-form" onSubmit={handleSubmit}>
            <label className="auth-field" htmlFor="login-email">Email address
              <input id="login-email" placeholder="you@example.com" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </label>
            <label className="auth-field" htmlFor="login-password">Password
              <input id="login-password" placeholder="Enter your password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </label>
            <div className="auth-form-options">
              <Link className="auth-text-link" to="/request-reset-password">Forgot password?</Link>
            </div>
            <button className="auth-primary-button" type="submit">Sign in</button>
          </form>

          {message && <p className={`auth-message ${message.includes("Invalid") || message.includes("Failed") ? "error" : "success"}`} role="alert">{message}</p>}

          <div className="auth-divider" />
          <div className="auth-switch">
            <span>New to RAG Atlas?</span>
            <Link to="/register" className="auth-link-button">Create account</Link>
          </div>
        </main>
      </div>
    </div>
  );
}
