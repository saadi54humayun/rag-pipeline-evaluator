import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import "../styling/Signup.css";
import "../styling/Auth.css";


interface APIResponse {
  message?: string;
  detail?: string;
}

export default function Signup() {
  const [name, setName] = useState<string>("");
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [otp, setOtp] = useState<string>("");
  const [message, setMessage] = useState<string>("");
  const [otpSent, setOtpSent] = useState<boolean>(false);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const navigate = useNavigate();

  const handleRequestOtp = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setIsLoading(true);
    setMessage("");

    try {
  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");
  const response = await fetch(`${apiBase}/api/v1/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name,
          email: email,
          password: password,
        }),
      });

      const data: APIResponse = await response.json();
      if (response.ok) {
        setOtpSent(true);
        setMessage(data.message ?? "OTP sent to your email!");
      } else {
        setMessage(data.detail ?? "Failed to send OTP");
      }
    } catch (err: unknown) {
      console.error("Failed to send OTP:", err);
      setMessage("Server error. Please try again.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleVerifyOtp = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setIsLoading(true);
    setMessage("");

    try {
  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");
  const response = await fetch(`${apiBase}/api/v1/auth/verify-otp`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: email,
          otp: otp,
        }),
      });

      const data: APIResponse = await response.json();
      if (response.ok) {
        setMessage(data.message ?? "Account created successfully!");
        setTimeout(() => navigate('/login'), 2000);
      } else {
        setMessage(data.detail ?? "Invalid OTP. Please try again.");
      }
    } catch (err: unknown) {
      console.error("Failed to verify OTP:", err);
      setMessage("Server error. Please try again.");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="signup-container auth-page">
      <div className="auth-layout">
        <aside className="auth-showcase" aria-label="RAG Pipeline Evaluator overview">
          <Link to="/" className="auth-brand" aria-label="RAG Atlas home">
            <span className="auth-brand-mark" aria-hidden="true"><i /><i /><i /></span>
            <strong>RAG Atlas</strong>
          </Link>
          <div className="auth-showcase-copy">
            <p className="auth-kicker">Research workspace</p>
            <h1>Build confidence in your RAG system.</h1>
            <p>Bring retrieval evidence, generation quality, and evaluation reports into one considered research workflow.</p>
            <ul className="auth-benefits">
              <li>Evaluate retrieval and generation</li>
              <li>Trace evidence at claim level</li>
              <li>Save reports for review</li>
            </ul>
          </div>
          <p className="auth-showcase-footer">RAG Pipeline Evaluator</p>
        </aside>

        <main className="signup-box auth-card">
          <Link to="/" className="auth-mobile-brand" aria-label="RAG Atlas home">
            <span className="auth-brand-mark" aria-hidden="true"><i /><i /><i /></span>
            <strong>RAG Atlas</strong>
          </Link>
          <header className="auth-card-header">
            <p className="auth-kicker">{otpSent ? "Email verification" : "Create your account"}</p>
            <h2>{otpSent ? "Verify your email" : "Start your workspace"}</h2>
            <p>{otpSent ? "Enter the verification code sent to your email address." : "Set up your private RAG evaluation workspace in a few moments."}</p>
          </header>
        
        {otpSent ? (
          // Step 2: Verify OTP
          <form className="auth-form" onSubmit={handleVerifyOtp}>
            <p className="auth-otp-info">
              We've sent a verification code to <strong>{email}</strong>
            </p>
            <label className="auth-field" htmlFor="signup-otp">Verification code
              <input id="signup-otp" placeholder="Enter 6-digit code" type="text" inputMode="numeric" autoComplete="one-time-code" value={otp} onChange={(e) => setOtp(e.target.value)} required maxLength={6} pattern="\d{6}" disabled={isLoading} />
            </label>
            
            <button className="auth-primary-button" type="submit" disabled={isLoading}>
              {isLoading ? "Verifying..." : "Verify & Create Account"}
            </button>
            
            <button 
              type="button" 
              onClick={() => {
                setOtpSent(false);
                setOtp("");
                setMessage("");
              }}
              className="auth-secondary-button"
              disabled={isLoading}
            >
              Use a different email
            </button>
          </form>
        ) : (
          // Step 1: Request OTP
          <form className="auth-form" onSubmit={handleRequestOtp}>
            <label className="auth-field" htmlFor="signup-name">Name
              <input id="signup-name" placeholder="Your name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} required disabled={isLoading} />
            </label>
            <label className="auth-field" htmlFor="signup-email">Email address
              <input id="signup-email" placeholder="you@example.com" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required disabled={isLoading} />
            </label>
            <label className="auth-field" htmlFor="signup-password">Password
              <input id="signup-password" placeholder="At least 6 characters" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={6} disabled={isLoading} />
            </label>
            
            <p className="auth-terms">
              By creating an account, you agree to the Terms of Service and Privacy Policy.
            </p>
            
            <button className="auth-primary-button" type="submit" disabled={isLoading}>
              {isLoading ? "Sending..." : "Sign Up"}
            </button>
          </form>
        )}
        
        {message && (
          <p className={`auth-message ${message.includes("successfully") || message.includes("sent") ? "success-message" : "error-message"}`} role="alert">
            {message}
          </p>
        )}
        
        <div className="auth-divider" />
        <div className="auth-switch">
          <span>Already have an account?</span>
          <Link to="/login" className="auth-link-button">Sign in</Link>
        </div>
        </main>
      </div>
    </div>
  );
}
