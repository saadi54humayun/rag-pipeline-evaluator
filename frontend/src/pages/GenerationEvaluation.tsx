import React, { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import "../styling/Home.css";

interface RubricCategory {
  name: string;
  description: string;
  is_positive: boolean;
}

interface RAGEvaluationResult {
  status: string;
  aggregate_metrics?: {
    faithfulness_rate: number;
    hallucination_rate: number;
    inferred_rate: number;
    extrapolated_rate: number;
    precision: number;
    recall: number;
    f1_score: number;
    total_sentences: number;
    faithful_count: number;
    hallucination_count: number;
    inferred_count: number;
    extrapolated_count: number;
    category_rates?: Record<string, number>;
    category_counts?: Record<string, number>;
  };
  sentence_evaluations?: Array<{
    sentence_number: number;
    sentence_text: string;
    classification: string;
    justification: string;
    supporting_chunk: string;
  }>;
  cost_estimate?: {
    total_input_tokens: number;
    total_output_tokens: number;
    total_tokens: number;
    total_estimated_cost_usd: number;
    llm_calls: Array<{
      model: string;
      provider: string;
      purpose: string;
      input_tokens: number;
      output_tokens: number;
      estimated_cost_usd: number;
    }>;
  };
  secondary_judge?: any;
  multi_judge?: any;
  error?: string;
}

export default function GenerationEvaluation() {
  const navigate = useNavigate();

  // Constants for textarea row counts
  const QUERY_TEXTAREA_ROWS = 2;
  const CONTEXT_TEXTAREA_ROWS = 4;
  const ANSWER_TEXTAREA_ROWS = 4;
  const NOTES_TEXTAREA_ROWS = 4;

  const [fileContent, setFileContent] = useState<string | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [uploadMessage, setUploadMessage] = useState<string | null>(null);
  const [evaluationResult, setEvaluationResult] = useState<RAGEvaluationResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [bookmarkedReports, setBookmarkedReports] = useState<any[]>([]);
  const [isAdmin, setIsAdmin] = useState<boolean>(false);
  
  // Store original inputs for saving
  const [lastQuery, setLastQuery] = useState<string>("");
  const [lastContext, setLastContext] = useState<string>("");
  const [lastAnswer, setLastAnswer] = useState<string>("");

  // Rubric state
  const [rubricMode, setRubricMode] = useState<string>("default");
  const [rubricTemplates, setRubricTemplates] = useState<Record<string, { name: string; description: string; categories: RubricCategory[] }>>({});
  const [customCategories, setCustomCategories] = useState<RubricCategory[]>([
    { name: "", description: "", is_positive: true },
    { name: "", description: "", is_positive: false },
  ]);
  const [savedRubrics, setSavedRubrics] = useState<Array<{ rubric_id: string; name: string; categories?: RubricCategory[] }>>([]);
  
  // Modal state for save report
  const [showSaveModal, setShowSaveModal] = useState(false);
  const saveModalRef = useRef<HTMLDivElement | null>(null);
  const previousActiveElementRef = useRef<HTMLElement | null>(null);
  const [reportFormData, setReportFormData] = useState({
    name: "",
    tags: "",
    notes: ""
  });

  // Focus modal when opened and return focus behavior
  useEffect(() => {
    if (showSaveModal) {
      // store previously focused element to restore later
      previousActiveElementRef.current = document.activeElement as HTMLElement | null;
      // give the browser a tick to render and then focus the modal
      setTimeout(() => saveModalRef.current?.focus(), 0);
    } else {
      // restore focus to previously focused element when modal closes
      previousActiveElementRef.current?.focus?.();
    }
  }, [showSaveModal]);

  // --- Logout ---
  const handleLogout = () => {
    localStorage.removeItem("token");
    alert("You have been logged out.");
    navigate("/");
  };
  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");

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

  // Fetch rubric templates
  const fetchRubricTemplates = async () => {
    try {
      const response = await fetch(`${apiBase}/api/v1/rubrics/templates`, {
        headers: { "Authorization": `Bearer ${localStorage.getItem("token") ?? ""}` },
      });
      if (response.ok) {
        const data = await response.json();
        setRubricTemplates(data);
      }
    } catch (err) {
      console.error("Error fetching rubric templates:", err);
    }
  };

  // Fetch saved rubrics
  const fetchSavedRubrics = async () => {
    try {
      const token = localStorage.getItem("token");
      if (!token) return;
      const response = await fetch(`${apiBase}/api/v1/rubrics/my-rubrics`, {
        headers: { "Authorization": `Bearer ${token}` },
      });
      if (response.ok) {
        const data = await response.json();
        setSavedRubrics(data);
      }
    } catch (err) {
      console.error("Error fetching saved rubrics:", err);
    }
  };

  // Load full rubric details when a saved rubric is selected
  const loadSavedRubric = async (rubricId: string) => {
    try {
      const token = localStorage.getItem("token");
      if (!token) return;
      const response = await fetch(`${apiBase}/api/v1/rubrics/${rubricId}`, {
        headers: { "Authorization": `Bearer ${token}` },
      });
      if (response.ok) {
        const data = await response.json();
        // Update the saved rubric in state with full categories
        setSavedRubrics(prev => prev.map(r =>
          r.rubric_id === rubricId ? { ...r, categories: data.categories } : r
        ));
      }
    } catch (err) {
      console.error("Error loading saved rubric:", err);
    }
  };

  // Fetch bookmarked reports on component mount
  React.useEffect(() => {
    fetchBookmarkedReports();
    checkAdminStatus();
    fetchRubricTemplates();
    fetchSavedRubrics();
  }, []);

  // Check if user is admin
  const checkAdminStatus = () => {
    const token = localStorage.getItem("token");
    if (!token) {
      setIsAdmin(false);
      return;
    }

    try {
      // Decode JWT token (it's base64 encoded, format: header.payload.signature)
      const payload = JSON.parse(atob(token.split('.')[1]));
      setIsAdmin(payload.role === 'admin');
    } catch (error) {
      console.error("Error decoding token:", error);
      setIsAdmin(false);
    }
  };

  // Helper function to handle file upload for context
  const handleFileContext = async (file: File): Promise<string> => {
    if (!file.name.endsWith(".txt")) {
      throw new Error("Only .txt files are supported.");
    }
    
    const text = await file.text();
    setFileName(file.name);
    setFileContent(text);
    setUploadMessage(`Using uploaded file "${file.name}" as context`);
    return text;
  };

  // Helper function to handle textarea context
  const handleTextareaContext = (context: string): string => {
    setFileName(null);
    setFileContent(null);
    if (!context.trim()) {
      throw new Error("Please provide context either by typing in the textarea or uploading a .txt file.");
    }
    setUploadMessage("Using manually entered context");
    return context;
  };

  // --- Handle RAG Evaluation ---
  const handleEvaluation = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsLoading(true);
    setEvaluationResult(null);
    setUploadMessage(null);

    const formData = new FormData(event.currentTarget);
    const file = formData.get("file") as File | null;
    
    const query = formData.get("query") as string;
    let context = formData.get("context") as string;
    const answer = formData.get("answer") as string;

    try {
      // Handle context input: prioritize file upload, fallback to textarea
      context = (file && file.size > 0) 
        ? await handleFileContext(file)
        : handleTextareaContext(context);

      // Validate required fields
      if (!query.trim() || !context.trim() || !answer.trim()) {
        alert("Please fill in all required fields: Query, Context, and Answer.");
        setIsLoading(false);
        return;
      }

      // Resolve active rubric
      let activeRubric: RubricCategory[] | null = null;
      if (rubricMode === "custom") {
        const valid = customCategories.filter(c => c.name.trim() && c.description.trim());
        if (valid.length >= 2) activeRubric = valid;
      } else if (rubricMode.startsWith("saved:")) {
        const rubricId = rubricMode.replace("saved:", "");
        const saved = savedRubrics.find(r => r.rubric_id === rubricId);
        if (saved?.categories) activeRubric = saved.categories;
      } else if (rubricMode !== "default" && rubricTemplates[rubricMode]) {
        activeRubric = rubricTemplates[rubricMode].categories;
      }

      // Call RAG evaluation API
      const token = localStorage.getItem("token");
      const requestBody: any = {
        query: query.trim(),
        context: context.trim(),
        llm_output: answer.trim(),
      };
      if (activeRubric) {
        requestBody.rubric = activeRubric;
      }

      const response = await fetch(`${apiBase}/api/v1/rag/evaluate`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": token ? `Bearer ${token}` : "",
        },
        body: JSON.stringify(requestBody),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
      }

      const result: RAGEvaluationResult = await response.json();
      setEvaluationResult(result);
      
      // Store inputs for potential saving
      setLastQuery(query.trim());
      setLastContext(context.trim());
      setLastAnswer(answer.trim());
      
      // Update success message
      const sourceType = file && file.size > 0 ? `uploaded file "${file.name}"` : "manually entered context";
      setUploadMessage(`RAG evaluation completed! Used ${sourceType}.`);

    } catch (err) {
      console.error("Error during RAG evaluation:", err);
      const errorMsg = err instanceof Error ? err.message : 'Unknown error occurred';
      alert(errorMsg);
      setUploadMessage(`Error: ${errorMsg}`);
      setEvaluationResult(null);
    } finally {
      setIsLoading(false);
    }
  };

  // --- Save Report ---
  const handleSaveReport = async () => {
    if (evaluationResult?.status !== "success") {
      alert("No evaluation results to save!");
      return;
    }

    // Reset form data and show modal
    setReportFormData({ name: "", tags: "", notes: "" });
    setShowSaveModal(true);
  };

  // --- Submit Save Report Form ---
  const handleSubmitSaveReport = async () => {
    const reportName = reportFormData.name.trim();
    
    if (!reportName) {
      alert("Report name is required!");
      return;
    }

    if (!evaluationResult) {
      alert("No evaluation results available!");
      return;
    }

    setIsSaving(true);
    setShowSaveModal(false);

    try {
      const token = localStorage.getItem("token");
      if (!token) {
        alert("Please login to save reports");
        navigate("/login");
        return;
      }

      const tagList = reportFormData.tags 
        ? reportFormData.tags.split(",").map(t => t.trim()).filter(Boolean) 
        : [];

      const response = await fetch(`${apiBase}/api/v1/reports/save`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`,
        },
        body: JSON.stringify({
          report_name: reportName,
          query: lastQuery,
          context: lastContext,
          llm_output: lastAnswer,
          aggregate_metrics: evaluationResult.aggregate_metrics,
          sentence_evaluations: evaluationResult.sentence_evaluations,
          tags: tagList,
          notes: reportFormData.notes || "",
        }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Failed to save report");
      }

      const result = await response.json();
      alert(`Report saved successfully! ID: ${result.report_id}`);
      // Refresh bookmarked reports in case the new report was bookmarked
      fetchBookmarkedReports();

    } catch (err) {
      console.error("Error saving report:", err);
      alert(`Failed to save report: ${err instanceof Error ? err.message : 'Unknown error'}`);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="home-container evaluation-workspace generation-workspace">
      <div className="home-content">
        {/* Account Settings and Logout Buttons - Top Right */}
        <div className="account-actions">
          <button onClick={() => navigate("/my-reports")}>My Reports</button>
          {isAdmin && (
            <button onClick={() => navigate("/system-logs")}>System Logs</button>
          )}
          <button onClick={() => navigate("/account-settings")}>Account Settings</button>
          <button onClick={handleLogout} className="logout-button">Log Out</button>
        </div>

        <header>
          <h1>Generation Evaluation</h1>
          <p>Evaluate the quality of your RAG system's generated responses</p>
          <button onClick={() => navigate("/home")} className="back-button">← Back to Dashboard</button>
        </header>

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

        {/* Generation Evaluation section */}
        <section>
          <h2>Evaluate Generated Response</h2>
          <form onSubmit={handleEvaluation}>
            <label>
              Query:
              {' '}
              <textarea
                placeholder="Enter your original query here..."
                name="query"
                rows={QUERY_TEXTAREA_ROWS}
                required
                disabled={isLoading}
              />
            </label>

            <label>
              Context:
              {' '}
              <textarea
                placeholder="Enter the context or retrieved information here..."
                name="context"
                rows={CONTEXT_TEXTAREA_ROWS}
                disabled={isLoading}
              />
              <small className="context-hint">
                <strong>Two ways to provide context:</strong><br/>
                1. Type directly in the textarea above, OR<br/>
                2. Upload a .txt file below (file content will override textarea)
              </small>
              <input type="file" name="file" accept=".txt" className="context-file-input" disabled={isLoading} />
            </label>

            <label>
              LLM Answer:
              {' '}
              <textarea
                placeholder="Enter the LLM-generated answer to evaluate..."
                name="answer"
                rows={ANSWER_TEXTAREA_ROWS}
                required
                disabled={isLoading}
              />
            </label>

            {/* Rubric Selector */}
            <div className="rubric-selector">
              <label style={{ marginBottom: 0 }}>
                Evaluation Rubric:
                <select
                  value={rubricMode}
                  onChange={(e) => {
                    setRubricMode(e.target.value);
                    if (e.target.value.startsWith("saved:")) {
                      const rubricId = e.target.value.replace("saved:", "");
                      const saved = savedRubrics.find(r => r.rubric_id === rubricId);
                      if (saved && !saved.categories) loadSavedRubric(rubricId);
                    }
                  }}
                  disabled={isLoading}
                  style={{ padding: '10px 14px', borderRadius: 8, border: '2px solid #e0e0e0', fontSize: 14, marginTop: 6, width: '100%' }}
                >
                  <option value="default">Default (Faithful / Inferred / Extrapolated / Hallucinated)</option>
                  {Object.entries(rubricTemplates).filter(([key]) => key !== "default").map(([key, tmpl]) => (
                    <option key={key} value={key}>{tmpl.name} — {tmpl.description}</option>
                  ))}
                  {savedRubrics.map(r => (
                    <option key={r.rubric_id} value={`saved:${r.rubric_id}`}>{r.name} (saved)</option>
                  ))}
                  <option value="custom">Custom Rubric...</option>
                </select>
              </label>

              {/* Show template/saved rubric categories as preview */}
              {rubricMode !== "default" && rubricMode !== "custom" && (() => {
                let cats: RubricCategory[] = [];
                if (rubricMode.startsWith("saved:")) {
                  const rid = rubricMode.replace("saved:", "");
                  const saved = savedRubrics.find(r => r.rubric_id === rid);
                  if (saved?.categories) cats = saved.categories;
                } else if (rubricTemplates[rubricMode]) {
                  cats = rubricTemplates[rubricMode].categories;
                }
                if (cats.length === 0) return null;
                return (
                  <div className="rubric-preview">
                    {cats.map((cat, i) => (
                      <span key={i} className={`rubric-category-badge ${cat.is_positive ? 'positive' : 'negative'}`}>
                        {cat.name.replace(/_/g, ' ')}
                      </span>
                    ))}
                  </div>
                );
              })()}

              {/* Custom rubric editor */}
              {rubricMode === "custom" && (
                <div className="rubric-editor">
                  {customCategories.map((cat, idx) => (
                    <div key={idx} className="rubric-category-row">
                      <input
                        type="text"
                        placeholder="Category name"
                        value={cat.name}
                        onChange={(e) => {
                          const updated = [...customCategories];
                          updated[idx] = { ...cat, name: e.target.value };
                          setCustomCategories(updated);
                        }}
                        style={{ flex: 1 }}
                      />
                      <input
                        type="text"
                        placeholder="Description"
                        value={cat.description}
                        onChange={(e) => {
                          const updated = [...customCategories];
                          updated[idx] = { ...cat, description: e.target.value };
                          setCustomCategories(updated);
                        }}
                        style={{ flex: 2 }}
                      />
                      <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 12, minWidth: 'auto', flexDirection: 'row' }}>
                        <input
                          type="checkbox"
                          checked={cat.is_positive}
                          onChange={(e) => {
                            const updated = [...customCategories];
                            updated[idx] = { ...cat, is_positive: e.target.checked };
                            setCustomCategories(updated);
                          }}
                        />
                        Positive
                      </label>
                      {customCategories.length > 2 && (
                        <button
                          type="button"
                          onClick={() => setCustomCategories(customCategories.filter((_, i) => i !== idx))}
                          style={{ padding: '6px 10px', fontSize: 12, background: '#e74c3c', minWidth: 'auto' }}
                        >
                          Remove
                        </button>
                      )}
                    </div>
                  ))}
                  <button
                    type="button"
                    onClick={() => setCustomCategories([...customCategories, { name: "", description: "", is_positive: true }])}
                    style={{ padding: '8px 16px', fontSize: 13, background: '#5568d3', marginTop: 8 }}
                  >
                    + Add Category
                  </button>
                </div>
              )}
            </div>

            <button type="submit" disabled={isLoading}>
              {isLoading ? "Evaluating..." : "Evaluate RAG Response"}
            </button>
          </form>

          {/* --- Status message --- */}
          {uploadMessage && (
            <output className={`upload-message ${uploadMessage.includes('Error') ? 'error' : 'success'}`}>
              <p>{uploadMessage}</p>
              {fileContent && (
                <details className="file-preview">
                  <summary>View {fileName}</summary>
                  <pre>{fileContent}</pre>
                </details>
              )}
            </output>
          )}

          {/* --- Evaluation Results --- */}
          {evaluationResult?.status === "success" && (
            <div className="evaluation-results">
              <div className="results-header">
                <h3>Evaluation Results</h3>
                <button 
                  onClick={handleSaveReport} 
                  className="save-report-button"
                  disabled={isSaving}
                >
                  {isSaving ? "Saving..." : "Save Report"}
                </button>
              </div>
              
              {/* Generation Metrics — side-by-side judge columns */}
              {evaluationResult.aggregate_metrics && (() => {
                const p = evaluationResult.aggregate_metrics;
                const s = evaluationResult.secondary_judge?.aggregate_metrics ?? null;
                const mj = evaluationResult.multi_judge ?? null;
                const showGroq = !!s && !!mj;

                const colHeader = (label: string, sub?: string) => (
                  <th style={{ padding: '10px 14px', textAlign: 'center', fontWeight: 700, fontSize: 13, borderBottom: '2px solid #e0e0e0', background: '#fafafa' }}>
                    {label}
                    {sub && <div style={{ fontWeight: 400, fontSize: 11, color: '#888', marginTop: 2 }}>{sub}</div>}
                  </th>
                );

                const pct = (v: number | undefined) => `${((v ?? 0) * 100).toFixed(1)}%`;

                const isCustomRubric = !!p.category_rates;

                const colorFor = (metric: string, val: number, isPositive?: boolean) => {
                  if (isPositive !== undefined) {
                    // Custom rubric: color based on is_positive
                    if (isPositive) return val >= 0.7 ? '#2e7d32' : val >= 0.4 ? '#e65100' : '#c62828';
                    return val <= 0.1 ? '#2e7d32' : val <= 0.3 ? '#e65100' : '#c62828';
                  }
                  if (metric === 'faithful' || metric === 'f1' || metric === 'precision' || metric === 'recall') {
                    return val >= 0.7 ? '#2e7d32' : val >= 0.4 ? '#e65100' : '#c62828';
                  }
                  if (metric === 'hallucinated') {
                    return val <= 0.1 ? '#2e7d32' : val <= 0.3 ? '#e65100' : '#c62828';
                  }
                  return '#333';
                };

                type Row = { label: string; metric: string; primary: number; secondary?: number; consensus?: number; isPositive?: boolean; };
                let rows: Row[];
                if (isCustomRubric && p.category_rates) {
                  rows = Object.entries(p.category_rates).map(([name, rate]) => ({
                    label: name.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase()) + ' Rate',
                    metric: name,
                    primary: rate,
                    secondary: s?.category_rates?.[name],
                  }));
                  rows.push(
                    { label: 'Precision', metric: 'precision', primary: p.precision, secondary: s?.precision },
                    { label: 'Recall', metric: 'recall', primary: p.recall, secondary: s?.recall },
                    { label: 'F1 Score', metric: 'f1', primary: p.f1_score, secondary: s?.f1_score, consensus: mj?.consensus_f1_score },
                  );
                } else {
                  rows = [
                    { label: 'Faithfulness Rate',   metric: 'faithful',    primary: p.faithfulness_rate,   secondary: s?.faithfulness_rate,   consensus: mj?.consensus_faithfulness_rate },
                    { label: 'Hallucination Rate',  metric: 'hallucinated', primary: p.hallucination_rate,  secondary: s?.hallucination_rate,  consensus: mj?.consensus_hallucination_rate },
                    { label: 'Inferred Rate',        metric: 'inferred',    primary: p.inferred_rate,        secondary: s?.inferred_rate },
                    { label: 'Extrapolated Rate',    metric: 'extra',       primary: p.extrapolated_rate,    secondary: s?.extrapolated_rate },
                    { label: 'Precision',            metric: 'precision',   primary: p.precision,            secondary: s?.precision },
                    { label: 'Recall',               metric: 'recall',      primary: p.recall,               secondary: s?.recall },
                    { label: 'F1 Score',             metric: 'f1',          primary: p.f1_score,             secondary: s?.f1_score,            consensus: mj?.consensus_f1_score },
                  ];
                }

                return (
                  <div style={{ marginBottom: 20 }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
                      <h4 style={{ margin: 0 }}>Generation Metrics</h4>
                      {showGroq && (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <span style={{ fontSize: 12, color: '#666' }}>Judge Agreement:</span>
                          <span style={{
                            fontWeight: 700, fontSize: 13, padding: '3px 10px', borderRadius: 12,
                            background: (mj!.agreement_rate ?? 0) >= 0.8 ? '#e8f5e9' : (mj!.agreement_rate ?? 0) >= 0.5 ? '#fff3e0' : '#ffebee',
                            color: (mj!.agreement_rate ?? 0) >= 0.8 ? '#2e7d32' : (mj!.agreement_rate ?? 0) >= 0.5 ? '#e65100' : '#c62828',
                          }}>
                            {((mj!.agreement_rate ?? 0) * 100).toFixed(0)}%
                          </span>
                        </div>
                      )}
                    </div>

                    <table style={{ width: '100%', borderCollapse: 'collapse', background: '#fff', borderRadius: 8, overflow: 'hidden', boxShadow: '0 1px 3px rgba(0,0,0,0.08)' }}>
                      <thead>
                        <tr>
                          {colHeader('Metric')}
                          {colHeader('Gemini', 'primary judge')}
                          {showGroq && colHeader('Groq / Llama', evaluationResult.secondary_judge!.judge_name)}
                          {showGroq && colHeader('Consensus', 'average')}
                        </tr>
                      </thead>
                      <tbody>
                        {rows.map((row, i) => (
                          <tr key={row.label} style={{ background: i % 2 === 0 ? '#fff' : '#fafafa', borderBottom: '1px solid #f0f0f0' }}>
                            <td style={{ padding: '10px 14px', fontSize: 13, color: '#555', fontWeight: 500 }}>{row.label}</td>
                            <td style={{ padding: '10px 14px', textAlign: 'center', fontSize: 16, fontWeight: 700, color: colorFor(row.metric, row.primary) }}>
                              {pct(row.primary)}
                            </td>
                            {showGroq && (
                              <td style={{ padding: '10px 14px', textAlign: 'center', fontSize: 16, fontWeight: 700, color: colorFor(row.metric, row.secondary ?? 0) }}>
                                {row.secondary != null ? pct(row.secondary) : <span style={{ color: '#bbb', fontSize: 12 }}>—</span>}
                              </td>
                            )}
                            {showGroq && (
                              <td style={{ padding: '10px 14px', textAlign: 'center', fontSize: 16, fontWeight: 700, color: colorFor(row.metric, row.consensus ?? row.primary) }}>
                                {row.consensus != null ? pct(row.consensus) : pct(row.primary)}
                              </td>
                            )}
                          </tr>
                        ))}
                      </tbody>
                    </table>

                    {/* Claim counts */}
                    <div style={{ marginTop: 10, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                      {isCustomRubric && p.category_counts ? (
                        <>
                          <div style={{ padding: '6px 12px', borderRadius: 6, background: '#f5f5f5', fontSize: 12 }}>
                            <span style={{ color: '#888' }}>Total Claims: </span>
                            <span style={{ fontWeight: 700, color: '#555' }}>{p.total_sentences}</span>
                          </div>
                          {Object.entries(p.category_counts).map(([name, count]) => (
                            <div key={name} style={{ padding: '6px 12px', borderRadius: 6, background: '#f5f5f5', fontSize: 12 }}>
                              <span style={{ color: '#888' }}>{name.replace(/_/g, ' ')}: </span>
                              <span style={{ fontWeight: 700, color: '#333' }}>{count}</span>
                            </div>
                          ))}
                        </>
                      ) : (
                        [
                          { label: 'Total Claims', val: p.total_sentences, color: '#555' },
                          { label: 'Faithful', val: p.faithful_count, color: '#2e7d32' },
                          { label: 'Hallucinated', val: p.hallucination_count, color: '#c62828' },
                          { label: 'Inferred', val: p.inferred_count, color: '#1565c0' },
                          { label: 'Extrapolated', val: p.extrapolated_count, color: '#f57f17' },
                        ].map(({ label, val, color }) => (
                          <div key={label} style={{ padding: '6px 12px', borderRadius: 6, background: '#f5f5f5', fontSize: 12 }}>
                            <span style={{ color: '#888' }}>{label}: </span>
                            <span style={{ fontWeight: 700, color }}>{val}</span>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                );
              })()}

              {/* Detailed Results */}
              <details className="detailed-results">
                <summary>Detailed Sentence Analysis ({evaluationResult.sentence_evaluations?.length} sentences)</summary>
                {evaluationResult.sentence_evaluations && (
                  <div className="sentence-evaluations">
                    {evaluationResult.sentence_evaluations.map((evaluation) => (
                      <div key={evaluation.sentence_number} className={`sentence-evaluation ${evaluation.classification}`}>
                        <div className="sentence-header">
                          <span className="sentence-number">#{evaluation.sentence_number}</span>
                          <span className={`classification ${evaluation.classification}`}>
                            {evaluation.classification.toUpperCase()}
                          </span>
                        </div>
                        <div className="sentence-text">"{evaluation.sentence_text}"</div>
                        <div className="justification">
                          <strong>Justification:</strong> {evaluation.justification}
                        </div>
                        {evaluation.supporting_chunk !== "N/A" && (
                          <div className="supporting-chunk">
                            <strong>Supporting Evidence:</strong> "{evaluation.supporting_chunk}"
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </details>

              {/* LLM Cost Estimate */}
              {evaluationResult.cost_estimate && (
                <details className="cost-estimate-panel" open>
                  <summary>LLM Cost Estimate</summary>
                  <div className="cost-summary-row">
                    <div className="cost-metric">
                      <span className="cost-label">Total Tokens</span>
                      <span className="cost-value">{evaluationResult.cost_estimate.total_tokens.toLocaleString()}</span>
                    </div>
                    <div className="cost-metric">
                      <span className="cost-label">Input Tokens</span>
                      <span className="cost-value">{evaluationResult.cost_estimate.total_input_tokens.toLocaleString()}</span>
                    </div>
                    <div className="cost-metric">
                      <span className="cost-label">Output Tokens</span>
                      <span className="cost-value">{evaluationResult.cost_estimate.total_output_tokens.toLocaleString()}</span>
                    </div>
                    <div className="cost-metric">
                      <span className="cost-label">Estimated Cost</span>
                      <span className="cost-value cost-usd">${evaluationResult.cost_estimate.total_estimated_cost_usd.toFixed(4)}</span>
                    </div>
                  </div>
                  {evaluationResult.cost_estimate.llm_calls.length > 0 && (
                    <table className="cost-breakdown-table">
                      <thead>
                        <tr>
                          <th>Purpose</th>
                          <th>Model</th>
                          <th>Input</th>
                          <th>Output</th>
                          <th>Cost</th>
                        </tr>
                      </thead>
                      <tbody>
                        {evaluationResult.cost_estimate.llm_calls.map((call, idx) => (
                          <tr key={idx}>
                            <td>{call.purpose.replace(/_/g, ' ')}</td>
                            <td><span className={`provider-badge ${call.provider}`}>{call.model}</span></td>
                            <td>{call.input_tokens.toLocaleString()}</td>
                            <td>{call.output_tokens.toLocaleString()}</td>
                            <td>${call.estimated_cost_usd.toFixed(4)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </details>
              )}

              {/* Raw JSON for debugging (collapsible) */}
              <details className="raw-json">
                <summary>Raw JSON Response</summary>
                <pre>{JSON.stringify(evaluationResult, null, 2)}</pre>
              </details>
            </div>
          )}
        </section>

        <footer>
          <p>&copy; {new Date().getFullYear()} RAG Pipeline Evaluator</p>
        </footer>
      </div>

      {/* Save Report Modal */}
      {showSaveModal && (
        <div
          className="modal-overlay"
          onClick={() => setShowSaveModal(false)}
          onKeyDown={(e) => { if (e.key === 'Escape') setShowSaveModal(false); }}
        >
          <button
            className="modal-overlay-close"
            onClick={() => setShowSaveModal(false)}
            aria-label="Close modal"
            type="button"
          />
          <div
            className="modal-content"
            onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => e.stopPropagation()}
            ref={saveModalRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="save-modal-title"
            tabIndex={-1}
          >
            <div className="modal-header">
              <h2 id="save-modal-title">Save Evaluation Report</h2>
              <button 
                className="modal-close" 
                onClick={() => setShowSaveModal(false)}
                aria-label="Close modal"
              >
                ✕
              </button>
            </div>

            <form className="modal-form" onSubmit={(e) => {
              e.preventDefault();
              handleSubmitSaveReport();
            }}>
              <div className="form-group">
                <label htmlFor="report-name">
                  Report Name <span className="required">*</span>
                </label>
                <input
                  id="report-name"
                  type="text"
                  placeholder="Enter a name for this report"
                  value={reportFormData.name}
                  onChange={(e) => setReportFormData({ ...reportFormData, name: e.target.value })}
                  autoFocus
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="report-tags">
                  Tags <span className="optional">(optional)</span>
                </label>
                <input
                  id="report-tags"
                  type="text"
                  placeholder="e.g., production, customer-support, experiment-1"
                  value={reportFormData.tags}
                  onChange={(e) => setReportFormData({ ...reportFormData, tags: e.target.value })}
                />
                <small className="form-hint">Comma-separated values</small>
              </div>

              <div className="form-group">
                <label htmlFor="report-notes">
                  Notes <span className="optional">(optional)</span>
                </label>
                <textarea
                  id="report-notes"
                  rows={NOTES_TEXTAREA_ROWS}
                  placeholder="Add any additional notes or context..."
                  value={reportFormData.notes}
                  onChange={(e) => setReportFormData({ ...reportFormData, notes: e.target.value })}
                />
              </div>

              <div className="modal-actions">
                <button 
                  type="button" 
                  className="btn-cancel" 
                  onClick={() => setShowSaveModal(false)}
                >
                  Cancel
                </button>
                <button 
                  type="submit" 
                  className="btn-save"
                  disabled={!reportFormData.name.trim()}
                >
                  Save Report
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
