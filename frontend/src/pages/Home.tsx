import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import "../styling/Home.css";

interface ReportSummary {
  report_id: string;
  report_name: string;
  faithfulness_rate: number;
  hallucination_rate: number;
  created_at: string;
}

interface LocalRag {
  name: string;
  description?: string;
  status?: string;
}

export default function Home() {
  const navigate = useNavigate();
  const [bookmarkedReports, setBookmarkedReports] = useState<ReportSummary[]>([]);
  const [recentReports, setRecentReports] = useState<ReportSummary[]>([]);
  const [localRags, setLocalRags] = useState<LocalRag[]>([]);
  const [isAdmin, setIsAdmin] = useState<boolean>(false);

  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");

  // --- Logout ---
  const handleLogout = () => {
    localStorage.removeItem("token");
    alert("You have been logged out.");
    navigate("/");
  };

  // --- Fetch Bookmarked Reports ---
  const fetchBookmarkedReports = async () => {
    try {
      const token = localStorage.getItem("token");
      if (!token) {
        return;
      }

      const response = await fetch(`${apiBase}/api/v1/reports/bookmarked?limit=10`, {
        headers: {
          "Authorization": `Bearer ${token}`,
        },
      });

      if (response.ok) {
        const data = await response.json();
        setBookmarkedReports(data);
      }
    } catch (err) {
      console.error("Error fetching bookmarked reports:", err);
    }
  };

  const fetchWorkspaceOverview = async () => {
    const token = localStorage.getItem("token");
    if (!token) return;

    try {
      const [reportsResponse, ragsResponse] = await Promise.all([
        fetch(`${apiBase}/api/v1/reports/my-reports?limit=4`, { headers: { "Authorization": `Bearer ${token}` } }),
        fetch(`${apiBase}/api/v1/local-rag/list`, { headers: { "Authorization": `Bearer ${token}` } }),
      ]);
      if (reportsResponse.ok) setRecentReports(await reportsResponse.json());
      if (ragsResponse.ok) {
        const data = await ragsResponse.json();
        setLocalRags(data.rags || []);
      }
    } catch (error) {
      console.error("Error loading workspace overview:", error);
    }
  };

  // Check if user is admin
  const checkAdminStatus = () => {
    const token = localStorage.getItem("token");
    if (!token) {
      setIsAdmin(false);
      return;
    }

    try {
      const payload = JSON.parse(atob(token.split('.')[1]));
      setIsAdmin(payload.role === 'admin');
    } catch (error) {
      console.error("Error decoding token:", error);
      setIsAdmin(false);
    }
  };

  // Fetch bookmarked reports on component mount
  useEffect(() => {
    fetchBookmarkedReports();
    fetchWorkspaceOverview();
    checkAdminStatus();
  }, []);

  return (
    <div className="home-container dashboard-page">
      <div className="home-content">
        {/* Account Settings and Logout Buttons - Top Right */}
        <div className="account-actions">
          <button onClick={() => navigate("/my-reports")}>My Reports</button>
          {isAdmin && (
            <>
              <button onClick={() => navigate("/system-logs")}>System Logs</button>
              <button onClick={() => navigate("/user-management")}>User Management</button>
            </>
          )}
          <button onClick={() => navigate("/account-settings")}>Account Settings</button>
          <button onClick={handleLogout} className="logout-button">Log Out</button>
        </div>

        <header style={{ marginTop: 40 }}>
          <h1>Dashboard</h1>
          <p>Welcome to your RAG Evaluator workspace</p>
        </header>

        <section className="workspace-summary" aria-label="Workspace overview">
          <div className="summary-intro">
            <p className="eyebrow">RESEARCH OVERVIEW</p>
            <h2>Quality work, made inspectable.</h2>
            <p>Run focused evaluations, trace evidence at claim level, and keep the reports that matter to your research.</p>
          </div>
          <div className="summary-stats">
            <div><span>Recent reports</span><strong>{recentReports.length}</strong><small>available in this workspace</small></div>
            <div><span>Pinned evidence</span><strong>{bookmarkedReports.length}</strong><small>reports marked for review</small></div>
            <div><span>RAG sources</span><strong>{localRags.length}</strong><small>registered in this workspace</small></div>
          </div>
        </section>

        {/* Bookmarked Reports Section */}
        {bookmarkedReports.length > 0 && (
          <section className="bookmarked-reports-section">
            <h2>📌 Pinned Reports</h2>
            <div className="bookmarked-reports-grid">
              {bookmarkedReports.map((report) => (
                <button
                  key={report.report_id}
                  className="bookmarked-report-card"
                  onClick={() => navigate("/my-reports")}
                  type="button"
                  aria-label={`View report: ${report.report_name}`}
                >
                  <div className="report-card-title">{report.report_name}</div>
                  <div className="report-card-metrics-compact">
                    <span className="metric-badge faithful">
                      ✓ {(report.faithfulness_rate * 100).toFixed(0)}%
                    </span>
                    <span className="metric-badge hallucinated">
                      ✗ {(report.hallucination_rate * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div className="report-card-date">
                    {new Date(report.created_at).toLocaleDateString()}
                  </div>
                </button>
              ))}
            </div>
          </section>
        )}

        <section className="dashboard-split">
          <div className="dashboard-panel">
            <div className="panel-heading"><div><p className="eyebrow">LATEST WORK</p><h2>Recent reports</h2></div><button type="button" onClick={() => navigate("/my-reports")}>View all</button></div>
            {recentReports.length > 0 ? (
              <div className="recent-report-list">
                {recentReports.map((report) => (
                  <button key={report.report_id} type="button" className="recent-report-row" onClick={() => navigate("/my-reports")}>
                    <span><strong>{report.report_name}</strong><small>{new Date(report.created_at).toLocaleDateString()}</small></span>
                    <span className="report-rate"><strong>{(report.faithfulness_rate * 100).toFixed(0)}%</strong><small>faithful</small></span>
                  </button>
                ))}
              </div>
            ) : <div className="compact-empty-state">No saved reports yet. Run an evaluation to begin building your research record.</div>}
          </div>
          <div className="dashboard-panel">
            <div className="panel-heading"><div><p className="eyebrow">PIPELINES</p><h2>Available RAG sources</h2></div><button type="button" onClick={() => navigate("/test-evaluation")}>Run evaluation</button></div>
            <div className="rag-source-list">
              {localRags.map((rag) => <div className="rag-source-row" key={rag.name}><span className={`source-dot ${rag.status === "unhealthy" ? "attention" : "ready"}`} /><span><strong>{rag.name}</strong><small>{rag.description || "Registered local RAG source"}</small></span></div>)}
              {localRags.length === 0 && <div className="compact-empty-state">No RAG sources are configured yet. Add one from an evaluation workspace when you are ready to run a live evaluation.</div>}
            </div>
          </div>
        </section>

        {/* Evaluation Type Selection */}
        <section className="evaluation-selection">
          <h2>Choose Evaluation Type</h2>
          <p className="evaluation-description">
            Select the type of RAG evaluation you want to perform
          </p>

          <div className="evaluation-buttons-grid">
            <div className="evaluation-card">
              <h3>Retrieval Evaluation</h3>
              <p>
                Evaluate the quality and accuracy of your RAG system's retrieval component.
                Uses query expansion and pseudo-ground truth to calculate Recall@K and Precision@K metrics.
              </p>
              <button 
                className="evaluation-card-button retrieval"
                onClick={() => navigate("/retrieval-evaluation")}
              >
                Start Retrieval Evaluation
              </button>
            </div>

            <div className="evaluation-card">
              <h3>Generation Evaluation</h3>
              <p>
                Evaluate the quality of generated responses. Analyzes faithfulness, hallucinations, 
                and measures precision, recall, and F1 scores of LLM outputs.
              </p>
              <button 
                className="evaluation-card-button generation"
                onClick={() => navigate("/generation-evaluation")}
              >
                Start Generation Evaluation
              </button>
            </div>

            <div className="evaluation-card">
              <h3>Full RAG Evaluation</h3>
              <p>
                {/* Run an automated test evaluation against the BioRAGent browser-deployed RAG (Test stub).
                This will navigate to the Test Evaluation workspace where automated runs will be configured. */}
                Run an end-to-end evaluation of your RAG system. This will execute both retrieval and generation evaluations in sequence, providing a comprehensive report on overall performance.
              </p>
              <button
                className="evaluation-card-button test"
                onClick={() => navigate("/test-evaluation")}
              >
                Start Test Evaluation
              </button>
            </div>

            {/* <div className="evaluation-card">
              <h3>A/B Testing</h3>
              <p>
                Compare two RAG configurations side-by-side on the same query.
                Run retrieval and generation evaluations in parallel and view metric deltas with winner indicators.
              </p>
              <button
                className="evaluation-card-button ab-testing"
                onClick={() => navigate("/ab-testing")}
              >
                Start A/B Comparison
              </button>
            </div> */}
          </div>
        </section>

        {/* <footer>
          <p>&copy; 2025 RAG Pipeline Evaluator</p>
        </footer> */}
      </div>
    </div>
  );
}
