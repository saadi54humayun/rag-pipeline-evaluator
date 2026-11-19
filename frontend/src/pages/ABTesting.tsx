import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import "../styling/Home.css";

interface RAGConfigState {
  label: string;
  rag_source: string;
  top_k: number;
  alpha: number;
}

interface DeltaEntry {
  metric: string;
  config_a_value: number | null;
  config_b_value: number | null;
  delta: number | null;
  winner: string | null;
}

export default function ABTesting() {
  const navigate = useNavigate();
  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");

  const [query, setQuery] = useState("");
  const [runGeneration, setRunGeneration] = useState(true);
  const [k, setK] = useState(10);

  const [configA, setConfigA] = useState<RAGConfigState>({
    label: "Config A",
    rag_source: "hybrid",
    top_k: 5,
    alpha: 0.6,
  });
  const [configB, setConfigB] = useState<RAGConfigState>({
    label: "Config B",
    rag_source: "hybrid",
    top_k: 5,
    alpha: 0.3,
  });

  const [localRags, setLocalRags] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [logs, setLogs] = useState<any[]>([]);
  const [result, setResult] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadLocalRags();
  }, []);

  const loadLocalRags = async () => {
    try {
      const token = localStorage.getItem("token");
      const response = await fetch(`${apiBase}/api/v1/local-rag/list`, {
        headers: { "Authorization": token ? `Bearer ${token}` : "" },
      });
      if (response.ok) {
        const data = await response.json();
        setLocalRags(data.rags || []);
      }
    } catch (e) {
      console.warn("Failed to load local RAGs:", e);
    }
  };

  const runComparison = async () => {
    if (!query.trim()) {
      setError("Please enter a query.");
      return;
    }
    setError(null);
    setLogs([]);
    setResult(null);
    setLoading(true);

    try {
      const response = await fetch(`${apiBase}/api/v1/ab-test/run-comparison`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${localStorage.getItem("token") ?? ""}`,
        },
        body: JSON.stringify({
          query: query.trim(),
          config_a: { ...configA },
          config_b: { ...configB },
          run_generation: runGeneration,
          k,
        }),
      });

      if (!response.ok || !response.body) {
        const errBody = await response.clone().json().catch(() => ({}));
        console.error("A/B test 422 body:", JSON.stringify({ query: query.trim(), config_a: configA, config_b: configB, run_generation: runGeneration, k }, null, 2));
        console.error("A/B test error response:", errBody);
        setError(`Server error: ${response.status}`);
        setLoading(false);
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const parts = buffer.split("\n\n");
        buffer = parts.pop() || "";

        for (const part of parts) {
          const line = part.trim();
          if (!line) continue;
          const dataLine = line.split(/\n/).find((l) => l.startsWith("data:"));
          if (!dataLine) continue;
          const jsonText = dataLine.replace(/^data:\s*/, "");
          try {
            const evt = JSON.parse(jsonText);
            setLogs((s) => [...s, evt]);
            if (evt.step === "done" && evt.result) {
              setResult(evt.result);
            }
            if (evt.step === "error") {
              setError(evt.message);
            }
          } catch {
            // ignore non-json
          }
        }
      }
    } catch (err: any) {
      setError(err.message || "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const formatMetricName = (name: string) =>
    name
      .replace(/_/g, " ")
      .replace(/\b\w/g, (c) => c.toUpperCase())
      .replace("At K", "@K");

  const formatValue = (val: number | null) => {
    if (val === null || val === undefined) return "N/A";
    if (typeof val === "number" && val <= 1.01 && val >= 0) return `${(val * 100).toFixed(1)}%`;
    return val.toFixed ? val.toFixed(2) : String(val);
  };

  const renderConfigSelector = (
    config: RAGConfigState,
    setConfig: React.Dispatch<React.SetStateAction<RAGConfigState>>,
    label: string
  ) => (
    <div className="config-panel">
      <h4>{label}</h4>
      <div className="form-group">
        <label>Label</label>
        <input
          value={config.label}
          onChange={(e) => setConfig({ ...config, label: e.target.value })}
          placeholder="Config label"
        />
      </div>
      <div className="form-group">
        <label>RAG Source</label>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <label style={{ fontSize: 13, cursor: "pointer" }}>
            <input
              type="radio"
              name={`rag-source-${label}`}
              checked={config.rag_source === "hybrid"}
              onChange={() => setConfig({ ...config, rag_source: "hybrid" })}
            />{" "}
            Hybrid RAG
          </label>
          {/* BioRAGent temporarily disabled
          <label style={{ fontSize: 13, cursor: "pointer" }}>
            <input
              type="radio"
              name={`rag-source-${label}`}
              checked={config.rag_source === "bioragent"}
              onChange={() => setConfig({ ...config, rag_source: "bioragent" })}
            />{" "}
            BioRAGent
          </label>
          */}
          {localRags.map((rag: any) => (
            <label key={rag.name} style={{ fontSize: 13, cursor: "pointer" }}>
              <input
                type="radio"
                name={`rag-source-${label}`}
                checked={config.rag_source === rag.name}
                onChange={() => setConfig({ ...config, rag_source: rag.name })}
              />{" "}
              {rag.name} (Local)
            </label>
          ))}
        </div>
      </div>
      {config.rag_source !== "bioragent" && (
        <>
          <div className="form-group">
            <label>Top K</label>
            <input
              type="number"
              value={config.top_k}
              min={1}
              max={50}
              onChange={(e) => setConfig({ ...config, top_k: Number(e.target.value) || 5 })}
            />
          </div>
          <div className="form-group">
            <label>Alpha (BM25/Dense weight)</label>
            <input
              type="number"
              value={config.alpha}
              min={0}
              max={1}
              step={0.1}
              onChange={(e) => setConfig({ ...config, alpha: Number(e.target.value) || 0.6 })}
            />
          </div>
        </>
      )}
    </div>
  );

  const renderMetricRow = (d: DeltaEntry) => {
    const winnerA = d.winner === "config_a";
    const winnerB = d.winner === "config_b";
    const deltaColor = d.delta === null ? "#888" : d.delta > 0 ? "#27ae60" : d.delta < 0 ? "#e74c3c" : "#888";
    return (
      <tr key={d.metric}>
        <td style={{ fontWeight: 600, padding: "8px 12px" }}>{formatMetricName(d.metric)}</td>
        <td
          style={{
            padding: "8px 12px",
            textAlign: "center",
            fontWeight: winnerA ? 700 : 400,
            color: winnerA ? "#27ae60" : undefined,
          }}
        >
          {formatValue(d.config_a_value)}
          {winnerA && <span className="winner-badge">Winner</span>}
        </td>
        <td
          style={{
            padding: "8px 12px",
            textAlign: "center",
            fontWeight: winnerB ? 700 : 400,
            color: winnerB ? "#27ae60" : undefined,
          }}
        >
          {formatValue(d.config_b_value)}
          {winnerB && <span className="winner-badge">Winner</span>}
        </td>
        <td style={{ padding: "8px 12px", textAlign: "center", color: deltaColor, fontWeight: 600 }}>
          {d.delta !== null ? (d.delta > 0 ? "+" : "") + formatValue(d.delta) : "N/A"}
        </td>
      </tr>
    );
  };

  return (
    <div className="home-container">
      <div className="main-content" style={{ maxWidth: 1100 }}>
        <header className="results-header">
          <h2>A/B Comparison Testing</h2>
          <button onClick={() => navigate("/home")}>Back to Home</button>
        </header>

        {/* Query input */}
        <section style={{ marginBottom: 20 }}>
          <div className="form-group">
            <label>Query</label>
            <textarea
              rows={2}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Enter a query to compare across two RAG configs..."
            />
          </div>
          <div style={{ display: "flex", gap: 16, alignItems: "center", marginTop: 8 }}>
            <label style={{ fontSize: 13 }}>
              <input
                type="checkbox"
                checked={runGeneration}
                onChange={(e) => setRunGeneration(e.target.checked)}
              />{" "}
              Also run generation (faithfulness) evaluation
            </label>
            <label style={{ fontSize: 13 }}>
              Eval K:{" "}
              <input
                type="number"
                value={k}
                min={1}
                max={100}
                style={{ width: 60 }}
                onChange={(e) => setK(Number(e.target.value) || 10)}
              />
            </label>
          </div>
        </section>

        {/* Dual config selectors */}
        <div className="comparison-container">
          {renderConfigSelector(configA, setConfigA, "Config A")}
          <div className="comparison-divider">VS</div>
          {renderConfigSelector(configB, setConfigB, "Config B")}
        </div>

        <div style={{ textAlign: "center", marginTop: 16, marginBottom: 20 }}>
          <button
            className="evaluation-card-button test"
            onClick={runComparison}
            disabled={loading || !query.trim()}
            style={{ minWidth: 220 }}
          >
            {loading ? "Running Comparison..." : "Run A/B Comparison"}
          </button>
        </div>

        {error && (
          <div style={{ color: "#b00020", padding: 12, background: "#fff", borderRadius: 6, marginBottom: 16 }}>
            {error}
          </div>
        )}

        {/* Progress logs */}
        {logs.length > 0 && (
          <details open={!result} style={{ marginBottom: 16 }}>
            <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 14 }}>
              Progress ({logs.length} events)
            </summary>
            <div
              style={{
                maxHeight: 200,
                overflow: "auto",
                background: "#1a1a2e",
                color: "#e0e0e0",
                borderRadius: 8,
                padding: 12,
                fontSize: 12,
                fontFamily: "monospace",
                marginTop: 8,
              }}
            >
              {logs.map((log, i) => (
                <div key={i} style={{ marginBottom: 4 }}>
                  <span style={{ color: "#4fc3f7" }}>[{log.step}]</span> {log.message}
                </div>
              ))}
            </div>
          </details>
        )}

        {/* Results */}
        {result && (
          <div>
            {/* Delta comparison table */}
            {result.delta_summary && result.delta_summary.length > 0 && (
              <div style={{ marginBottom: 24 }}>
                <h3>Metric Comparison</h3>
                <table
                  style={{
                    width: "100%",
                    borderCollapse: "collapse",
                    background: "#fff",
                    borderRadius: 8,
                    overflow: "hidden",
                    boxShadow: "0 1px 3px rgba(0,0,0,0.08)",
                  }}
                >
                  <thead>
                    <tr style={{ background: "#fafafa", borderBottom: "2px solid #e0e0e0" }}>
                      <th style={{ padding: "10px 12px", textAlign: "left" }}>Metric</th>
                      <th style={{ padding: "10px 12px", textAlign: "center" }}>
                        {result.config_a_result?.config?.label || "Config A"}
                      </th>
                      <th style={{ padding: "10px 12px", textAlign: "center" }}>
                        {result.config_b_result?.config?.label || "Config B"}
                      </th>
                      <th style={{ padding: "10px 12px", textAlign: "center" }}>Delta</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.delta_summary.map((d: DeltaEntry) => renderMetricRow(d))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Side-by-side detailed results */}
            <div className="comparison-container" style={{ alignItems: "flex-start" }}>
              {/* Config A details */}
              {result.config_a_result && (
                <div className="config-panel" style={{ flex: 1 }}>
                  <h4>{result.config_a_result.config?.label || "Config A"} Details</h4>
                  <div style={{ fontSize: 12, color: "#888", marginBottom: 8 }}>
                    Source: {result.config_a_result.config?.rag_source} | K: {result.config_a_result.config?.top_k} | Alpha: {result.config_a_result.config?.alpha}
                  </div>

                  {result.config_a_result.llm_answer && (
                    <details style={{ marginBottom: 8 }}>
                      <summary style={{ cursor: "pointer", fontSize: 13, fontWeight: 600 }}>LLM Answer</summary>
                      <p style={{ fontSize: 13, padding: 8, background: "#f9f9f9", borderRadius: 6 }}>
                        {result.config_a_result.llm_answer}
                      </p>
                    </details>
                  )}

                  {result.config_a_result.retrieved_chunks_analysis && (
                    <details style={{ marginBottom: 8 }}>
                      <summary style={{ cursor: "pointer", fontSize: 13, fontWeight: 600 }}>
                        Retrieved Chunks ({result.config_a_result.retrieved_chunks_analysis.length})
                      </summary>
                      <div style={{ maxHeight: 300, overflow: "auto", marginTop: 8 }}>
                        {result.config_a_result.retrieved_chunks_analysis.map((c: any, i: number) => (
                          <div
                            key={i}
                            style={{
                              padding: 8,
                              marginBottom: 6,
                              borderRadius: 6,
                              borderLeft: `3px solid ${c.is_relevant ? "#27ae60" : "#e74c3c"}`,
                              background: "#f9f9f9",
                              fontSize: 12,
                            }}
                          >
                            <div style={{ display: "flex", gap: 8, marginBottom: 4 }}>
                              <span style={{ fontWeight: 700 }}>#{c.chunk_number}</span>
                              <span
                                style={{
                                  padding: "1px 6px",
                                  borderRadius: 4,
                                  fontSize: 10,
                                  fontWeight: 700,
                                  background: c.is_relevant ? "#d4edda" : "#f8d7da",
                                  color: c.is_relevant ? "#155724" : "#721c24",
                                }}
                              >
                                {c.is_relevant ? "RELEVANT" : "NOISE"}
                              </span>
                              {c.noise_type && (
                                <span className={`noise-badge ${c.noise_type.replace(/_/g, "-")}`}>
                                  {c.noise_type.replace(/_/g, " ")}
                                </span>
                              )}
                            </div>
                            <div style={{ lineHeight: 1.4 }}>
                              {c.chunk_text.length > 200 ? c.chunk_text.slice(0, 200) + "..." : c.chunk_text}
                            </div>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}

                  {result.config_a_result.sentence_evaluations && (
                    <details>
                      <summary style={{ cursor: "pointer", fontSize: 13, fontWeight: 600 }}>
                        Sentence Evaluations ({result.config_a_result.sentence_evaluations.length})
                      </summary>
                      <div style={{ maxHeight: 300, overflow: "auto", marginTop: 8 }}>
                        {result.config_a_result.sentence_evaluations.map((s: any, i: number) => (
                          <div
                            key={i}
                            className={`sentence-evaluation ${s.classification}`}
                            style={{ fontSize: 12, padding: 8, marginBottom: 4 }}
                          >
                            <span className={`classification ${s.classification}`}>
                              {s.classification?.toUpperCase()}
                            </span>{" "}
                            "{s.sentence_text}"
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
              )}

              <div className="comparison-divider" style={{ alignSelf: "center" }}>VS</div>

              {/* Config B details */}
              {result.config_b_result && (
                <div className="config-panel" style={{ flex: 1 }}>
                  <h4>{result.config_b_result.config?.label || "Config B"} Details</h4>
                  <div style={{ fontSize: 12, color: "#888", marginBottom: 8 }}>
                    Source: {result.config_b_result.config?.rag_source} | K: {result.config_b_result.config?.top_k} | Alpha: {result.config_b_result.config?.alpha}
                  </div>

                  {result.config_b_result.llm_answer && (
                    <details style={{ marginBottom: 8 }}>
                      <summary style={{ cursor: "pointer", fontSize: 13, fontWeight: 600 }}>LLM Answer</summary>
                      <p style={{ fontSize: 13, padding: 8, background: "#f9f9f9", borderRadius: 6 }}>
                        {result.config_b_result.llm_answer}
                      </p>
                    </details>
                  )}

                  {result.config_b_result.retrieved_chunks_analysis && (
                    <details style={{ marginBottom: 8 }}>
                      <summary style={{ cursor: "pointer", fontSize: 13, fontWeight: 600 }}>
                        Retrieved Chunks ({result.config_b_result.retrieved_chunks_analysis.length})
                      </summary>
                      <div style={{ maxHeight: 300, overflow: "auto", marginTop: 8 }}>
                        {result.config_b_result.retrieved_chunks_analysis.map((c: any, i: number) => (
                          <div
                            key={i}
                            style={{
                              padding: 8,
                              marginBottom: 6,
                              borderRadius: 6,
                              borderLeft: `3px solid ${c.is_relevant ? "#27ae60" : "#e74c3c"}`,
                              background: "#f9f9f9",
                              fontSize: 12,
                            }}
                          >
                            <div style={{ display: "flex", gap: 8, marginBottom: 4 }}>
                              <span style={{ fontWeight: 700 }}>#{c.chunk_number}</span>
                              <span
                                style={{
                                  padding: "1px 6px",
                                  borderRadius: 4,
                                  fontSize: 10,
                                  fontWeight: 700,
                                  background: c.is_relevant ? "#d4edda" : "#f8d7da",
                                  color: c.is_relevant ? "#155724" : "#721c24",
                                }}
                              >
                                {c.is_relevant ? "RELEVANT" : "NOISE"}
                              </span>
                              {c.noise_type && (
                                <span className={`noise-badge ${c.noise_type.replace(/_/g, "-")}`}>
                                  {c.noise_type.replace(/_/g, " ")}
                                </span>
                              )}
                            </div>
                            <div style={{ lineHeight: 1.4 }}>
                              {c.chunk_text.length > 200 ? c.chunk_text.slice(0, 200) + "..." : c.chunk_text}
                            </div>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}

                  {result.config_b_result.sentence_evaluations && (
                    <details>
                      <summary style={{ cursor: "pointer", fontSize: 13, fontWeight: 600 }}>
                        Sentence Evaluations ({result.config_b_result.sentence_evaluations.length})
                      </summary>
                      <div style={{ maxHeight: 300, overflow: "auto", marginTop: 8 }}>
                        {result.config_b_result.sentence_evaluations.map((s: any, i: number) => (
                          <div
                            key={i}
                            className={`sentence-evaluation ${s.classification}`}
                            style={{ fontSize: 12, padding: 8, marginBottom: 4 }}
                          >
                            <span className={`classification ${s.classification}`}>
                              {s.classification?.toUpperCase()}
                            </span>{" "}
                            "{s.sentence_text}"
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
              )}
            </div>

            {/* Cost estimate */}
            {result.total_cost_estimate && (
              <details className="cost-estimate-panel" style={{ marginTop: 16 }}>
                <summary>Total LLM Cost Estimate</summary>
                <div className="cost-summary-row">
                  <div className="cost-metric">
                    <span className="cost-label">Total Tokens</span>
                    <span className="cost-value">{result.total_cost_estimate.total_tokens.toLocaleString()}</span>
                  </div>
                  <div className="cost-metric">
                    <span className="cost-label">Estimated Cost</span>
                    <span className="cost-value cost-usd">${result.total_cost_estimate.total_estimated_cost_usd.toFixed(4)}</span>
                  </div>
                </div>
                {result.total_cost_estimate.llm_calls?.length > 0 && (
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
                      {result.total_cost_estimate.llm_calls.map((call: any, idx: number) => (
                        <tr key={idx}>
                          <td>{call.purpose.replace(/_/g, " ")}</td>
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

            {/* Raw JSON */}
            <details className="raw-json" style={{ marginTop: 16 }}>
              <summary>Raw JSON Response</summary>
              <pre>{JSON.stringify(result, null, 2)}</pre>
            </details>
          </div>
        )}

        <footer>
          <p>&copy; {new Date().getFullYear()} RAG Pipeline Evaluator</p>
        </footer>
      </div>
    </div>
  );
}
