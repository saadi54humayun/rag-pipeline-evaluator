import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import '../styling/SystemLogs.css';

interface LogEntry {
  _id: string;
  timestamp: string;
  user_id?: string;
  username?: string;
  action: string;
  resource?: string;
  status: string;
  method?: string;
  endpoint?: string;
  ip_address?: string;
  user_agent?: string;
  error_code?: number;
  error_message?: string;
  duration_ms?: number;
}

interface Statistics {
  total_logs: number;
  success_count: number;
  failure_count: number;
  warning_count: number;
  unique_users: number;
  avg_response_time_ms: number;
  top_actions: Array<{ action: string; count: number }>;
  daily_activity: Array<{ date: string; count: number }>;
  date_range: {
    start: string;
    end: string;
  };
}

const SystemLogs: React.FC = () => {
  const navigate = useNavigate();
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [statistics, setStatistics] = useState<Statistics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showStats, setShowStats] = useState(false);

  // Filter states
  const [searchQuery, setSearchQuery] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [filterAction, setFilterAction] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  // Pagination
  const [currentPage, setCurrentPage] = useState(1);
  const logsPerPage = 50;

  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");

  useEffect(() => {
    fetchLogs();
    fetchStatistics();
  }, []);

  const fetchLogs = async () => {
    setLoading(true);
    setError(null);

    try {
      const token = localStorage.getItem('token');
      if (!token) {
        navigate('/login');
        return;
      }

      // Build query parameters
      const params = new URLSearchParams({
        limit: logsPerPage.toString(),
        skip: ((currentPage - 1) * logsPerPage).toString(),
      });

      if (searchQuery) params.append('search_query', searchQuery);
      if (filterStatus) params.append('status', filterStatus);
      if (filterAction) params.append('action', filterAction);
      if (startDate) params.append('start_date', new Date(startDate).toISOString());
      if (endDate) params.append('end_date', new Date(endDate).toISOString());

      const response = await fetch(
        `${apiBase}/api/v1/admin/system-logs/logs?${params.toString()}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (response.status === 403) {
        setError('Access denied. Admin privileges required.');
        return;
      }

      if (!response.ok) {
        throw new Error('Failed to fetch logs');
      }

      const data = await response.json();
      console.log('API Response:', data);
      console.log('First log entry:', data.logs?.[0]);
      console.log('First log keys:', data.logs?.[0] && Object.keys(data.logs[0]));
      console.log('First log timestamp:', data.logs?.[0]?.timestamp);
      console.log('First log username:', data.logs?.[0]?.username);
      console.log('First log action:', data.logs?.[0]?.action);
      setLogs(data.logs);
    } catch (err: any) {
      setError(err.message || 'Failed to load logs');
    } finally {
      setLoading(false);
    }
  };

  const fetchStatistics = async () => {
    try {
      const token = localStorage.getItem('token');
      if (!token) return;

      const params = new URLSearchParams();
      if (startDate) params.append('start_date', new Date(startDate).toISOString());
      if (endDate) params.append('end_date', new Date(endDate).toISOString());

      const response = await fetch(
        `${apiBase}/api/v1/admin/system-logs/statistics?${params.toString()}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (response.ok) {
        const data = await response.json();
        setStatistics(data);
      }
    } catch (err) {
      console.error('Failed to fetch statistics:', err);
    }
  };

  const handleSearch = () => {
    setCurrentPage(1);
    fetchLogs();
    fetchStatistics();
  };

  const clearFilters = () => {
    setSearchQuery('');
    setFilterStatus('');
    setFilterAction('');
    setStartDate('');
    setEndDate('');
    setCurrentPage(1);
    setTimeout(() => {
      fetchLogs();
      fetchStatistics();
    }, 100);
  };

  const exportLogs = async (format: 'csv' | 'pdf') => {
    try {
      const token = localStorage.getItem('token');
      if (!token) return;

      const params = new URLSearchParams();
      if (searchQuery) params.append('search_query', searchQuery);
      if (filterStatus) params.append('status', filterStatus);
      if (filterAction) params.append('action', filterAction);
      if (startDate) params.append('start_date', new Date(startDate).toISOString());
      if (endDate) params.append('end_date', new Date(endDate).toISOString());

      const response = await fetch(
        `${apiBase}/api/v1/admin/system-logs/export/${format}?${params.toString()}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (!response.ok) {
        throw new Error(`Failed to export ${format.toUpperCase()}`);
      }

      const blob = await response.blob();
      const url = globalThis.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `system_logs_${Date.now()}.${format}`;
      document.body.appendChild(a);
      a.click();
      globalThis.URL.revokeObjectURL(url);
      a.remove();
    } catch (err: any) {
      alert(err.message || `Failed to export ${format.toUpperCase()}`);
    }
  };

  const formatTimestamp = (timestamp: string) => {
    return new Date(timestamp).toLocaleString();
  };

  const getStatusClass = (status: string) => {
    switch (status) {
      case 'SUCCESS':
        return 'status-success';
      case 'FAILURE':
        return 'status-failure';
      case 'WARNING':
        return 'status-warning';
      default:
        return '';
    }
  };

  return (
    <div className="system-logs-container logs-workspace">
      <div className="logs-header">
        <h1>System Logs</h1>
        <button className="back-button" onClick={() => navigate('/home')}>
          ← Back to Home
        </button>
      </div>

      {/* Statistics Toggle */}
      <div className="stats-toggle-section">
        <button
          className="toggle-stats-button"
          onClick={() => setShowStats(!showStats)}
        >
          {showStats ? '📊 Hide Statistics' : '📊 Show Statistics'}
        </button>
      </div>

      {/* Statistics Panel */}
      {showStats && statistics && (
        <div className="statistics-panel">
          <h2>System Statistics</h2>
          <div className="stats-grid">
            <div className="stat-card">
              <h3>Total Logs</h3>
              <p className="stat-value">{statistics.total_logs}</p>
            </div>
            <div className="stat-card success">
              <h3>Success</h3>
              <p className="stat-value">{statistics.success_count}</p>
            </div>
            <div className="stat-card failure">
              <h3>Failures</h3>
              <p className="stat-value">{statistics.failure_count}</p>
            </div>
            <div className="stat-card warning">
              <h3>Warnings</h3>
              <p className="stat-value">{statistics.warning_count}</p>
            </div>
            <div className="stat-card">
              <h3>Unique Users</h3>
              <p className="stat-value">{statistics.unique_users}</p>
            </div>
            <div className="stat-card">
              <h3>Avg Response Time</h3>
              <p className="stat-value">{statistics.avg_response_time_ms.toFixed(2)} ms</p>
            </div>
          </div>

          {statistics.top_actions.length > 0 && (
            <div className="top-actions">
              <h3>Top Actions</h3>
              <ul>
                {statistics.top_actions.map((action) => (
                  <li key={action.action}>
                    <span className="action-name">{action.action}</span>
                    <span className="action-count">{action.count}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Filters */}
      <div className="filters-section">
        <h3>Filters</h3>
        <div className="filters-grid">
          <input
            type="text"
            placeholder="Search (username, action, endpoint...)"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="filter-input"
          />

          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            className="filter-select"
          >
            <option value="">All Statuses</option>
            <option value="SUCCESS">Success</option>
            <option value="FAILURE">Failure</option>
            <option value="WARNING">Warning</option>
          </select>

          <select
            value={filterAction}
            onChange={(e) => setFilterAction(e.target.value)}
            className="filter-select"
          >
            <option value="">All Actions</option>
            <option value="LOGIN">Login</option>
            <option value="REGISTER">Register</option>
            <option value="RUN_EVALUATION">Run Evaluation</option>
            <option value="VIEW_REPORT">View Report</option>
            <option value="EXPORT_REPORT">Export Report</option>
            <option value="TOGGLE_BOOKMARK">Toggle Bookmark</option>
          </select>

          <input
            type="date"
            placeholder="Start Date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="filter-input"
          />

          <input
            type="date"
            placeholder="End Date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="filter-input"
          />

          <button className="apply-filters-button" onClick={handleSearch}>
            Apply Filters
          </button>
          <button className="clear-filters-button" onClick={clearFilters}>
            Clear Filters
          </button>
        </div>

        {/* Export Buttons */}
        <div className="export-section">
          <button className="export-button csv" onClick={() => exportLogs('csv')}>
            📄 Export CSV
          </button>
          <button className="export-button pdf" onClick={() => exportLogs('pdf')}>
            📊 Export PDF
          </button>
        </div>
      </div>

      {/* Error Message */}
      {error && <div className="error-message">{error}</div>}

      {/* Logs Table */}
      {loading ? (
        <div className="loading">Loading logs...</div>
      ) : (
        <>
          <div className="logs-table-container">
            <table className="logs-table">
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>User</th>
                  <th>Action</th>
                  <th>Status</th>
                  <th>Method</th>
                  <th>Endpoint</th>
                  <th>Duration</th>
                  <th>Error</th>
                </tr>
              </thead>
              <tbody>
                {logs.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="no-logs">
                      No logs found
                    </td>
                  </tr>
                ) : (
                  logs.map((log) => {
                    console.log('Rendering log row:', {
                      timestamp: log.timestamp,
                      username: log.username,
                      action: log.action,
                      method: log.method,
                      endpoint: log.endpoint
                    });
                    return (
                    <tr key={log._id}>
                      <td>{formatTimestamp(log.timestamp)}</td>
                      <td>{log.username || 'Anonymous'}</td>
                      <td>{log.action}</td>
                      <td>
                        <span className={`status-badge ${getStatusClass(log.status)}`}>
                          {log.status}
                        </span>
                      </td>
                      <td>{log.method}</td>
                      <td className="endpoint-cell">{log.endpoint}</td>
                      <td>{log.duration_ms ? `${log.duration_ms.toFixed(2)} ms` : '-'}</td>
                      <td className="error-cell">
                        {log.error_message || (log.error_code ? `Code: ${log.error_code}` : '-')}
                      </td>
                    </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="pagination">
            <button
              className="page-button"
              onClick={() => {
                setCurrentPage((prev) => Math.max(1, prev - 1));
                setTimeout(fetchLogs, 100);
              }}
              disabled={currentPage === 1}
            >
              Previous
            </button>
            <span className="page-info">Page {currentPage}</span>
            <button
              className="page-button"
              onClick={() => {
                setCurrentPage((prev) => prev + 1);
                setTimeout(fetchLogs, 100);
              }}
              disabled={logs.length < logsPerPage}
            >
              Next
            </button>
          </div>
        </>
      )}
    </div>
  );
};

export default SystemLogs;
