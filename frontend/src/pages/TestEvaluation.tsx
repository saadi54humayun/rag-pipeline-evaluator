import { useState, useEffect, useRef } from "react";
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
  ndcg_at_k?: number;
  mrr?: number;
  hit_rate?: number;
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
  processing_details?: {
    num_variations_generated: number;
    ground_truth_size: number;
    chunks_evaluated: number;
    corpus_chunks_supplied?: number;
    ground_truth_from_corpus_only?: number;
  };
  coverage_warnings?: string[] | null;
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

interface ChunkAnnotationItem {
  chunk_number: number;
  chunk_text: string;
  relevance: string;
  notes: string;
}

export default function TestEvaluation() {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [context, setContext] = useState("");
  const [corpusText, setCorpusText] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  
  // Retrieval evaluation state (from RetrievalEvaluation)
  const [evaluationResult, setEvaluationResult] = useState<RetrievalEvaluationResult | null>(null);
  const [retrievedTopK, setRetrievedTopK] = useState<string[]>([]);
  const [expandedContext, setExpandedContext] = useState(false);

  // PDF upload state
  const [pdfStatus, setPdfStatus] = useState<string | null>(null);
  const [pdfExtracting, setPdfExtracting] = useState<boolean>(false);
  const pdfInputRef = useRef<HTMLInputElement | null>(null);

  // Annotation state
  const [annotations, setAnnotations] = useState<Map<number, ChunkAnnotationItem>>(new Map());
  const [activeAnnotation, setActiveAnnotation] = useState<number | null>(null);
  const [recalculatedMetrics, setRecalculatedMetrics] = useState<any | null>(null);
  const [isRecalculating, setIsRecalculating] = useState(false);

  // Generation evaluation state
  const [generationLoading, setGenerationLoading] = useState(false);
  const [generationError, setGenerationError] = useState<string | null>(null);
  const [generationResult, setGenerationResult] = useState<any | null>(null);
  const [bioragentAnswer, setBioragentAnswer] = useState<string>("");

  // Local RAG management state
  const [localRags, setLocalRags] = useState<any[]>([]);
  const [showAddLocalRagModal, setShowAddLocalRagModal] = useState(false);
  const [newLocalRagName, setNewLocalRagName] = useState("");
  const [newLocalRagPort, setNewLocalRagPort] = useState<number | "">(8001);
  const [newLocalRagDescription, setNewLocalRagDescription] = useState("");
  const [addingLocalRag, setAddingLocalRag] = useState(false);
  const [addLocalRagError, setAddLocalRagError] = useState<string | null>(null);

  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");

  const safeToFixed = (value: unknown, digits: number) => {
    const numericValue = Number(value);
    return Number.isFinite(numericValue) ? numericValue.toFixed(digits) : (0).toFixed(digits);
  };

  // RAG source selector
  const [ragSource, setRagSource] = useState<string>("hybrid");
  const [hybridTopK, setHybridTopK] = useState<number>(5);
  const [hybridAlpha, setHybridAlpha] = useState<number>(0.6);

  // Rubric state
  const [rubricMode, setRubricMode] = useState<string>("default");
  const [rubricTemplates, setRubricTemplates] = useState<Record<string, { name: string; description: string; categories: Array<{ name: string; description: string; is_positive: boolean }> }>>({});

  // Load local RAGs and rubric templates on component mount
  useEffect(() => {
    loadLocalRags();
    fetch(`${apiBase}/api/v1/rubrics/templates`, {
      headers: { "Authorization": `Bearer ${localStorage.getItem("token") ?? ""}` },
    })
      .then(r => r.ok ? r.json() : {})
      .then(data => setRubricTemplates(data))
      .catch(() => {});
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
    if (!newLocalRagName.trim()) { setAddLocalRagError("RAG name is required"); return; }
    if (!newLocalRagPort || newLocalRagPort < 1 || newLocalRagPort > 65535) { setAddLocalRagError("Port must be between 1 and 65535"); return; }
    setAddingLocalRag(true);
    try {
      const response = await fetch(`${apiBase}/api/v1/local-rag/add`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Authorization": `Bearer ${localStorage.getItem("token") ?? ""}` },
        body: JSON.stringify({ name: newLocalRagName.trim(), port: parseInt(newLocalRagPort.toString()), description: newLocalRagDescription.trim() })
      });
      const data = await response.json();
      if (!response.ok || !data.success) { setAddLocalRagError(data.error || "Failed to add local RAG"); return; }
      setNewLocalRagName(""); setNewLocalRagPort(8001); setNewLocalRagDescription(""); setShowAddLocalRagModal(false);
      await loadLocalRags();
    } catch (e: any) { setAddLocalRagError(e.message || "Failed to add local RAG"); } finally { setAddingLocalRag(false); }
  };

  const handleDeleteLocalRag = async (ragId: string) => {
    if (!window.confirm(`Are you sure you want to delete the local RAG '${ragId}'?`)) return;
    try {
      const response = await fetch(`${apiBase}/api/v1/local-rag/${ragId}`, {
        method: "DELETE", headers: { "Authorization": `Bearer ${localStorage.getItem("token") ?? ""}` },
      });
      if (response.ok) { await loadLocalRags(); if (ragSource === ragId) setRagSource("hybrid"); }
    } catch (e) { console.error("Failed to delete local RAG:", e); }
  };

  // --- PDF Upload Handler ---
  const handlePdfUpload = async (event: globalThis.React.ChangeEvent<HTMLInputElement>) => {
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
        headers: { "Content-Type": "application/json", "Authorization": token ? `Bearer ${token}` : "" },
        body: JSON.stringify({
          query: evaluationResult.query_variations?.original_query || "",
          k: hybridTopK,
          original_chunks_analysis: evaluationResult.retrieved_chunks_analysis,
          annotations: Array.from(annotations.values()),
          chunks_with_scores: null,
        }),
      });
      if (response.ok) { const result = await response.json(); setRecalculatedMetrics(result); }
    } catch (err) { console.error("Recalculate failed:", err); } finally { setIsRecalculating(false); }
  };

  const prefetchFromRag = async (trimmedQuery: string, token: string | null): Promise<{ context: string; chunks: any[] }> => {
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
      // BioRAGent retrieval is performed server-side in /evaluate-retrieval.
      return { context: "", chunks: [] };
    }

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
  const handleRetrievalEvaluation = async () => {
    setError(null);
    setEvaluationResult(null);
    setRetrievedTopK([]);
    setGenerationResult(null);
    setGenerationLoading(false);
    setBioragentAnswer("");
    setAnnotations(new Map());
    setRecalculatedMetrics(null);

    const trimmed = query.trim();
    if (!trimmed) { setError("Please enter a query."); return; }

    setLoading(true);
    try {
      const token = localStorage.getItem("token");

      // If a live RAG source is selected, pre-fetch context + scored chunks.
      let contextToSend = context.trim();
      let chunksWithScores: any[] = [];
      try {
        const pre = await prefetchFromRag(trimmed, token);
        if (pre.context) contextToSend = pre.context;
        chunksWithScores = pre.chunks;
      } catch (e: any) {
        setError(e?.message || "Failed to pre-fetch context from selected RAG.");
        setLoading(false);
        return;
      }

      const body: Record<string, unknown> = {
        query: trimmed,
        context: contextToSend,
        k: hybridTopK,
        rag_source: ragSource,
      };
      if (chunksWithScores.length > 0) body.chunks_with_scores = chunksWithScores;
      if (corpusText.trim()) {
        body.corpus_source = corpusText.trim();
      }

      const response = await fetch(`${apiBase}/api/v1/retrieval/evaluate-retrieval`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Authorization": token ? `Bearer ${token}` : "" },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
      }
      const result: RetrievalEvaluationResult = await response.json();
      setEvaluationResult(result);
      // Extract retrieved chunks for generation evaluation
      if (result.retrieved_chunks_analysis) {
        setRetrievedTopK(result.retrieved_chunks_analysis.map(c => c.chunk_text));
      }
    } catch (err: any) {
      console.error("Retrieval evaluation error:", err);
      setError(err?.message || String(err));
    } finally {
      setLoading(false);
    }
  };

  // Auto-run generation evaluation when retrieval is complete
  useEffect(() => {
    if (evaluationResult?.status === "success" && retrievedTopK.length > 0 && !generationResult && !generationLoading) {
      runGenerationEvaluation();
    }
  }, [evaluationResult, retrievedTopK]);

  // Get answer from whichever RAG source is selected
  const getRAGAnswer = async (_context: string): Promise<string> => {
    if (ragSource === "hybrid") {
      const response = await fetch(`${apiBase}/api/v1/retrieval/get-hybrid-rag-answer`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Authorization": `Bearer ${localStorage.getItem("token") ?? ""}` },
        body: JSON.stringify({ query, top_k: hybridTopK, alpha: hybridAlpha }),
      });
      if (!response.ok) { const d = await response.json(); throw new Error(d.detail || "Failed to get Hybrid RAG answer"); }
      return (await response.json()).llm_output;
    } else if (ragSource === "bioragent") {
      const response = await fetch(`${apiBase}/api/v1/retrieval/get-bioragent-answer`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Authorization": `Bearer ${localStorage.getItem("token") ?? ""}` },
        body: JSON.stringify({ query }),
      });
      if (!response.ok) { const d = await response.json(); throw new Error(d.detail || "Failed to get BioRAGent answer"); }
      return (await response.json()).answer;
    } else {
      const response = await fetch(`${apiBase}/api/v1/retrieval/get-local-rag-answer`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Authorization": `Bearer ${localStorage.getItem("token") ?? ""}` },
        body: JSON.stringify({ query, rag_id: ragSource, top_k: hybridTopK, alpha: hybridAlpha }),
      });
      if (!response.ok) { const d = await response.json(); throw new Error(d.detail || `Failed to get answer from local RAG '${ragSource}'`); }
      return (await response.json()).llm_output;
    }
  };

  // Run generation evaluation
  const runGenerationEvaluation = async () => {
    if (!retrievedTopK || retrievedTopK.length === 0) { setGenerationError("No retrieved context available."); return; }
    setGenerationLoading(true); setGenerationError(null); setGenerationResult(null);
    try {
      const ctx = retrievedTopK.join("\n");
      const answer = await getRAGAnswer(ctx);
      setBioragentAnswer(answer);
      const activeRubric = rubricMode !== "default" && rubricTemplates[rubricMode] ? rubricTemplates[rubricMode].categories : null;
      const token = localStorage.getItem("token");
      const requestBody: any = { query: query.trim(), context: ctx, llm_output: answer };
      if (activeRubric) requestBody.rubric = activeRubric;
      const response = await fetch(`${apiBase}/api/v1/rag/evaluate`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Authorization": token ? `Bearer ${token}` : "" },
        body: JSON.stringify(requestBody),
      });
      if (!response.ok) { const d = await response.json(); throw new Error(d.detail || `HTTP error! status: ${response.status}`); }
      setGenerationResult(await response.json());
    } catch (err: any) {
      console.error("Error during generation evaluation:", err);
      setGenerationError(err instanceof Error ? err.message : "Unknown error occurred");
    } finally { setGenerationLoading(false); }
  };

  return (
    <div className="home-container">
      <div className="home-content">
        <header>
          <h1>Test Evaluation</h1>
          <p>Evaluate retrieval accuracy and generation quality</p>
          <button onClick={() => navigate("/home")} className="back-button">← Back to Dashboard</button>
        </header>

        <section style={{ marginTop: 20 }}>
          {/* RAG Source Selector */}
          <div style={{ marginBottom: 20, padding: 16, background: '#f0f4ff', borderRadius: 8, border: '1px solid #d0d9ff' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
              <span style={{ fontWeight: 600, fontSize: 14 }}>RAG Sources:</span>
            </div>
            
            {/* Built-in RAG options */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 16, marginBottom: 12, flexWrap: 'wrap' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
                <input type="radio" name="ragSource" value="hybrid" checked={ragSource === "hybrid"} onChange={() => setRagSource("hybrid")} />
                <span>Hybrid RAG (Local)</span>
              </label>
              {/* BioRAGent temporarily disabled
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
                <input type="radio" name="ragSource" value="bioragent" checked={ragSource === "bioragent"} onChange={() => setRagSource("bioragent")} />
                <span>BioRAGent</span>
              </label>
              */}
            </div>

            {/* Local RAG Sources */}
            {localRags.length > 0 && (
              <div style={{ marginBottom: 12, padding: 12, background: '#fff', borderRadius: 6, border: '1px solid #e0e0e0' }}>
                <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8, color: '#666' }}>Local RAGs:</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {localRags.map(rag => (
                    <div key={rag.name} style={{ display: 'flex', alignItems: 'center', gap: 8, justifyContent: 'space-between', padding: 8, background: '#fafafa', borderRadius: 4 }}>
                      <label style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer', flex: 1 }}>
                        <input type="radio" name="ragSource" value={rag.name} checked={ragSource === rag.name} onChange={() => setRagSource(rag.name)} />
                        <span style={{ fontSize: 13 }}>
                          {rag.name}
                          {rag.description && <span style={{ fontSize: 11, color: '#888', marginLeft: 8 }}>({rag.description})</span>}
                        </span>
                      </label>
                      <button 
                        onClick={() => handleDeleteLocalRag(rag.name)}
                        style={{ 
                          background: '#ffebee', 
                          border: '1px solid #ffcdd2', 
                          color: '#c62828', 
                          padding: '4px 8px', 
                          borderRadius: 4, 
                          cursor: 'pointer', 
                          fontSize: 11,
                          marginLeft: 8
                        }}
                      >
                        Delete
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Add Local RAG Button */}
            <button 
              onClick={() => setShowAddLocalRagModal(true)}
              style={{ 
                background: '#e3f2fd', 
                border: '1px solid #bbdefb', 
                color: '#1565c0', 
                padding: '8px 12px', 
                borderRadius: 6, 
                cursor: 'pointer',
                fontWeight: 500,
                fontSize: 13,
                marginBottom: 8
              }}
            >
              + Add Local RAG
            </button>

            {/* Parameters for selected RAG */}
            {(ragSource === "hybrid" || (ragSource !== "bioragent" && ragSource !== "hybrid")) && (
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
          <label style={{ display: "block", marginBottom: 8 }}>Enter a query</label>
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            style={{ width: "100%", padding: 8, marginBottom: 8 }}
          />
          {/* sample queries removed from UI as requested */}

          {/* Context textarea — auto-filled for hybrid/local, manual for bioragent */}
          <label style={{ display: "block", marginBottom: 8, marginTop: 12 }}>
            Retrieved Context:
            <textarea
              value={context}
              onChange={(e) => setContext(e.target.value)}
              placeholder="Enter the retrieved chunks here, one per line... (auto-filled for Hybrid/Local RAG)"
              rows={6}
              style={{ width: "100%", padding: 8, marginTop: 4 }}
            />
            <div style={{ marginTop: 6 }}>
              {context && (
                <button
                  type="button"
                  onClick={() => { setContext(""); }}
                  disabled={loading}
                  style={{ padding: '4px 10px', fontSize: 12, background: '#eee', color: '#333', border: '1px solid #ccc', borderRadius: 4, cursor: 'pointer' }}
                >
                  Clear context
                </button>
              )}
            </div>
            <small style={{ color: '#888' }}>For Hybrid/Local RAG, context is auto-fetched if left empty.</small>
          </label>

          <label style={{ display: "block", marginBottom: 8, marginTop: 12 }}>
            Source Corpus (optional):
            <textarea
              placeholder="Paste the underlying documents here, or upload a PDF below."
              rows={6}
              value={corpusText}
              onChange={(e) => setCorpusText(e.target.value)}
              style={{ width: "100%", padding: 8, marginTop: 4 }}
            />
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 6, flexWrap: 'wrap' }}>
              <input
                ref={pdfInputRef}
                type="file"
                accept="application/pdf,.pdf"
                onChange={handlePdfUpload}
                disabled={loading || pdfExtracting}
                style={{ fontSize: 12 }}
              />
              {corpusText && (
                <button
                  type="button"
                  onClick={() => { setCorpusText(""); setPdfStatus(null); }}
                  disabled={loading || pdfExtracting}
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
            <small style={{ color: '#888' }}>When provided, the evaluator uses this as an independent ground-truth corpus. PDF upload extracts text client-side.</small>
          </label>

          <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
            <button onClick={handleRetrievalEvaluation} disabled={loading} className="evaluation-card-button test">
              {loading ? "Evaluating..." : `Run Test Evaluation (${ragSource === "hybrid" ? "Hybrid RAG" : ragSource === "bioragent" ? "BioRAGent" : ragSource})`}
            </button>
          </div>

          {error && <div style={{ color: "#b00020", marginTop: 12 }}>{error}</div>}

          {/* --- Retrieval Evaluation Results --- */}
          {evaluationResult?.status === "success" && evaluationResult.metrics && (
            <div className="evaluation-results" style={{ marginTop: 16 }}>
              <h3>Retrieval Evaluation Results</h3>

              {/* Main Metrics */}
              <div className="retrieval-metrics">
                <h4>Retrieval Metrics</h4>
                <div className="metrics-grid">
                  <div className="metric large">
                    <span className="metric-label">Recall@{evaluationResult.metrics.k}:</span>
                    <span className="metric-value recall">{(evaluationResult.metrics.recall_at_k * 100).toFixed(1)}%</span>
                    <small>{evaluationResult.metrics.relevant_chunks_found} / {evaluationResult.metrics.total_ground_truth_chunks} relevant chunks found</small>
                  </div>
                  <div className="metric large">
                    <span className="metric-label">Precision@{evaluationResult.metrics.k}:</span>
                    <span className="metric-value precision">{(evaluationResult.metrics.precision_at_k * 100).toFixed(1)}%</span>
                    <small>{evaluationResult.metrics.relevant_chunks_found} / {evaluationResult.metrics.total_retrieved_chunks} retrieved are relevant</small>
                  </div>
                </div>

                {(evaluationResult.metrics.ndcg_at_k !== undefined || evaluationResult.metrics.mrr !== undefined || evaluationResult.metrics.hit_rate !== undefined) && (
                  <div className="metrics-grid" style={{ marginTop: 12 }}>
                    {evaluationResult.metrics.ndcg_at_k !== undefined && (
                      <div className="metric">
                        <span className="metric-label">NDCG@{evaluationResult.metrics.k}:</span>
                        <span className="metric-value">{(evaluationResult.metrics.ndcg_at_k * 100).toFixed(1)}%</span>
                      </div>
                    )}
                    {evaluationResult.metrics.mrr !== undefined && (
                      <div className="metric">
                        <span className="metric-label">MRR:</span>
                        <span className="metric-value">{safeToFixed(evaluationResult.metrics.mrr, 3)}</span>
                      </div>
                    )}
                    {evaluationResult.metrics.hit_rate !== undefined && (
                      <div className="metric">
                        <span className="metric-label">Hit Rate:</span>
                        <span className="metric-value">{(evaluationResult.metrics.hit_rate * 100).toFixed(1)}%</span>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Coverage Warnings */}
              {evaluationResult.coverage_warnings && evaluationResult.coverage_warnings.length > 0 && (
                <div style={{ marginTop: 12, padding: 12, borderRadius: 8, background: '#fff8e1', border: '1px solid #ffe082' }}>
                  <h4 style={{ marginTop: 0, marginBottom: 8, color: '#8a6d1d' }}>Coverage Warnings</h4>
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {evaluationResult.coverage_warnings.map((w, i) => (
                      <li key={i} style={{ fontSize: 13, color: '#6f5a1c', marginBottom: 4 }}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Noise Detection Metrics */}
              {evaluationResult.metrics.noise_metrics && (
                <div className="noise-metrics-panel">
                  <h4>Noise Detection</h4>
                  <div className="metrics-grid">
                    <div className="metric large">
                      <span className="metric-label">Noise Rate:</span>
                      <span className={`metric-value ${evaluationResult.metrics.noise_metrics.noise_rate < 0.2 ? 'recall' : evaluationResult.metrics.noise_metrics.noise_rate < 0.5 ? 'precision' : 'noise-high'}`}>
                        {(evaluationResult.metrics.noise_metrics.noise_rate * 100).toFixed(1)}%
                      </span>
                      <small>{evaluationResult.metrics.noise_metrics.total_noise_chunks} noise / {evaluationResult.metrics.noise_metrics.total_noise_chunks + evaluationResult.metrics.noise_metrics.total_signal_chunks} total chunks</small>
                    </div>
                    <div className="metric large">
                      <span className="metric-label">Signal-to-Noise Ratio:</span>
                      <span className="metric-value recall">
                        {Number(evaluationResult.metrics.noise_metrics.signal_to_noise_ratio) >= 99 ? "Perfect (no noise)" : safeToFixed(evaluationResult.metrics.noise_metrics.signal_to_noise_ratio, 2)}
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
                            <span className={`noise-badge ${type.replace(/_/g, '-')}`}>{type.replace(/_/g, ' ')}</span>
                            <span className="noise-type-count">{count} chunk{count !== 1 ? 's' : ''} ({evaluationResult.metrics!.noise_metrics!.noise_distribution_pct[type]}%)</span>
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
                    <ol>{evaluationResult.query_variations.variations.map((v, idx) => <li key={idx}>{v}</li>)}</ol>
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
                          {chunk.origin === 'corpus' && <span className="noise-badge off-topic">Corpus-only</span>}
                          {chunk.origin === 'both' && <span className="noise-badge semantically-noise">RAG + Corpus</span>}
                        </div>
                        <div className="chunk-text">"{chunk.chunk_text}"</div>
                        {chunk.verification_justification && (
                          <div className="justification"><strong>Justification:</strong> {chunk.verification_justification}</div>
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
                        <div key={analysis.chunk_number}
                          className={`chunk-analysis ${analysis.is_relevant ? 'relevant' : 'not-relevant'} ${ann ? 'annotated' : ''} chunk-selectable`}
                          onClick={() => setActiveAnnotation(isActive ? null : analysis.chunk_number)}>
                          <div className="chunk-header">
                            <span className="chunk-number">Chunk {analysis.chunk_number}</span>
                            <span className={`status-badge ${analysis.is_relevant ? 'relevant' : 'not-relevant'}`}>{analysis.status}</span>
                            {analysis.noise_type && <span className={`noise-badge ${analysis.noise_type.replace(/_/g, '-')}`}>{analysis.noise_type.replace(/_/g, ' ')}</span>}
                            {ann && <span className={`annotation-badge ${ann.relevance}`}>{ann.relevance.replace(/_/g, ' ')}</span>}
                          </div>
                          <div className="chunk-text">"{analysis.chunk_text}"</div>
                          {analysis.noise_justification && <div className="justification"><strong>Noise reason:</strong> {analysis.noise_justification}</div>}
                          {isActive && (
                            <div className="chunk-annotation-panel" onClick={(e) => e.stopPropagation()}>
                              <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8, color: '#5568d3' }}>Annotate this chunk:</div>
                              <div className="annotation-relevance-selector">
                                {["relevant", "partially_relevant", "irrelevant"].map((val) => (
                                  <label key={val} className={`annotation-radio ${ann?.relevance === val ? 'selected' : ''}`}>
                                    <input type="radio" name={`ann-${analysis.chunk_number}`} value={val} checked={ann?.relevance === val}
                                      onChange={() => setAnnotation(analysis.chunk_number, analysis.chunk_text, val, ann?.notes || "")} />
                                    {val.replace(/_/g, ' ')}
                                  </label>
                                ))}
                              </div>
                              <textarea placeholder="Notes (optional)" value={ann?.notes || ""}
                                onChange={(e) => { if (ann) setAnnotation(analysis.chunk_number, analysis.chunk_text, ann.relevance, e.target.value); }}
                                rows={2} style={{ width: '100%', marginTop: 6, fontSize: 12, padding: 8, borderRadius: 6, border: '1px solid #ddd' }} />
                              {ann && <button onClick={() => removeAnnotation(analysis.chunk_number)} style={{ marginTop: 6, padding: '4px 12px', fontSize: 12, background: '#e74c3c' }}>Remove Annotation</button>}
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
                        <button onClick={handleRecalculate} disabled={isRecalculating} style={{ padding: '10px 20px', fontSize: 14, background: '#5568d3' }}>
                          {isRecalculating ? "Recalculating..." : `Recalculate Metrics (${annotations.size} annotations)`}
                        </button>
                        <button onClick={() => { setAnnotations(new Map()); setRecalculatedMetrics(null); setActiveAnnotation(null); }}
                          style={{ padding: '10px 20px', fontSize: 14, background: '#95a5a6' }}>Clear All Annotations</button>
                      </div>
                      {recalculatedMetrics && recalculatedMetrics.status === "success" && (
                        <div style={{ marginTop: 16 }}>
                          <h5 style={{ margin: '0 0 10px', color: '#333' }}>Recalculated vs Original Metrics</h5>
                          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                            <thead><tr style={{ background: '#5568d3', color: 'white' }}>
                              <th style={{ padding: '8px 12px', textAlign: 'left' }}>Metric</th>
                              <th style={{ padding: '8px 12px', textAlign: 'center' }}>Original</th>
                              <th style={{ padding: '8px 12px', textAlign: 'center' }}>Recalculated</th>
                              <th style={{ padding: '8px 12px', textAlign: 'center' }}>Delta</th>
                            </tr></thead>
                            <tbody>
                              {Object.entries(recalculatedMetrics.recalculated_metrics).map(([key, val]) => {
                                const origVal = recalculatedMetrics.original_metrics[key];
                                const delta = recalculatedMetrics.deltas[key];
                                const isRate = key.includes('rate') || key.includes('recall') || key.includes('precision');
                                const fmt = (v: any) => isRate ? `${(Number(v) * 100).toFixed(1)}%` : (typeof v === 'number' ? v.toFixed(4) : v);
                                return (
                                  <tr key={key} style={{ borderBottom: '1px solid #e8ecf5' }}>
                                    <td style={{ padding: '8px 12px', fontWeight: 500 }}>{String(key).replaceAll('_', ' ')}</td>
                                    <td style={{ padding: '8px 12px', textAlign: 'center' }}>{origVal === null || origVal === undefined ? '—' : fmt(origVal)}</td>
                                    <td style={{ padding: '8px 12px', textAlign: 'center', fontWeight: 600 }}>{fmt(val)}</td>
                                    <td style={{ padding: '8px 12px', textAlign: 'center', fontWeight: 600, color: delta > 0 ? '#27ae60' : delta < 0 ? '#e74c3c' : '#95a5a6' }}>
                                      {delta === null || delta === undefined ? '—' : (delta > 0 ? '+' : '') + (isRate ? `${(delta * 100).toFixed(1)}%` : delta.toFixed(4))}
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
                <details className="raw-json"><summary>Processing Details</summary><pre>{JSON.stringify(evaluationResult.processing_details, null, 2)}</pre></details>
              )}

              {/* LLM Cost Estimate */}
              {evaluationResult.cost_estimate && (
                <details className="cost-estimate-panel" open>
                  <summary>LLM Cost Estimate</summary>
                  <div className="cost-summary-row">
                    <div className="cost-metric"><span className="cost-label">Total Tokens</span><span className="cost-value">{Number(evaluationResult.cost_estimate.total_tokens ?? 0).toLocaleString()}</span></div>
                    <div className="cost-metric"><span className="cost-label">Input Tokens</span><span className="cost-value">{Number(evaluationResult.cost_estimate.total_input_tokens ?? 0).toLocaleString()}</span></div>
                    <div className="cost-metric"><span className="cost-label">Output Tokens</span><span className="cost-value">{Number(evaluationResult.cost_estimate.total_output_tokens ?? 0).toLocaleString()}</span></div>
                    <div className="cost-metric"><span className="cost-label">Estimated Cost</span><span className="cost-value cost-usd">${safeToFixed(evaluationResult.cost_estimate.total_estimated_cost_usd, 4)}</span></div>
                  </div>
                  {evaluationResult.cost_estimate.llm_calls.length > 0 && (
                    <table className="cost-breakdown-table">
                      <thead><tr><th>Purpose</th><th>Model</th><th>Input</th><th>Output</th><th>Cost</th></tr></thead>
                      <tbody>
                        {evaluationResult.cost_estimate.llm_calls.map((call, idx) => (
                          <tr key={idx}>
                            <td>{String(call.purpose ?? '').replaceAll('_', ' ')}</td>
                            <td><span className={`provider-badge ${call.provider}`}>{call.model}</span></td>
                            <td>{Number(call.input_tokens ?? 0).toLocaleString()}</td>
                            <td>{Number(call.output_tokens ?? 0).toLocaleString()}</td>
                            <td>${safeToFixed(call.estimated_cost_usd, 4)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </details>
              )}

              {/* Raw JSON */}
              <details className="raw-json"><summary>Raw JSON Response</summary><pre>{JSON.stringify(evaluationResult, null, 2)}</pre></details>
            </div>
          )}

          {/* Generation Evaluation Section */}
          {evaluationResult?.status === "success" && retrievedTopK && retrievedTopK.length > 0 && (
            <div style={{ marginTop: 24, padding: 16, background: '#f9f9f9', borderRadius: 8, border: '1px solid #e0e0e0' }}>
              <h3>Generation Accuracy Evaluation</h3>
              <p style={{ color: '#666', fontSize: 14, marginBottom: 12 }}>
                Evaluating how well {ragSource === "hybrid" ? "Hybrid RAG" : "BioRAGent"} generated an answer based on the retrieved context...
              </p>

              {/* Rubric selector */}
              <div style={{ marginBottom: 12 }}>
                <label style={{ fontSize: 13, fontWeight: 500, color: '#555' }}>
                  Evaluation Rubric:
                  <select
                    value={rubricMode}
                    onChange={(e) => setRubricMode(e.target.value)}
                    style={{ marginLeft: 8, padding: '6px 10px', borderRadius: 6, border: '2px solid #e0e0e0', fontSize: 13 }}
                  >
                    <option value="default">Default</option>
                    {Object.entries(rubricTemplates).filter(([key]) => key !== "default").map(([key, tmpl]) => (
                      <option key={key} value={key}>{tmpl.name}</option>
                    ))}
                  </select>
                </label>
                {rubricMode !== "default" && rubricTemplates[rubricMode] && (
                  <div className="rubric-preview" style={{ marginTop: 6 }}>
                    {rubricTemplates[rubricMode].categories.map((cat, i) => (
                      <span key={i} className={`rubric-category-badge ${cat.is_positive ? 'positive' : 'negative'}`}>
                        {String(cat.name ?? '').replaceAll('_', ' ')}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {generationError && (
                <div style={{ color: "#b00020", marginTop: 12, padding: 12, background: '#fff', borderRadius: 6 }}>
                  {generationError}
                </div>
              )}

              {generationResult?.status === "success" && (
                <div style={{ marginTop: 16 }}>
                  {/* Retrieved Context Preview with Annotations */}
                  <div style={{ marginBottom: 16, padding: 12, background: '#fff', borderRadius: 6 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                      <button
                        onClick={() => setExpandedContext(!expandedContext)}
                        style={{
                          background: 'none',
                          border: 'none',
                          color: '#4b6cff',
                          cursor: 'pointer',
                          fontSize: 16,
                          padding: 0,
                          lineHeight: 1,
                        }}
                      >
                        {expandedContext ? '▼' : '▶'}
                      </button>
                      <h4 style={{ margin: 0 }}>Retrieved Chunks ({retrievedTopK.length})</h4>
                      {annotations.size > 0 && (
                        <span className="annotation-count-badge">{annotations.size} annotated</span>
                      )}
                    </div>
                    {expandedContext && (
                      <div style={{ maxHeight: 400, overflow: 'auto' }}>
                        {retrievedTopK.map((chunk, idx) => {
                          const chunkNum = idx + 1;
                          const ann = annotations.get(chunkNum);
                          const isActive = activeAnnotation === chunkNum;
                          return (
                            <div
                              key={idx}
                              className={`chunk-selectable ${ann ? 'annotated' : ''}`}
                              onClick={() => setActiveAnnotation(isActive ? null : chunkNum)}
                              style={{
                                padding: 10, marginBottom: 6, background: '#fafafa', borderRadius: 6,
                                border: ann ? '2px solid #5568d3' : '1px solid #eee', cursor: 'pointer',
                                fontSize: 12, lineHeight: 1.5, textAlign: 'left',
                              }}
                            >
                              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                                <span style={{ fontWeight: 600, color: '#555', fontSize: 11 }}>Chunk {chunkNum}</span>
                                {ann && (
                                  <span className={`annotation-badge ${ann.relevance}`}>
                                    {String(ann.relevance ?? '').replaceAll('_', ' ')}
                                  </span>
                                )}
                              </div>
                              <div style={{ color: '#333' }}>{chunk}</div>
                              {isActive && (
                                <div className="chunk-annotation-panel" onClick={(e) => e.stopPropagation()} style={{ marginTop: 8 }}>
                                  <div className="annotation-relevance-selector">
                                    {["relevant", "partially_relevant", "irrelevant"].map((val) => (
                                      <label key={val} className={`annotation-radio ${ann?.relevance === val ? 'selected' : ''}`}>
                                        <input
                                          type="radio"
                                          name={`test-ann-${chunkNum}`}
                                          value={val}
                                          checked={ann?.relevance === val}
                                          onChange={() => {
                                            const updated = new Map(annotations);
                                            updated.set(chunkNum, { chunk_number: chunkNum, chunk_text: chunk, relevance: val, notes: ann?.notes || "" });
                                            setAnnotations(updated);
                                          }}
                                        />
                                        {String(val).replaceAll('_', ' ')}
                                      </label>
                                    ))}
                                  </div>
                                  {ann && (
                                    <button
                                      onClick={() => { const u = new Map(annotations); u.delete(chunkNum); setAnnotations(u); }}
                                      style={{ marginTop: 6, padding: '4px 10px', fontSize: 11, background: '#e74c3c' }}
                                    >
                                      Remove
                                    </button>
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  {/* BioRAGent Answer Preview */}
                  <div style={{ marginBottom: 16, padding: 12, background: '#fff', borderRadius: 6 }}>
                    <h4 style={{ marginTop: 0, marginBottom: 8 }}>{ragSource === "hybrid" ? "Hybrid RAG" : "BioRAGent"} Answer</h4>
                    <div style={{ fontSize: 12, color: '#333', maxHeight: 120, overflow: 'auto', background: '#fafafa', padding: 8, borderRadius: 4, lineHeight: 1.5, textAlign: 'left' }}>
                      {bioragentAnswer}
                    </div>
                  </div>

                  <>
                    {/* Generation Metrics — side-by-side judge columns */}
                    {generationResult?.aggregate_metrics && (() => {
                    const p = generationResult.aggregate_metrics;
                    const s = generationResult.secondary_judge?.aggregate_metrics ?? null;
                    const mj = generationResult.multi_judge ?? null;
                    const showGroq = !!s && !!mj;

                    const pct = (v: number | undefined) => `${Math.round((v ?? 0) * 100)}%`;

                    const colorFor = (metric: string, val: number) => {
                      if (metric === 'faithful' || metric === 'f1' || metric === 'precision') {
                        return val >= 0.7 ? '#2e7d32' : val >= 0.4 ? '#e65100' : '#c62828';
                      }
                      if (metric === 'hallucinated') {
                        return val <= 0.1 ? '#2e7d32' : val <= 0.3 ? '#e65100' : '#c62828';
                      }
                      return '#333';
                    };

                    type Row = { label: string; metric: string; primary: number; secondary?: number; consensus?: number; };
                    const rows: Row[] = [
                      { label: 'Faithfulness Rate',  metric: 'faithful',    primary: p.faithfulness_rate,  secondary: s?.faithfulness_rate,  consensus: mj?.consensus_faithfulness_rate },
                      { label: 'Hallucination Rate', metric: 'hallucinated', primary: p.hallucination_rate, secondary: s?.hallucination_rate, consensus: mj?.consensus_hallucination_rate },
                      { label: 'Inferred Rate',       metric: 'inferred',    primary: p.inferred_rate,       secondary: s?.inferred_rate },
                      { label: 'Extrapolated Rate',   metric: 'extra',       primary: p.extrapolated_rate,   secondary: s?.extrapolated_rate },
                      { label: 'Precision',           metric: 'precision',   primary: p.precision,           secondary: s?.precision },
                      { label: 'F1 Score',            metric: 'f1',          primary: p.f1_score,            secondary: s?.f1_score,           consensus: mj?.consensus_f1_score },
                    ];

                    return (
                      <div style={{ marginBottom: 16 }}>
                        {/* <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
                          <h4 style={{ margin: 0 }}>Generation Metrics</h4>
                          {showGroq && (
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                              <span style={{ fontSize: 12, color: '#666' }}>Judge Agreement:</span>
                              <span style={{
                                fontWeight: 700, fontSize: 13, padding: '3px 10px', borderRadius: 12,
                                background: (mj!.agreement_rate ?? 0) >= 0.8 ? '#e8f5e9' : (mj!.agreement_rate ?? 0) >= 0.5 ? '#fff3e0' : '#ffebee',
                                color: (mj!.agreement_rate ?? 0) >= 0.8 ? '#2e7d32' : (mj!.agreement_rate ?? 0) >= 0.5 ? '#e65100' : '#c62828',
                              }}>
                                {Math.round((mj!.agreement_rate ?? 0) * 100)}%
                              </span>
                            </div>
                          )}
                        </div> */}

                        <table style={{ width: '100%', borderCollapse: 'collapse', background: '#fff', borderRadius: 8, overflow: 'hidden', boxShadow: '0 1px 3px rgba(0,0,0,0.07)' }}>
                          <thead>
                            <tr style={{ background: '#fafafa', borderBottom: '2px solid #e8e8e8' }}>
                              <th style={{ padding: '9px 12px', textAlign: 'left', fontSize: 12, fontWeight: 700, color: '#555' }}>Metric</th>
                              <th style={{ padding: '9px 12px', textAlign: 'center', fontSize: 12, fontWeight: 700, color: '#555' }}>Gemini<div style={{ fontWeight: 400, fontSize: 10, color: '#aaa' }}>primary</div></th>
                              {showGroq && <th style={{ padding: '9px 12px', textAlign: 'center', fontSize: 12, fontWeight: 700, color: '#555' }}>Groq / Llama<div style={{ fontWeight: 400, fontSize: 10, color: '#aaa' }}>secondary</div></th>}
                              {showGroq && <th style={{ padding: '9px 12px', textAlign: 'center', fontSize: 12, fontWeight: 700, color: '#555' }}>Consensus<div style={{ fontWeight: 400, fontSize: 10, color: '#aaa' }}>average</div></th>}
                            </tr>
                          </thead>
                          <tbody>
                            {rows.map((row, i) => (
                              <tr key={row.label} style={{ background: i % 2 === 0 ? '#fff' : '#fafafa', borderBottom: '1px solid #f0f0f0' }}>
                                <td style={{ padding: '9px 12px', fontSize: 12, color: '#555', fontWeight: 500 }}>{row.label}</td>
                                <td style={{ padding: '9px 12px', textAlign: 'center', fontSize: 15, fontWeight: 700, color: colorFor(row.metric, row.primary) }}>{pct(row.primary)}</td>
                                {showGroq && (
                                  <td style={{ padding: '9px 12px', textAlign: 'center', fontSize: 15, fontWeight: 700, color: colorFor(row.metric, row.secondary ?? 0) }}>
                                    {row.secondary != null ? pct(row.secondary) : <span style={{ color: '#ccc' }}>—</span>}
                                  </td>
                                )}
                                {showGroq && (
                                  <td style={{ padding: '9px 12px', textAlign: 'center', fontSize: 15, fontWeight: 700, color: colorFor(row.metric, row.consensus ?? row.primary) }}>
                                    {row.consensus != null ? pct(row.consensus) : pct(row.primary)}
                                  </td>
                                )}
                              </tr>
                            ))}
                          </tbody>
                        </table>

                        <div style={{ marginTop: 8, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                          {[
                            { label: 'Total Claims', val: p.total_sentences, color: '#555' },
                            { label: 'Faithful', val: p.faithful_count, color: '#2e7d32' },
                            { label: 'Hallucinated', val: p.hallucination_count, color: '#c62828' },
                            { label: 'Inferred', val: p.inferred_count, color: '#1565c0' },
                            { label: 'Extrapolated', val: p.extrapolated_count, color: '#f57f17' },
                          ].map(({ label, val, color }) => (
                            <div key={label} style={{ padding: '5px 10px', borderRadius: 6, background: '#f5f5f5', fontSize: 12 }}>
                              <span style={{ color: '#888' }}>{label}: </span>
                              <span style={{ fontWeight: 700, color }}>{val}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    );
                  })()}

                  {/* Sentence Evaluations */}
                  {generationResult.sentence_evaluations && generationResult.sentence_evaluations.length > 0 && (
                    <div style={{ marginTop: 16 }}>
                      <h4>Sentence-by-Sentence Analysis</h4>
                      <table style={{ width: '100%', borderCollapse: 'collapse', background: '#fff' }}>
                        <thead>
                          <tr style={{ textAlign: 'left', borderBottom: '2px solid #eee' }}>
                            <th style={{ padding: 10 }}>Sentence</th>
                            <th style={{ padding: 10, width: 100 }}>Classification</th>
                            <th style={{ padding: 10, width: 200 }}>Justification</th>
                          </tr>
                        </thead>
                        <tbody>
                          {generationResult.sentence_evaluations.map((sent: any, idx: number) => (
                            <tr key={idx} style={{ borderBottom: '1px solid #eee' }}>
                              <td style={{ padding: 10, fontSize: 12 }}>{sent.sentence_text}</td>
                              <td style={{ padding: 10, fontSize: 12, fontWeight: 600 }}>
                                <span style={{
                                  padding: '4px 8px',
                                  borderRadius: 4,
                                  background: sent.classification === 'faithful' ? '#c8e6c9' : sent.classification === 'hallucination' ? '#ffcdd2' : sent.classification === 'inferred' ? '#bbdefb' : '#fff9c4',
                                  color: sent.classification === 'faithful' ? '#2e7d32' : sent.classification === 'hallucination' ? '#c62828' : sent.classification === 'inferred' ? '#1565c0' : '#f57f17',
                                }}>
                                  {sent.classification}
                                </span>
                              </td>
                              <td style={{ padding: 10, fontSize: 11, color: '#666' }}>{sent.justification}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                  </>
                </div>
              )}
            </div>
          )}
          
        </section>

        {/* Add Local RAG Modal */}
        {showAddLocalRagModal && (
          <div style={{
            position: 'fixed',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            background: 'rgba(0,0,0,0.5)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1000
          }}>
            <div style={{
              background: '#fff',
              borderRadius: 12,
              padding: 24,
              maxWidth: 500,
              width: '90%',
              boxShadow: '0 10px 40px rgba(0,0,0,0.2)',
              maxHeight: '90vh',
              overflow: 'auto'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
                <h2 style={{ margin: 0, fontSize: 18, fontWeight: 600 }}>Add Local RAG</h2>
                <button
                  onClick={() => setShowAddLocalRagModal(false)}
                  style={{
                    background: 'none',
                    border: 'none',
                    fontSize: 24,
                    cursor: 'pointer',
                    color: '#999'
                  }}
                >
                  ×
                </button>
              </div>

              {/* API Format Documentation */}
              <div style={{
                background: '#f5f5f5',
                padding: 12,
                borderRadius: 8,
                marginBottom: 16,
                borderLeft: '4px solid #2196F3'
              }}>
                <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8, color: '#333' }}>Required API Format</div>
                <div style={{ fontSize: 11, color: '#666', lineHeight: 1.5 }}>
                  Your RAG API must expose these endpoints:
                  <div style={{ marginTop: 8, fontFamily: 'monospace', background: '#fff', padding: 8, borderRadius: 4 }}>
                    <div>GET  /health</div>
                    <div>POST /retrieve</div>
                    <div>POST /query</div>
                  </div>
                  See documentation for payload format.
                </div>
              </div>

              {/* Form */}
              <div style={{ marginBottom: 16 }}>
                <label style={{ display: 'block', marginBottom: 6, fontSize: 14, fontWeight: 500 }}>
                  RAG Name
                </label>
                <input
                  type="text"
                  value={newLocalRagName}
                  onChange={(e) => setNewLocalRagName(e.target.value)}
                  placeholder="e.g., My Local RAG"
                  style={{
                    width: '100%',
                    padding: '10px 12px',
                    border: '1px solid #ddd',
                    borderRadius: 6,
                    fontSize: 14,
                    boxSizing: 'border-box'
                  }}
                />
              </div>

              <div style={{ marginBottom: 16 }}>
                <label style={{ display: 'block', marginBottom: 6, fontSize: 14, fontWeight: 500 }}>
                  Port Number
                </label>
                <input
                  type="number"
                  value={newLocalRagPort}
                  onChange={(e) => setNewLocalRagPort(e.target.value === '' ? '' : Number(e.target.value))}
                  placeholder="8001"
                  min={1}
                  max={65535}
                  style={{
                    width: '100%',
                    padding: '10px 12px',
                    border: '1px solid #ddd',
                    borderRadius: 6,
                    fontSize: 14,
                    boxSizing: 'border-box'
                  }}
                />
                <div style={{ fontSize: 11, color: '#888', marginTop: 4 }}>The API will be accessed at http://localhost:{newLocalRagPort}</div>
              </div>

              <div style={{ marginBottom: 16 }}>
                <label style={{ display: 'block', marginBottom: 6, fontSize: 14, fontWeight: 500 }}>
                  Description (Optional)
                </label>
                <input
                  type="text"
                  value={newLocalRagDescription}
                  onChange={(e) => setNewLocalRagDescription(e.target.value)}
                  placeholder="e.g., Document QA system using FAISS"
                  style={{
                    width: '100%',
                    padding: '10px 12px',
                    border: '1px solid #ddd',
                    borderRadius: 6,
                    fontSize: 14,
                    boxSizing: 'border-box'
                  }}
                />
              </div>

              {/* Error message */}
              {addLocalRagError && (
                <div style={{
                  background: '#ffebee',
                  color: '#c62828',
                  padding: 12,
                  borderRadius: 6,
                  marginBottom: 16,
                  fontSize: 13
                }}>
                  {addLocalRagError}
                </div>
              )}

              {/* Buttons */}
              <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                <button
                  onClick={() => setShowAddLocalRagModal(false)}
                  disabled={addingLocalRag}
                  style={{
                    padding: '10px 16px',
                    border: '1px solid #ddd',
                    borderRadius: 6,
                    background: '#fff',
                    color: '#333',
                    cursor: 'pointer',
                    fontSize: 14,
                    fontWeight: 500
                  }}
                >
                  Cancel
                </button>
                <button
                  onClick={handleAddLocalRag}
                  disabled={addingLocalRag}
                  style={{
                    padding: '10px 16px',
                    border: 'none',
                    borderRadius: 6,
                    background: addingLocalRag ? '#ccc' : '#1976D2',
                    color: '#fff',
                    cursor: addingLocalRag ? 'not-allowed' : 'pointer',
                    fontSize: 14,
                    fontWeight: 500
                  }}
                >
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
