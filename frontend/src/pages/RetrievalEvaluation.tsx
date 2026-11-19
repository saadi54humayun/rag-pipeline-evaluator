import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import * as pdfjsLib from "pdfjs-dist";
import pdfWorkerSrc from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import "../styling/Home.css";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerSrc;

interface NoiseMetrics {
  noise_rate: number;
  signal_to_noise_ratio: number;
  noise_distribution: Record<string, number>;
  noise_distribution_pct: Record<string, number>;
  total_noise_chunks: number;
  total_signal_chunks: number;
}

interface RetrievalMetrics {
  recall_at_k: number;
  precision_at_k: number;
  k: number;
  relevant_chunks_found: number;
  total_ground_truth_chunks: number;
  total_retrieved_chunks: number;
  noise_metrics?: NoiseMetrics;
}

interface QueryVariation {
  original_query: string;
  variations: string[];
}

interface GroundTruthChunk {
  chunk_text: string;
  relevance_score: number;
  source_queries: string[];
  llm_verification: boolean;
  verification_justification?: string;
  origin?: string | null;
}

interface RetrievalEvaluationResult {
  status: string;
  metrics?: RetrievalMetrics;
  query_variations?: QueryVariation;
  ground_truth_collection?: GroundTruthChunk[];
  retrieved_chunks_analysis?: Array<{
    chunk_number: number;
    chunk_text: string;
    is_relevant: boolean;
    in_ground_truth: boolean;
    status: string;
    noise_type?: string | null;
    noise_justification?: string | null;
  }>;
  coverage_warnings?: string[] | null;
  processing_details?: {
    num_variations_generated: number;
    ground_truth_size: number;
    chunks_evaluated: number;
    corpus_chunks_supplied?: number;
    ground_truth_from_corpus_only?: number;
  };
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
  error?: string;
}

interface ChunkAnnotation {
  chunk_number: number;
  chunk_text: string;
  relevance: string;
  notes: string;
}

