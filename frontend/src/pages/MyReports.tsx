import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import "../styling/MyReports.css";

interface ReportSummary {
  report_id: string;
  report_name: string;
  faithfulness_rate: number;
  hallucination_rate: number;
  total_sentences: number;
  created_at: string;
  tags: string[];
  is_bookmarked: boolean;
}

interface ReportDetail {
  report_id: string;
  report_name: string;
  query: string;
  context: string;
  llm_output: string;
  aggregate_metrics: any;
  sentence_evaluations: any[];
  created_at: string;
  tags: string[];
  notes: string;
  is_bookmarked: boolean;
}

export default function MyReports() {
  const navigate = useNavigate();
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [selectedReport, setSelectedReport] = useState<ReportDetail | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Search and filter states
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [startDate, setStartDate] = useState<string>("");
  const [endDate, setEndDate] = useState<string>("");
  const [minFaithfulness, setMinFaithfulness] = useState<string>("");
  const [maxHallucination, setMaxHallucination] = useState<string>("");
  const [showFilters, setShowFilters] = useState<boolean>(false);

  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");

  // Fetch all reports on component mount
  useEffect(() => {
    fetchReports();
  }, []);

  const fetchReports = async () => {
    setIsLoading(true);
    setError(null);

    try {
      const token = localStorage.getItem("token");
      if (!token) {
        navigate("/login");
        return;
      }

      // Build query parameters
      const params = new URLSearchParams();
      if (searchQuery) params.append("search", searchQuery);
      if (startDate) params.append("start_date", startDate);
      if (endDate) params.append("end_date", endDate);
      if (minFaithfulness) params.append("min_faithfulness", minFaithfulness);
      if (maxHallucination) params.append("max_hallucination", maxHallucination);

      const queryString = params.toString();
      const url = queryString 
        ? `${apiBase}/api/v1/reports/my-reports?${queryString}`
        : `${apiBase}/api/v1/reports/my-reports`;

      const response = await fetch(url, {
        headers: {
          "Authorization": `Bearer ${token}`,
        },
      });

      if (!response.ok) {
        if (response.status === 401) {
          localStorage.removeItem("token");
          navigate("/login");
          return;
        }
        const errorData = await response.json().catch(() => ({ detail: "Unknown error" }));
        throw new Error(errorData.detail || `Failed to fetch reports: ${response.status}`);
      }

      const data = await response.json();
      setReports(data);
    } catch (err) {
      console.error("Error fetching reports:", err);
      setError(err instanceof Error ? err.message : "Failed to load reports");
    } finally {
      setIsLoading(false);
    }
  };

  const fetchReportDetails = async (reportId: string) => {
    setIsLoading(true);
    setError(null);

    try {
      const token = localStorage.getItem("token");
      const response = await fetch(`${apiBase}/api/v1/reports/report/${reportId}`, {
        headers: {
          "Authorization": `Bearer ${token}`,
        },
      });

      if (!response.ok) {
        throw new Error(`Failed to fetch report details: ${response.status}`);
      }

      const data = await response.json();
      setSelectedReport(data);
    } catch (err) {
      console.error("Error fetching report details:", err);
      setError(err instanceof Error ? err.message : "Failed to load report details");
    } finally {
      setIsLoading(false);
    }
  };

  const deleteReport = async (reportId: string) => {
    if (!confirm("Are you sure you want to delete this report?")) {
      return;
    }

    try {
      const token = localStorage.getItem("token");
      const response = await fetch(`${apiBase}/api/v1/reports/report/${reportId}`, {
        method: "DELETE",
        headers: {
          "Authorization": `Bearer ${token}`,
        },
      });

      if (!response.ok) {
        throw new Error("Failed to delete report");
      }

      // Refresh the list
      fetchReports();
      setSelectedReport(null);
      alert("Report deleted successfully!");
    } catch (err) {
      console.error("Error deleting report:", err);
      alert(err instanceof Error ? err.message : "Failed to delete report");
    }
  };

  const toggleBookmark = async (reportId: string, currentBookmarkState: boolean) => {
    try {
      const token = localStorage.getItem("token");
      const response = await fetch(`${apiBase}/api/v1/reports/report/${reportId}/bookmark`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`,
        },
        body: JSON.stringify({
          is_bookmarked: !currentBookmarkState
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({ detail: "Unknown error" }));
        throw new Error(errorData.detail || `Server returned ${response.status}`);
      }

      // Refresh the list and selected report
      fetchReports();
      if (selectedReport?.report_id === reportId) {
        fetchReportDetails(reportId);
      }

      const action = currentBookmarkState ? "unbookmarked" : "bookmarked";
      console.log(`Report ${action} successfully!`);
    } catch (err) {
      console.error("Error toggling bookmark:", err);
      alert(err instanceof Error ? err.message : "Failed to toggle bookmark");
    }
  };

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    fetchReports();
  };

  const clearFilters = () => {
    setSearchQuery("");
    setStartDate("");
    setEndDate("");
    setMinFaithfulness("");
    setMaxHallucination("");
    // Fetch will be triggered by useEffect when these states change
    setTimeout(() => fetchReports(), 0);
  };

  const exportReport = async (reportId: string, format: 'pdf' | 'csv') => {
    try {
      const token = localStorage.getItem("token");
      const response = await fetch(
        `${apiBase}/api/v1/reports/report/${reportId}/export/${format}`,
        {
          headers: {
            "Authorization": `Bearer ${token}`,
          },
        }
      );

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({ detail: "Unknown error" }));
        throw new Error(errorData.detail || `Failed to export as ${format.toUpperCase()}`);
      }

      // Get filename from Content-Disposition header or create default
      const contentDisposition = response.headers.get('Content-Disposition');
      let filename = `report_${reportId}.${format}`;
      if (contentDisposition) {
        const filenameMatch = /filename="?(.+)"?/.exec(contentDisposition);
        if (filenameMatch) {
          filename = filenameMatch[1];
        }
      }

      // Download the file
      const blob = await response.blob();
      const url = globalThis.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      globalThis.URL.revokeObjectURL(url);
      a.remove();

      console.log(`Report exported as ${format.toUpperCase()} successfully!`);
    } catch (err) {
      console.error(`Error exporting report as ${format}:`, err);
      alert(err instanceof Error ? err.message : `Failed to export as ${format.toUpperCase()}`);
    }
  };

  return (
    <div className="my-reports-container reports-workspace">
      <div className="my-reports-content">
        {/* Header with navigation */}
        <div className="reports-header">
          <button onClick={() => navigate("/home")} className="back-button">
            ← Back to Dashboard
          </button>
          <h1>My Saved Reports</h1>
        </div>

        {/* Search and Filter Section */}
        <div className="search-filter-section">
          <form onSubmit={handleSearch} className="search-form">
            <input
              type="text"
              placeholder="Search reports by name, query, or notes..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="search-input"
            />
            <button type="submit" className="search-button">
              🔍 Search
            </button>
            <button 
              type="button" 
              onClick={() => setShowFilters(!showFilters)} 
              className="filter-toggle-button"
            >
              {showFilters ? "Hide Filters" : "Show Filters"}
            </button>
          </form>

          {showFilters && (
            <div className="filters-container">
              <div className="filter-row">
                <div className="filter-group">
                  <label htmlFor="start-date">Start Date:</label>
                  <input
                    id="start-date"
                    type="date"
                    value={startDate}
                    onChange={(e) => setStartDate(e.target.value)}
                    className="filter-input"
                  />
                </div>
                <div className="filter-group">
                  <label htmlFor="end-date">End Date:</label>
                  <input
                    id="end-date"
                    type="date"
                    value={endDate}
                    onChange={(e) => setEndDate(e.target.value)}
                    className="filter-input"
                  />
                </div>
              </div>

              <div className="filter-row">
                <div className="filter-group">
                  <label htmlFor="min-faithfulness">Min Faithfulness (0-1):</label>
                  <input
                    id="min-faithfulness"
                    type="number"
                    min="0"
                    max="1"
                    step="0.1"
                    value={minFaithfulness}
                    onChange={(e) => setMinFaithfulness(e.target.value)}
                    placeholder="e.g., 0.7"
                    className="filter-input"
                  />
                </div>
                <div className="filter-group">
                  <label htmlFor="max-hallucination">Max Hallucination (0-1):</label>
                  <input
                    id="max-hallucination"
                    type="number"
                    min="0"
                    max="1"
                    step="0.1"
                    value={maxHallucination}
                    onChange={(e) => setMaxHallucination(e.target.value)}
                    placeholder="e.g., 0.3"
                    className="filter-input"
                  />
                </div>
              </div>

              <div className="filter-actions">
                <button onClick={handleSearch} className="apply-filters-button">
                  Apply Filters
                </button>
                <button onClick={clearFilters} className="clear-filters-button">
                  Clear All Filters
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Error message */}
        {error && (
          <div className="error-message">
            {error}
          </div>
        )}

        {/* Loading state */}
        {isLoading && reports.length === 0 && (
          <div className="loading-message">
            Loading reports...
          </div>
        )}

        <div className="reports-layout">
          {/* Reports List */}
          <div className="reports-list">
            <h2>Saved Evaluations ({reports.length})</h2>
            
            {reports.length === 0 && !isLoading && (
              <div className="no-reports">
                {searchQuery || startDate || endDate || minFaithfulness || maxHallucination ? (
                  <>
                    <p>No reports found for the selected filters</p>
                    <button onClick={clearFilters}>Clear Filters</button>
                  </>
                ) : (
                  <>
                    <p>No saved reports yet</p>
                    <button onClick={() => navigate("/home")}>
                      Create Your First Evaluation
                    </button>
                  </>
                )}
              </div>
            )}

            {reports.map((report) => (
              <button
                key={report.report_id}
                className={`report-card ${selectedReport?.report_id === report.report_id ? 'selected' : ''}`}
                onClick={() => fetchReportDetails(report.report_id)}
                type="button"
              >
                <div className="report-card-header">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flex: 1 }}>
                    <h3>{report.report_name}</h3>
                    <button
                      className={`bookmark-btn ${report.is_bookmarked ? 'bookmarked' : ''}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        toggleBookmark(report.report_id, report.is_bookmarked);
                      }}
                      title={report.is_bookmarked ? "Unpin report" : "Pin report"}
                    >
                      {report.is_bookmarked ? '📌' : '📍'}
                    </button>
                  </div>
                  <span className="report-date">
                    {new Date(report.created_at).toLocaleDateString()}
                  </span>
                </div>
                
                <div className="report-card-metrics">
                  <div className="metric-badge faithful">
                    ✓ {(report.faithfulness_rate * 100).toFixed(0)}%
                  </div>
                  <div className="metric-badge hallucinated">
                    ✗ {(report.hallucination_rate * 100).toFixed(0)}%
                  </div>
                  <div className="metric-badge">
                    {report.total_sentences} sentences
                  </div>
                </div>

                {report.tags.length > 0 && (
                  <div className="report-tags">
                    {report.tags.map((tag) => (
                      <span key={tag} className="tag">{tag}</span>
                    ))}
                  </div>
                )}
              </button>
            ))}
          </div>

          {/* Report Details Panel */}
          <div className="report-details-panel">
            {!selectedReport && (
              <div className="no-selection">
                <p>Select a report to view details</p>
              </div>
            )}

            {selectedReport && (
              <div className="report-details">
                <div className="report-details-header">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                    <h2>{selectedReport.report_name}</h2>
                    <button
                      className={`bookmark-btn-large ${selectedReport.is_bookmarked ? 'bookmarked' : ''}`}
                      onClick={() => toggleBookmark(selectedReport.report_id, selectedReport.is_bookmarked)}
                      title={selectedReport.is_bookmarked ? "Unpin report" : "Pin report"}
                    >
                      {selectedReport.is_bookmarked ? '📌 Pinned' : '📍 Pin'}
                    </button>
                  </div>
                  <div className="report-actions">
                    <button
                      onClick={() => exportReport(selectedReport.report_id, 'pdf')}
                      className="export-pdf-button"
                      title="Export as PDF"
                    >
                      📄 Export PDF
                    </button>
                    <button
                      onClick={() => exportReport(selectedReport.report_id, 'csv')}
                      className="export-csv-button"
                      title="Export as CSV"
                    >
                      📊 Export CSV
                    </button>
                    <button
                      onClick={() => deleteReport(selectedReport.report_id)}
                      className="delete-button"
                    >
                      Delete
                    </button>
                  </div>
                </div>

                <div className="report-meta">
                  <span>Created: {new Date(selectedReport.created_at).toLocaleString()}</span>
                  {selectedReport.tags.length > 0 && (
                    <div className="tags">
                      {selectedReport.tags.map((tag) => (
                        <span key={tag} className="tag">{tag}</span>
                      ))}
                    </div>
                  )}
                </div>

                {selectedReport.notes && (
                  <div className="report-notes">
                    <strong>Notes:</strong> {selectedReport.notes}
                  </div>
                )}

                {/* Original Inputs */}
                <details className="report-section">
                  <summary>Original Inputs</summary>
                  <div className="input-display">
                    <div>
                      <strong>Query:</strong>
                      <p>{selectedReport.query}</p>
                    </div>
                    <div>
                      <strong>Context:</strong>
                      <pre>{selectedReport.context}</pre>
                    </div>
                    <div>
                      <strong>LLM Output:</strong>
                      <p>{selectedReport.llm_output}</p>
                    </div>
                  </div>
                </details>

                {/* Aggregate Metrics */}
                <div className="report-section">
                  <h3>Summary Metrics</h3>
                  <div className="metrics-grid">
                    <div className="metric">
                      <span className="metric-label">Faithfulness Rate:</span>
                      <span className="metric-value faithful">
                        {(selectedReport.aggregate_metrics.faithfulness_rate * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="metric">
                      <span className="metric-label">Hallucination Rate:</span>
                      <span className="metric-value hallucinated">
                        {(selectedReport.aggregate_metrics.hallucination_rate * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="metric">
                      <span className="metric-label">Inferred Rate:</span>
                      <span className="metric-value inferred">
                        {(selectedReport.aggregate_metrics.inferred_rate * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="metric">
                      <span className="metric-label">Extrapolated Rate:</span>
                      <span className="metric-value extrapolated">
                        {(selectedReport.aggregate_metrics.extrapolated_rate * 100).toFixed(1)}%
                      </span>
                    </div>
                  </div>

                  <h3 style={{ marginTop: '24px' }}>Performance Metrics</h3>
                  <div className="metrics-grid">
                    <div className="metric">
                      <span className="metric-label">Precision:</span>
                      <span className="metric-value precision" title="Proportion of sentences that are faithful (accurate)">
                        {(selectedReport.aggregate_metrics.precision * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="metric">
                      <span className="metric-label">Recall:</span>
                      <span className="metric-value recall" title="Proportion of answer grounded in context">
                        {(selectedReport.aggregate_metrics.recall * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="metric">
                      <span className="metric-label">F1 Score:</span>
                      <span className="metric-value f1-score" title="Harmonic mean of precision and recall">
                        {(selectedReport.aggregate_metrics.f1_score * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="metric">
                      <span className="metric-label">Total Sentences:</span>
                      <span className="metric-value">
                        {selectedReport.aggregate_metrics.total_sentences}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Sentence Evaluations */}
                <details className="report-section" open>
                  <summary>Detailed Sentence Analysis ({selectedReport.sentence_evaluations.length} sentences)</summary>
                  <div className="sentence-evaluations">
                    {selectedReport.sentence_evaluations.map((evaluation) => (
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
                </details>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