export default function RetrievalEvaluation() {
  const navigate = useNavigate();
  const [evaluationResult, setEvaluationResult] = useState<RetrievalEvaluationResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [k, setK] = useState<number>(10);

  // Annotation state
  const [annotations, setAnnotations] = useState<Map<number, ChunkAnnotation>>(new Map());
  const [activeAnnotation, setActiveAnnotation] = useState<number | null>(null);
  const [recalculatedMetrics, setRecalculatedMetrics] = useState<any | null>(null);
  const [isRecalculating, setIsRecalculating] = useState(false);

  // RAG source selector ("manual" = paste context; otherwise scrape that source)
  const [ragSource, setRagSource] = useState<string>("manual");
  const [hybridTopK, setHybridTopK] = useState<number>(5);
  const [hybridAlpha, setHybridAlpha] = useState<number>(0.6);

  // Corpus state (controlled so PDF extraction can populate it)
  const [corpusText, setCorpusText] = useState<string>("");
  const [pdfStatus, setPdfStatus] = useState<string | null>(null);
  const [pdfExtracting, setPdfExtracting] = useState<boolean>(false);
  const pdfInputRef = useRef<HTMLInputElement | null>(null);

  // Local RAG management state
  const [localRags, setLocalRags] = useState<any[]>([]);
  const [showAddLocalRagModal, setShowAddLocalRagModal] = useState(false);
  const [newLocalRagName, setNewLocalRagName] = useState("");
  const [newLocalRagPort, setNewLocalRagPort] = useState<number | "">(8001);
  const [newLocalRagDescription, setNewLocalRagDescription] = useState("");
  const [addingLocalRag, setAddingLocalRag] = useState(false);
  const [addLocalRagError, setAddLocalRagError] = useState<string | null>(null);

  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");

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

  const handleAddLocalRag = async () => {
    setAddLocalRagError(null);
    if (!newLocalRagName.trim()) {
      setAddLocalRagError("RAG name is required");
      return;
    }
    if (!newLocalRagPort || newLocalRagPort < 1 || newLocalRagPort > 65535) {
      setAddLocalRagError("Port must be between 1 and 65535");
      return;
    }
    setAddingLocalRag(true);
    try {
      const response = await fetch(`${apiBase}/api/v1/local-rag/add`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${localStorage.getItem("token") ?? ""}`,
        },
        body: JSON.stringify({
          name: newLocalRagName.trim(),
          port: parseInt(newLocalRagPort.toString()),
          description: newLocalRagDescription.trim(),
        }),
      });
      const data = await response.json();
      if (!response.ok || !data.success) {
        setAddLocalRagError(data.error || "Failed to add local RAG");
        return;
      }
      setNewLocalRagName("");
      setNewLocalRagPort(8001);
      setNewLocalRagDescription("");
      setShowAddLocalRagModal(false);
      await loadLocalRags();
    } catch (e: any) {
      setAddLocalRagError(e.message || "Failed to add local RAG");
    } finally {
      setAddingLocalRag(false);
    }
  };

  const handleDeleteLocalRag = async (ragId: string) => {
    if (!window.confirm(`Are you sure you want to delete the local RAG '${ragId}'?`)) return;
    try {
      const response = await fetch(`${apiBase}/api/v1/local-rag/${ragId}`, {
        method: "DELETE",
        headers: { "Authorization": `Bearer ${localStorage.getItem("token") ?? ""}` },
      });
      if (response.ok) {
        await loadLocalRags();
        if (ragSource === ragId) setRagSource("manual");
      }
    } catch (e) {
      console.error("Failed to delete local RAG:", e);
    }
  };

  const handlePdfUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
      setPdfStatus("Not a PDF file.");
      return;
    }
    setPdfExtracting(true);
    setPdfStatus(`Reading ${file.name}…`);
    try {
      const buf = await file.arrayBuffer();
      const doc = await pdfjsLib.getDocument({ data: buf }).promise;
      const pageTexts: string[] = [];
      for (let i = 1; i <= doc.numPages; i++) {
        const page = await doc.getPage(i);
        const content = await page.getTextContent();
        const strs = content.items.map((it: any) => (typeof it.str === "string" ? it.str : "")).filter(Boolean);
        pageTexts.push(strs.join(" "));
        setPdfStatus(`Extracting page ${i} of ${doc.numPages}…`);
      }
      const joined = pageTexts.join("\n\n").trim();
      if (!joined) {
        setPdfStatus(`No text found in ${file.name}. It may be a scanned/image-only PDF — OCR required.`);
        return;
      }
      setCorpusText(joined);
      setPdfStatus(`Extracted ${doc.numPages} page${doc.numPages === 1 ? "" : "s"}, ${joined.length.toLocaleString()} characters from ${file.name}.`);
    } catch (e: any) {
      console.error("PDF extraction failed:", e);
      setPdfStatus(`Failed to extract PDF: ${e?.message || String(e)}`);
    } finally {
      setPdfExtracting(false);
      if (pdfInputRef.current) pdfInputRef.current.value = "";
    }
  };

  const prefetchFromRag = async (trimmedQuery: string, token: string | null): Promise<{ context: string; chunks: any[] }> => {
    if (ragSource === "manual") return { context: "", chunks: [] };
    const headers = {
      "Content-Type": "application/json",
      "Authorization": token ? `Bearer ${token}` : "",
    };
    if (ragSource === "hybrid") {
      const r = await fetch(`${apiBase}/api/v1/retrieval/get-hybrid-rag-chunks`, {
        method: "POST",
        headers,
        body: JSON.stringify({ query: trimmedQuery, top_k: hybridTopK, alpha: hybridAlpha }),
      });
      if (!r.ok) throw new Error(`Hybrid RAG fetch failed: ${r.statusText}`);
      const d = await r.json();
      return { context: d.context || "", chunks: d.chunks || [] };
    }
    if (ragSource === "bioragent") {
      // BioRAGent scraping happens server-side inside /evaluate-retrieval when
      // context is empty and rag_source === "bioragent". No client pre-fetch.
      return { context: "", chunks: [] };
    }
    // Local RAG
    const r = await fetch(`${apiBase}/api/v1/retrieval/get-local-rag-chunks`, {
      method: "POST",
      headers,
      body: JSON.stringify({ query: trimmedQuery, rag_id: ragSource, top_k: hybridTopK, alpha: hybridAlpha }),
    });
    if (!r.ok) throw new Error(`Local RAG '${ragSource}' fetch failed: ${r.statusText}`);
    const d = await r.json();
    return { context: d.context || "", chunks: d.chunks || [] };
  };

  // --- Handle Retrieval Evaluation ---
  const handleEvaluation = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsLoading(true);
    setEvaluationResult(null);

    const formData = new FormData(event.currentTarget);
    const query = formData.get("query") as string;
    const pastedContext = (formData.get("context") as string) || "";
    const corpus = corpusText;

    try {
      if (!query.trim()) {
        alert("Please provide a query.");
        setIsLoading(false);
        return;
      }

      if (ragSource === "manual" && !pastedContext.trim()) {
        alert("Please paste retrieved context, or pick a RAG source to fetch it automatically.");
        setIsLoading(false);
        return;
      }

      const token = localStorage.getItem("token");

      // If a live RAG source is selected, pre-fetch context + scored chunks.
      let contextToSend = pastedContext.trim();
      let chunksWithScores: any[] = [];
      if (ragSource !== "manual") {
        try {
          const pre = await prefetchFromRag(query.trim(), token);
          if (pre.context) contextToSend = pre.context;
          chunksWithScores = pre.chunks;
        } catch (e: any) {
          alert(e?.message || "Failed to pre-fetch context from selected RAG.");
          setIsLoading(false);
          return;
        }
      }

      const body: Record<string, unknown> = {
        query: query.trim(),
        context: contextToSend,
        k: k,
        rag_source: ragSource === "manual" ? null : ragSource,
      };
      if (chunksWithScores.length > 0) body.chunks_with_scores = chunksWithScores;
      if (corpus.trim()) {
        body.corpus_source = corpus.trim();
        // Corpus mode — independent ground-truth source. Nulling rag_source
        // tells the backend not to re-scrape variations from a live RAG.
        if (ragSource === "manual") body.rag_source = null;
      }
      const response = await fetch(`${apiBase}/api/v1/retrieval/evaluate-retrieval`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": token ? `Bearer ${token}` : "",
        },
        body: JSON.stringify(body),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
      }

      const result: RetrievalEvaluationResult = await response.json();
      setEvaluationResult(result);

    } catch (err) {
      console.error("Error during retrieval evaluation:", err);
      const errorMsg = err instanceof Error ? err.message : 'Unknown error occurred';
      alert(errorMsg);
      setEvaluationResult(null);
    } finally {
      setIsLoading(false);
    }
  };

  // --- Annotation helpers ---
  const setAnnotation = (chunkNum: number, chunkText: string, relevance: string, notes: string) => {
    const updated = new Map(annotations);
    updated.set(chunkNum, { chunk_number: chunkNum, chunk_text: chunkText, relevance, notes });
    setAnnotations(updated);
    setRecalculatedMetrics(null);
  };

  const removeAnnotation = (chunkNum: number) => {
    const updated = new Map(annotations);
    updated.delete(chunkNum);
    setAnnotations(updated);
    setRecalculatedMetrics(null);
  };

  const handleRecalculate = async () => {
    if (annotations.size === 0 || !evaluationResult?.retrieved_chunks_analysis) return;
    setIsRecalculating(true);
    try {
      const token = localStorage.getItem("token");
      const response = await fetch(`${apiBase}/api/v1/annotations/recalculate`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": token ? `Bearer ${token}` : "",
        },
        body: JSON.stringify({
          query: evaluationResult.query_variations?.original_query || "",
          k: k,
          original_chunks_analysis: evaluationResult.retrieved_chunks_analysis,
          annotations: Array.from(annotations.values()),
          chunks_with_scores: null,
        }),
      });
      if (response.ok) {
        const result = await response.json();
        setRecalculatedMetrics(result);
      }
    } catch (err) {
      console.error("Recalculate failed:", err);
    } finally {
      setIsRecalculating(false);
    }
  };

  // --- Logout ---
  const handleLogout = () => {
    localStorage.removeItem("token");
    alert("You have been logged out.");
    navigate("/");
  };

  return (
    <div className="home-container">
      <div className="home-content">
        {/* Account Settings and Logout Buttons - Top Right */}
        <div className="account-actions">
          <button onClick={() => navigate("/my-reports")}>My Reports</button>
          <button onClick={() => navigate("/account-settings")}>Account Settings</button>
          <button onClick={handleLogout} className="logout-button">Log Out</button>
        </div>

        <header>
          <h1>Retrieval Evaluation</h1>
          <p>Evaluate the quality of your RAG system's retrieval component</p>
          <button onClick={() => navigate("/home")} className="back-button">← Back to Dashboard</button>
        </header>

        {/* Retrieval Evaluation Explanation */}
        <section className="evaluation-info">
          <h3>How It Works</h3>
          <ol>
            <li><strong>Query Expansion:</strong> Your query is expanded into 10-15 variations</li>
            <li><strong>Ground Truth Building:</strong> Retrieved chunks are verified for relevance using LLM-as-a-judge</li>
            <li><strong>Metrics Calculation:</strong> Recall@K and Precision@K are calculated</li>
          </ol>
          <div className="metrics-explanation">
            <p><strong>Recall@K:</strong> How much of the relevant information was retrieved (coverage)</p>
            <p><strong>Precision@K:</strong> How clean the results are (accuracy)</p>
          </div>
        </section>

        {/* Retrieval Evaluation Form */}
        <section>
          <h2>Enter Evaluation Details</h2>

          {/* RAG Source Selector */}
          <div style={{ marginBottom: 20, padding: 16, background: '#f0f4ff', borderRadius: 8, border: '1px solid #d0d9ff' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
              <span style={{ fontWeight: 600, fontSize: 14 }}>RAG Sources:</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 16, marginBottom: 12, flexWrap: 'wrap' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
                <input type="radio" name="rretrSource" value="manual" checked={ragSource === "manual"} onChange={() => setRagSource("manual")} />
                <span>Manual (paste context below)</span>
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
                <input type="radio" name="rretrSource" value="hybrid" checked={ragSource === "hybrid"} onChange={() => setRagSource("hybrid")} />
                <span>Hybrid RAG (Local)</span>
              </label>
              {/* BioRAGent temporarily disabled
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
                <input type="radio" name="rretrSource" value="bioragent" checked={ragSource === "bioragent"} onChange={() => setRagSource("bioragent")} />
                <span>BioRAGent</span>
              </label>
              */}
            </div>

            {localRags.length > 0 && (
              <div style={{ marginBottom: 12, padding: 12, background: '#fff', borderRadius: 6, border: '1px solid #e0e0e0' }}>
                <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8, color: '#666' }}>Local RAGs:</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {localRags.map(rag => (
                    <div key={rag.name} style={{ display: 'flex', alignItems: 'center', gap: 8, justifyContent: 'space-between', padding: 8, background: '#fafafa', borderRadius: 4 }}>
                      <label style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer', flex: 1 }}>
                        <input type="radio" name="rretrSource" value={rag.name} checked={ragSource === rag.name} onChange={() => setRagSource(rag.name)} />
                        <span style={{ fontSize: 13 }}>
                          {rag.name}
                          {rag.description && <span style={{ fontSize: 11, color: '#888', marginLeft: 8 }}>({rag.description})</span>}
                        </span>
                      </label>
                      <button
                        type="button"
                        onClick={() => handleDeleteLocalRag(rag.name)}
                        style={{ background: '#ffebee', border: '1px solid #ffcdd2', color: '#c62828', padding: '4px 8px', borderRadius: 4, cursor: 'pointer', fontSize: 11 }}
                      >
                        Delete
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={() => setShowAddLocalRagModal(true)}
              style={{ background: '#e3f2fd', border: '1px solid #bbdefb', color: '#1565c0', padding: '8px 12px', borderRadius: 6, cursor: 'pointer', fontWeight: 500, fontSize: 13, marginBottom: 8 }}
            >
              + Add Local RAG
            </button>

            {(ragSource === "hybrid" || (ragSource !== "bioragent" && ragSource !== "hybrid" && ragSource !== "manual")) && (
              <div style={{ display: 'flex', gap: 16, marginTop: 12, flexWrap: 'wrap' }}>
                <label style={{ fontSize: 13, display: 'flex', alignItems: 'center', gap: 6 }}>
                  Top-K:
                  <input type="number" min={1} max={20} value={hybridTopK} onChange={e => setHybridTopK(Number(e.target.value))}
                    style={{ width: 56, padding: '2px 6px', borderRadius: 4, border: '1px solid #ccc' }} />
                </label>
                <label style={{ fontSize: 13, display: 'flex', alignItems: 'center', gap: 6 }}>
                  Alpha (BM25 weight):
                  <input type="number" min={0} max={1} step={0.1} value={hybridAlpha} onChange={e => setHybridAlpha(Number(e.target.value))}
                    style={{ width: 64, padding: '2px 6px', borderRadius: 4, border: '1px solid #ccc' }} />
                </label>
              </div>
            )}
          </div>

          <form onSubmit={handleEvaluation}>
            <label>
              Original Query:
              {' '}
              <textarea
                placeholder="Enter your original query here..."
                name="query"
                rows={2}
                required
                disabled={isLoading}
              />
            </label>

            <label>
              Retrieved Context{ragSource === "manual" ? "" : " (optional — will be fetched from the selected RAG)"}:
              {' '}
              <textarea
                placeholder={ragSource === "manual"
                  ? "Enter the retrieved chunks here, one per line..."
                  : "Leave blank to let the selected RAG provide chunks automatically."}
                name="context"
                rows={10}
                required={ragSource === "manual"}
                disabled={isLoading}
              />
              <small className="context-hint">
                <strong>Enter each retrieved chunk on a separate line.</strong> Ignored when a live RAG source is selected unless you want to override it.
              </small>
            </label>

            <label>
              Source Corpus (optional):
              {' '}
              <textarea
                placeholder="Paste the underlying documents here, or upload a PDF below. An independent retriever will surface ground-truth candidates the RAG may have missed..."
                name="corpus"
                rows={6}
                value={corpusText}
                onChange={(e) => setCorpusText(e.target.value)}
                disabled={isLoading || pdfExtracting}
              />
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 6, flexWrap: 'wrap' }}>
                <input
                  ref={pdfInputRef}
                  type="file"
                  accept="application/pdf,.pdf"
                  onChange={handlePdfUpload}
                  disabled={isLoading || pdfExtracting}
                  style={{ fontSize: 12 }}
                />
                {corpusText && (
                  <button
                    type="button"
                    onClick={() => { setCorpusText(""); setPdfStatus(null); }}
                    disabled={isLoading || pdfExtracting}
                    style={{ padding: '4px 10px', fontSize: 12, background: '#eee', color: '#333', border: '1px solid #ccc', borderRadius: 4, cursor: 'pointer' }}
                  >
                    Clear corpus
                  </button>
                )}
                {pdfStatus && (
                  <span style={{ fontSize: 12, color: pdfStatus.startsWith('Failed') || pdfStatus.startsWith('No text') ? '#b00020' : '#2e7d32' }}>
                    {pdfStatus}
                  </span>
                )}
              </div>
              <small className="context-hint">
                When provided, the evaluator runs a BM25 retriever over this corpus to surface recall misses the RAG under test cannot detect on its own. PDF upload extracts text client-side — scanned/image-only PDFs need OCR and won't work here.
              </small>
            </label>

            <label>
              Top-K Value:
              {' '}
              <input
                type="number"
                value={k}
                onChange={(e) => setK(parseInt(e.target.value))}
                min="1"
                max="100"
                disabled={isLoading}
                className="k-input"
              />
              <small className="context-hint">
                Number of top chunks to evaluate (typically 5-10)
              </small>
            </label>

            <button type="submit" disabled={isLoading}>
              {isLoading ? "Evaluating..." : "Evaluate Retrieval Quality"}
            </button>
          </form>

          {/* --- Evaluation Results --- */}
          {evaluationResult?.status === "success" && evaluationResult.metrics && (
            <div className="evaluation-results">
              <h3>Retrieval Evaluation Results</h3>

              {evaluationResult.coverage_warnings && evaluationResult.coverage_warnings.length > 0 && (
                <div
                  style={{
                    background: '#fff7e6',
                    border: '1px solid #ffcf7a',
                    borderRadius: 8,
                    padding: '12px 16px',
                    margin: '12px 0',
                  }}
                >
                  <strong style={{ color: '#8a5a00' }}>Coverage caveats:</strong>
                  <ul style={{ margin: '6px 0 0 20px', color: '#5a3e00' }}>
                    {evaluationResult.coverage_warnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Main Metrics */}
              <div className="retrieval-metrics">
                <h4>Retrieval Metrics</h4>
                <div className="metrics-grid">
                  <div className="metric large">
                    <span className="metric-label">Recall@{evaluationResult.metrics.k}:</span>
                    <span className="metric-value recall">
                      {(evaluationResult.metrics.recall_at_k * 100).toFixed(1)}%
                    </span>
                    <small>{evaluationResult.metrics.relevant_chunks_found} / {evaluationResult.metrics.total_ground_truth_chunks} relevant chunks found</small>
                  </div>
                  <div className="metric large">
                    <span className="metric-label">Precision@{evaluationResult.metrics.k}:</span>
                    <span className="metric-value precision">
                      {(evaluationResult.metrics.precision_at_k * 100).toFixed(1)}%
                    </span>
                    <small>{evaluationResult.metrics.relevant_chunks_found} / {evaluationResult.metrics.total_retrieved_chunks} retrieved are relevant</small>
                  </div>
                </div>
              </div>

              {/* Noise Detection Metrics */}
              {evaluationResult.metrics.noise_metrics && (
                <div className="noise-metrics-panel">
                  <h4>Noise Detection</h4>
                  <div className="metrics-grid">
                    <div className="metric large">
                      <span className="metric-label">Noise Rate:</span>
                      <span className={`metric-value ${
                        evaluationResult.metrics.noise_metrics.noise_rate < 0.2 ? 'recall' :
                        evaluationResult.metrics.noise_metrics.noise_rate < 0.5 ? 'precision' : 'noise-high'
                      }`}>
                        {(evaluationResult.metrics.noise_metrics.noise_rate * 100).toFixed(1)}%
                      </span>
                      <small>{evaluationResult.metrics.noise_metrics.total_noise_chunks} noise / {evaluationResult.metrics.noise_metrics.total_noise_chunks + evaluationResult.metrics.noise_metrics.total_signal_chunks} total chunks</small>
                    </div>
                    <div className="metric large">
                      <span className="metric-label">Signal-to-Noise Ratio:</span>
                      <span className="metric-value recall">
                        {evaluationResult.metrics.noise_metrics.signal_to_noise_ratio >= 99
                          ? "Perfect (no noise)"
                          : evaluationResult.metrics.noise_metrics.signal_to_noise_ratio.toFixed(2)}
                      </span>
                      <small>{evaluationResult.metrics.noise_metrics.total_signal_chunks} signal / {evaluationResult.metrics.noise_metrics.total_noise_chunks} noise</small>
                    </div>
                  </div>
                  {Object.keys(evaluationResult.metrics.noise_metrics.noise_distribution).length > 0 && (
                    <div className="noise-distribution">
                      <h5>Noise Type Breakdown</h5>
                      <div className="noise-type-list">
                        {Object.entries(evaluationResult.metrics.noise_metrics.noise_distribution).map(([type, count]) => (
                          <div key={type} className="noise-type-row">
                            <span className={`noise-badge ${type.replace(/_/g, '-')}`}>
                              {type.replace(/_/g, ' ')}
                            </span>
                            <span className="noise-type-count">
                              {count} chunk{count !== 1 ? 's' : ''} ({evaluationResult.metrics!.noise_metrics!.noise_distribution_pct[type]}%)
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Query Variations */}
              {evaluationResult.query_variations && (
                <details className="detailed-results">
                  <summary>Query Variations ({evaluationResult.query_variations.variations.length} generated)</summary>
                  <div className="query-variations">
                    <p><strong>Original:</strong> {evaluationResult.query_variations.original_query}</p>
                    <h5>Variations:</h5>
                    <ol>
                      {evaluationResult.query_variations.variations.map((variation, idx) => (
                        <li key={idx}>{variation}</li>
                      ))}
                    </ol>
                  </div>
                </details>
              )}

              {/* Ground Truth Collection */}
              {evaluationResult.ground_truth_collection && (
                <details className="detailed-results">
                  <summary>Ground Truth Collection ({evaluationResult.ground_truth_collection.length} verified chunks)</summary>
                  <div className="ground-truth-chunks">
                    {evaluationResult.ground_truth_collection.map((chunk, idx) => (
                      <div key={idx} className="ground-truth-chunk">
                        <div className="chunk-header">
                          <span className="chunk-number">Chunk {idx + 1}</span>
                          <span className={`verification-badge ${chunk.llm_verification ? 'verified' : 'unverified'}`}>
                            {chunk.llm_verification ? '✓ Verified' : '✗ Not Verified'}
                          </span>
                          {chunk.origin === 'corpus' && (
                            <span className="verification-badge unverified" style={{ background: '#ffe0b3', color: '#8a5a00' }}>
                              Missed by RAG
                            </span>
                          )}
                          {chunk.origin === 'both' && (
                            <span className="verification-badge verified" style={{ background: '#e1f5fe', color: '#01579b' }}>
                              RAG + Corpus
                            </span>
                          )}
                        </div>
                        <div className="chunk-text">"{chunk.chunk_text}"</div>
                        {chunk.verification_justification && (
                          <div className="justification">
                            <strong>Justification:</strong> {chunk.verification_justification}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </details>
              )}

              {/* Retrieved Chunks Analysis with Annotations */}
              {evaluationResult.retrieved_chunks_analysis && (
                <details className="detailed-results" open>
                  <summary>
                    Retrieved Chunks Analysis ({evaluationResult.retrieved_chunks_analysis.length} chunks)
                    {annotations.size > 0 && <span className="annotation-count-badge">{annotations.size} annotated</span>}
                  </summary>
                  <div className="retrieved-chunks-analysis">
                    {evaluationResult.retrieved_chunks_analysis.map((analysis) => {
                      const ann = annotations.get(analysis.chunk_number);
                      const isActive = activeAnnotation === analysis.chunk_number;
                      return (
                        <div
                          key={analysis.chunk_number}
                          className={`chunk-analysis ${analysis.is_relevant ? 'relevant' : 'not-relevant'} ${ann ? 'annotated' : ''} chunk-selectable`}
                          onClick={() => setActiveAnnotation(isActive ? null : analysis.chunk_number)}
                        >
                          <div className="chunk-header">
                            <span className="chunk-number">Chunk {analysis.chunk_number}</span>
                            <span className={`status-badge ${analysis.is_relevant ? 'relevant' : 'not-relevant'}`}>
                              {analysis.status}
                            </span>
                            {analysis.noise_type && (
                              <span className={`noise-badge ${analysis.noise_type.replace(/_/g, '-')}`}>
                                {analysis.noise_type.replace(/_/g, ' ')}
                              </span>
                            )}
                            {ann && (
                              <span className={`annotation-badge ${ann.relevance}`}>
                                {ann.relevance.replace(/_/g, ' ')}
                              </span>
                            )}
                          </div>
                          <div className="chunk-text">"{analysis.chunk_text}"</div>
                          {analysis.noise_justification && (
                            <div className="justification">
                              <strong>Noise reason:</strong> {analysis.noise_justification}
                            </div>
                          )}

                          {/* Inline annotation panel */}
                          {isActive && (
                            <div className="chunk-annotation-panel" onClick={(e) => e.stopPropagation()}>
                              <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8, color: '#5568d3' }}>Annotate this chunk:</div>
                              <div className="annotation-relevance-selector">
                                {["relevant", "partially_relevant", "irrelevant"].map((val) => (
                                  <label key={val} className={`annotation-radio ${ann?.relevance === val ? 'selected' : ''}`}>
                                    <input
                                      type="radio"
                                      name={`ann-${analysis.chunk_number}`}
                                      value={val}
                                      checked={ann?.relevance === val}
                                      onChange={() => setAnnotation(analysis.chunk_number, analysis.chunk_text, val, ann?.notes || "")}
                                    />
                                    {val.replace(/_/g, ' ')}
                                  </label>
                                ))}
                              </div>
                              <textarea
                                placeholder="Notes (optional)"
                                value={ann?.notes || ""}
                                onChange={(e) => {
                                  if (ann) setAnnotation(analysis.chunk_number, analysis.chunk_text, ann.relevance, e.target.value);
                                }}
                                rows={2}
                                style={{ width: '100%', marginTop: 6, fontSize: 12, padding: 8, borderRadius: 6, border: '1px solid #ddd' }}
                              />
                              {ann && (
                                <button
                                  onClick={() => removeAnnotation(analysis.chunk_number)}
                                  style={{ marginTop: 6, padding: '4px 12px', fontSize: 12, background: '#e74c3c' }}
                                >
                                  Remove Annotation
                                </button>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>

                  {/* Recalculate button and results */}
                  {annotations.size > 0 && (
                    <div style={{ marginTop: 16, padding: 16, background: '#f0f3ff', borderRadius: 8, border: '1px solid #d0d6ff' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
                        <button
                          onClick={handleRecalculate}
                          disabled={isRecalculating}
                          style={{ padding: '10px 20px', fontSize: 14, background: '#5568d3' }}
                        >
                          {isRecalculating ? "Recalculating..." : `Recalculate Metrics (${annotations.size} annotations)`}
                        </button>
                        <button
                          onClick={() => { setAnnotations(new Map()); setRecalculatedMetrics(null); setActiveAnnotation(null); }}
                          style={{ padding: '10px 20px', fontSize: 14, background: '#95a5a6' }}
                        >
                          Clear All Annotations
                        </button>
                      </div>

                      {recalculatedMetrics && recalculatedMetrics.status === "success" && (
                        <div style={{ marginTop: 16 }}>
                          <h5 style={{ margin: '0 0 10px', color: '#333' }}>Recalculated vs Original Metrics</h5>
                          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                            <thead>
                              <tr style={{ background: '#5568d3', color: 'white' }}>
                                <th style={{ padding: '8px 12px', textAlign: 'left' }}>Metric</th>
                                <th style={{ padding: '8px 12px', textAlign: 'center' }}>Original</th>
                                <th style={{ padding: '8px 12px', textAlign: 'center' }}>Recalculated</th>
                                <th style={{ padding: '8px 12px', textAlign: 'center' }}>Delta</th>
                              </tr>
                            </thead>
                            <tbody>
                              {Object.entries(recalculatedMetrics.recalculated_metrics).map(([key, val]) => {
                                const origVal = recalculatedMetrics.original_metrics[key];
                                const delta = recalculatedMetrics.deltas[key];
                                const isRate = key.includes('rate') || key.includes('recall') || key.includes('precision');
                                const fmt = (v: any) => isRate ? `${(v * 100).toFixed(1)}%` : (typeof v === 'number' ? v.toFixed(4) : v);
                                return (
                                  <tr key={key} style={{ borderBottom: '1px solid #e8ecf5' }}>
                                    <td style={{ padding: '8px 12px', fontWeight: 500 }}>{key.replace(/_/g, ' ')}</td>
                                    <td style={{ padding: '8px 12px', textAlign: 'center' }}>{origVal != null ? fmt(origVal) : '—'}</td>
                                    <td style={{ padding: '8px 12px', textAlign: 'center', fontWeight: 600 }}>{fmt(val)}</td>
                                    <td style={{
                                      padding: '8px 12px', textAlign: 'center', fontWeight: 600,
                                      color: delta > 0 ? '#27ae60' : delta < 0 ? '#e74c3c' : '#95a5a6'
                                    }}>
                                      {delta != null ? (delta > 0 ? '+' : '') + (isRate ? `${(delta * 100).toFixed(1)}%` : delta.toFixed(4)) : '—'}
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  )}
                </details>
              )}

              {/* Processing Details */}
              {evaluationResult.processing_details && (
                <details className="raw-json">
                  <summary>Processing Details</summary>
                  <pre>{JSON.stringify(evaluationResult.processing_details, null, 2)}</pre>
                </details>
              )}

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

              {/* Raw JSON */}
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

        {showAddLocalRagModal && (
          <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, background: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}>
            <div style={{ background: '#fff', borderRadius: 12, padding: 24, maxWidth: 500, width: '90%', boxShadow: '0 10px 40px rgba(0,0,0,0.2)', maxHeight: '90vh', overflow: 'auto' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
                <h2 style={{ margin: 0, fontSize: 18, fontWeight: 600 }}>Add Local RAG</h2>
                <button type="button" onClick={() => setShowAddLocalRagModal(false)} style={{ background: 'none', border: 'none', fontSize: 24, cursor: 'pointer', color: '#999' }}>×</button>
              </div>

              <div style={{ background: '#f5f5f5', padding: 12, borderRadius: 8, marginBottom: 16, borderLeft: '4px solid #2196F3' }}>
                <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8, color: '#333' }}>Required API Format</div>
                <div style={{ fontSize: 11, color: '#666', lineHeight: 1.5 }}>
                  Your RAG API must expose these endpoints:
                  <div style={{ marginTop: 8, fontFamily: 'monospace', background: '#fff', padding: 8, borderRadius: 4 }}>
                    <div>GET  /health</div>
                    <div>POST /retrieve</div>
                    <div>POST /query</div>
                  </div>
                </div>
              </div>

              <div style={{ marginBottom: 16 }}>
                <label style={{ display: 'block', marginBottom: 6, fontSize: 14, fontWeight: 500 }}>RAG Name</label>
                <input type="text" value={newLocalRagName} onChange={(e) => setNewLocalRagName(e.target.value)}
                  placeholder="e.g., My Local RAG"
                  style={{ width: '100%', padding: '10px 12px', border: '1px solid #ddd', borderRadius: 6, fontSize: 14, boxSizing: 'border-box' }} />
              </div>

              <div style={{ marginBottom: 16 }}>
                <label style={{ display: 'block', marginBottom: 6, fontSize: 14, fontWeight: 500 }}>Port Number</label>
                <input type="number" value={newLocalRagPort}
                  onChange={(e) => setNewLocalRagPort(e.target.value === '' ? '' : Number(e.target.value))}
                  placeholder="8001" min={1} max={65535}
                  style={{ width: '100%', padding: '10px 12px', border: '1px solid #ddd', borderRadius: 6, fontSize: 14, boxSizing: 'border-box' }} />
                <div style={{ fontSize: 11, color: '#888', marginTop: 4 }}>The API will be accessed at http://localhost:{newLocalRagPort}</div>
              </div>

              <div style={{ marginBottom: 16 }}>
                <label style={{ display: 'block', marginBottom: 6, fontSize: 14, fontWeight: 500 }}>Description (Optional)</label>
                <input type="text" value={newLocalRagDescription} onChange={(e) => setNewLocalRagDescription(e.target.value)}
                  placeholder="e.g., Document QA system using FAISS"
                  style={{ width: '100%', padding: '10px 12px', border: '1px solid #ddd', borderRadius: 6, fontSize: 14, boxSizing: 'border-box' }} />
              </div>

              {addLocalRagError && (
                <div style={{ background: '#ffebee', color: '#c62828', padding: 12, borderRadius: 6, marginBottom: 16, fontSize: 13 }}>
                  {addLocalRagError}
                </div>
              )}

              <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                <button type="button" onClick={() => setShowAddLocalRagModal(false)} disabled={addingLocalRag}
                  style={{ padding: '10px 16px', border: '1px solid #ddd', borderRadius: 6, background: '#fff', color: '#333', cursor: 'pointer', fontSize: 14, fontWeight: 500 }}>
                  Cancel
                </button>
                <button type="button" onClick={handleAddLocalRag} disabled={addingLocalRag}
                  style={{ padding: '10px 16px', border: 'none', borderRadius: 6, background: addingLocalRag ? '#ccc' : '#1976D2', color: '#fff', cursor: addingLocalRag ? 'not-allowed' : 'pointer', fontSize: 14, fontWeight: 500 }}>
                  {addingLocalRag ? 'Adding...' : 'Add RAG'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
