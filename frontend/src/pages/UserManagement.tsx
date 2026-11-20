import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import '../styling/UserManagement.css';

interface User {
  _id: string;
  name: string;
  email: string;
  role: string;
  status: string;
  created_at?: string;
  updated_at?: string;
  last_login?: string;
  is_email_verified?: boolean;
}

interface UserListResponse {
  users: User[];
  total: number;
  limit: number;
  offset: number;
}

const UserManagement: React.FC = () => {
  const navigate = useNavigate();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Pagination
  const [total, setTotal] = useState(0);
  const [currentPage, setCurrentPage] = useState(1);
  const usersPerPage = 20;

  // Filters
  const [searchQuery, setSearchQuery] = useState('');
  const [filterRole, setFilterRole] = useState('');
  const [filterStatus, setFilterStatus] = useState('');

  // Modal states
  const [showEditModal, setShowEditModal] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [showBulkModal, setShowBulkModal] = useState(false);
  const [selectedUser, setSelectedUser] = useState<User | null>(null);
  const [selectedUsers, setSelectedUsers] = useState<string[]>([]);

  // Form states
  const [editRole, setEditRole] = useState('');
  const [editStatus, setEditStatus] = useState('');
  const [bulkRole, setBulkRole] = useState('developer');
  const [newUser, setNewUser] = useState({
    name: '',
    email: '',
    password: '',
    role: 'developer'
  });

  const editModalRef = useRef<HTMLDivElement>(null);
  const createModalRef = useRef<HTMLDivElement>(null);

  const apiBase = import.meta.env.VITE_API_BASE || (((window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (window.location.port === "5173" || window.location.port === "4173")) ? "http://localhost:8000" : "");

  useEffect(() => {
    fetchUsers();
  }, [currentPage, searchQuery, filterRole, filterStatus]);

  const fetchUsers = async () => {
    setLoading(true);
    setError(null);

    try {
      const token = localStorage.getItem('token');
      if (!token) {
        navigate('/login');
        return;
      }

      const params = new URLSearchParams({
        limit: usersPerPage.toString(),
        offset: ((currentPage - 1) * usersPerPage).toString(),
      });

      if (searchQuery) params.append('search', searchQuery);
      if (filterRole) params.append('role', filterRole);
      if (filterStatus) params.append('status', filterStatus);

      const response = await fetch(
        `${apiBase}/api/v1/admin/users?${params.toString()}`,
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
        const data = await response.json();
        throw new Error(data.detail || 'Failed to fetch users');
      }

      const data: UserListResponse = await response.json();
      setUsers(data.users);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch users');
    } finally {
      setLoading(false);
    }
  };

  const handleUpdateRole = async () => {
    if (!selectedUser) return;

    try {
      const token = localStorage.getItem('token');
      const response = await fetch(
        `${apiBase}/api/v1/admin/users/${selectedUser._id}/role`,
        {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({ role: editRole }),
        }
      );

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || 'Failed to update role');
      }

      setSuccessMessage('User role updated successfully.');
      setShowEditModal(false);
      fetchUsers();
      setTimeout(() => setSuccessMessage(null), 3000);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update role');
    }
  };

  const handleUpdateStatus = async () => {
    if (!selectedUser) return;

    try {
      const token = localStorage.getItem('token');
      const response = await fetch(
        `${apiBase}/api/v1/admin/users/${selectedUser._id}/status`,
        {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({ status: editStatus }),
        }
      );

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || 'Failed to update status');
      }

      setSuccessMessage('User status updated successfully.');
      setShowEditModal(false);
      fetchUsers();
      setTimeout(() => setSuccessMessage(null), 3000);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update status');
    }
  };

  const handleBulkUpdate = async () => {
    if (selectedUsers.length === 0) return;

    try {
      const token = localStorage.getItem('token');
      const response = await fetch(
        `${apiBase}/api/v1/admin/users/bulk-role-update`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            user_ids: selectedUsers,
            role: bulkRole,
          }),
        }
      );

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || 'Failed to update roles');
      }

      const data = await response.json();
      setSuccessMessage(data.message);
      setShowBulkModal(false);
      setSelectedUsers([]);
      fetchUsers();
      setTimeout(() => setSuccessMessage(null), 3000);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update roles');
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();

    try {
      const token = localStorage.getItem('token');
      const response = await fetch(`${apiBase}/api/v1/admin/users`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(newUser),
      });

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || 'Failed to create user');
      }

      setSuccessMessage('User created successfully.');
      setShowCreateModal(false);
      setNewUser({ name: '', email: '', password: '', role: 'developer' });
      fetchUsers();
      setTimeout(() => setSuccessMessage(null), 3000);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create user');
    }
  };

  const handleDeleteUser = async () => {
    if (!selectedUser) return;

    try {
      const token = localStorage.getItem('token');
      const response = await fetch(
        `${apiBase}/api/v1/admin/users/${selectedUser._id}`,
        {
          method: 'DELETE',
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || 'Failed to delete user');
      }

      setSuccessMessage('User deleted successfully.');
      setShowDeleteConfirm(false);
      setSelectedUser(null);
      fetchUsers();
      setTimeout(() => setSuccessMessage(null), 3000);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete user');
    }
  };

  const openEditModal = (user: User) => {
    setSelectedUser(user);
    setEditRole(user.role);
    setEditStatus(user.status);
    setShowEditModal(true);
  };

  const openDeleteConfirm = (user: User) => {
    setSelectedUser(user);
    setShowDeleteConfirm(true);
  };

  const toggleUserSelection = (userId: string) => {
    setSelectedUsers((prev) =>
      prev.includes(userId)
        ? prev.filter((id) => id !== userId)
        : [...prev, userId]
    );
  };

  const selectAllUsers = () => {
    if (selectedUsers.length === users.length) {
      setSelectedUsers([]);
    } else {
      setSelectedUsers(users.map((u) => u._id));
    }
  };

  const formatDate = (dateString?: string) => {
    if (!dateString) return 'N/A';
    return new Date(dateString).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const totalPages = Math.ceil(total / usersPerPage);

  return (
    <div className="user-management-container user-management-workspace">
      {/* Header */}
      <div className="um-header">
        <h1>User Management</h1>
        <button className="um-back-button" onClick={() => navigate('/home')}>
          Back to Dashboard
        </button>
      </div>

      {/* Success/Error Messages */}
      {successMessage && (
        <div className="um-success-message">{successMessage}</div>
      )}
      {error && <div className="um-error-message">{error}</div>}

      {/* Action Bar */}
      <div className="um-action-bar">
        <button
          className="um-create-button"
          onClick={() => setShowCreateModal(true)}
        >
          + Create New User
        </button>
        {selectedUsers.length > 0 && (
          <button
            className="um-bulk-button"
            onClick={() => setShowBulkModal(true)}
          >
            Bulk Update Roles ({selectedUsers.length})
          </button>
        )}
      </div>

      {/* Filters */}
      <div className="um-filters">
        <input
          type="text"
          placeholder="Search by name or email..."
          value={searchQuery}
          onChange={(e) => {
            setSearchQuery(e.target.value);
            setCurrentPage(1);
          }}
          className="um-search-input"
        />
        <select
          value={filterRole}
          onChange={(e) => {
            setFilterRole(e.target.value);
            setCurrentPage(1);
          }}
          className="um-filter-select"
        >
          <option value="">All Roles</option>
          <option value="developer">Developer</option>
          <option value="admin">Admin</option>
        </select>
        <select
          value={filterStatus}
          onChange={(e) => {
            setFilterStatus(e.target.value);
            setCurrentPage(1);
          }}
          className="um-filter-select"
        >
          <option value="">All Statuses</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
          <option value="suspended">Suspended</option>
        </select>
      </div>

      {/* Users Table */}
      {loading ? (
        <div className="um-loading">Loading users...</div>
      ) : (
        <>
          <div className="um-table-container">
            <table className="um-table">
              <thead>
                <tr>
                  <th>
                    <input
                      type="checkbox"
                      checked={
                        users.length > 0 &&
                        selectedUsers.length === users.length
                      }
                      onChange={selectAllUsers}
                    />
                  </th>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Last Login</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((user) => (
                  <tr key={user._id}>
                    <td>
                      <input
                        type="checkbox"
                        checked={selectedUsers.includes(user._id)}
                        onChange={() => toggleUserSelection(user._id)}
                      />
                    </td>
                    <td>{user.name}</td>
                    <td>{user.email}</td>
                    <td>
                      <span className={`um-badge um-role-${user.role}`}>
                        {user.role}
                      </span>
                    </td>
                    <td>
                      <span className={`um-badge um-status-${user.status}`}>
                        {user.status}
                      </span>
                    </td>
                    <td>{formatDate(user.created_at)}</td>
                    <td>{formatDate(user.last_login)}</td>
                    <td className="um-actions">
                      <button
                        className="um-edit-btn"
                        onClick={() => openEditModal(user)}
                        title="Edit user"
                      >
                        Edit
                      </button>
                      <button
                        className="um-delete-btn"
                        onClick={() => openDeleteConfirm(user)}
                        title="Delete user"
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="um-pagination">
              <button
                disabled={currentPage === 1}
                onClick={() => setCurrentPage((p) => p - 1)}
              >
                Previous
              </button>
              <span>
                Page {currentPage} of {totalPages} ({total} users)
              </span>
              <button
                disabled={currentPage === totalPages}
                onClick={() => setCurrentPage((p) => p + 1)}
              >
                Next
              </button>
            </div>
          )}
        </>
      )}

      {/* Edit User Modal */}
      {showEditModal && selectedUser && (
        <div className="um-modal-overlay" onClick={() => setShowEditModal(false)}>
          <div
            className="um-modal"
            ref={editModalRef}
            onClick={(e) => e.stopPropagation()}
          >
            <h2>Edit User</h2>
            <div className="um-modal-content">
              <div className="um-user-info">
                <p>
                  <strong>Name:</strong> {selectedUser.name}
                </p>
                <p>
                  <strong>Email:</strong> {selectedUser.email}
                </p>
              </div>

              <div className="um-form-group">
                <label>Role:</label>
                <select
                  value={editRole}
                  onChange={(e) => setEditRole(e.target.value)}
                >
                  <option value="developer">Developer</option>
                  <option value="admin">Admin</option>
                </select>
                <button className="um-apply-btn" onClick={handleUpdateRole}>
                  Update Role
                </button>
              </div>

              <div className="um-form-group">
                <label>Status:</label>
                <select
                  value={editStatus}
                  onChange={(e) => setEditStatus(e.target.value)}
                >
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                  <option value="suspended">Suspended</option>
                </select>
                <button className="um-apply-btn" onClick={handleUpdateStatus}>
                  Update Status
                </button>
              </div>
            </div>

            <div className="um-modal-actions">
              <button
                className="um-cancel-btn"
                onClick={() => setShowEditModal(false)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Create User Modal */}
      {showCreateModal && (
        <div className="um-modal-overlay" onClick={() => setShowCreateModal(false)}>
          <div
            className="um-modal"
            ref={createModalRef}
            onClick={(e) => e.stopPropagation()}
          >
            <h2>Create New User</h2>
            <form onSubmit={handleCreateUser} className="um-modal-content">
              <div className="um-form-group">
                <label>Name:</label>
                <input
                  type="text"
                  value={newUser.name}
                  onChange={(e) =>
                    setNewUser({ ...newUser, name: e.target.value })
                  }
                  required
                  minLength={1}
                  maxLength={100}
                />
              </div>

              <div className="um-form-group">
                <label>Email:</label>
                <input
                  type="email"
                  value={newUser.email}
                  onChange={(e) =>
                    setNewUser({ ...newUser, email: e.target.value })
                  }
                  required
                />
              </div>

              <div className="um-form-group">
                <label>Password:</label>
                <input
                  type="password"
                  value={newUser.password}
                  onChange={(e) =>
                    setNewUser({ ...newUser, password: e.target.value })
                  }
                  required
                  minLength={6}
                  maxLength={100}
                />
              </div>

              <div className="um-form-group">
                <label>Role:</label>
                <select
                  value={newUser.role}
                  onChange={(e) =>
                    setNewUser({ ...newUser, role: e.target.value })
                  }
                >
                  <option value="developer">Developer</option>
                  <option value="admin">Admin</option>
                </select>
              </div>

              <div className="um-modal-actions">
                <button type="submit" className="um-submit-btn">
                  Create User
                </button>
                <button
                  type="button"
                  className="um-cancel-btn"
                  onClick={() => setShowCreateModal(false)}
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {showDeleteConfirm && selectedUser && (
        <div className="um-modal-overlay" onClick={() => setShowDeleteConfirm(false)}>
          <div className="um-modal um-confirm-modal" onClick={(e) => e.stopPropagation()}>
            <h2>Confirm Deletion</h2>
            <p>
              Are you sure you want to delete user{' '}
              <strong>{selectedUser.name}</strong> ({selectedUser.email})?
            </p>
            <p className="um-warning">This action cannot be undone.</p>
            <div className="um-modal-actions">
              <button className="um-delete-confirm-btn" onClick={handleDeleteUser}>
                Delete User
              </button>
              <button
                className="um-cancel-btn"
                onClick={() => setShowDeleteConfirm(false)}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Bulk Update Modal */}
      {showBulkModal && (
        <div className="um-modal-overlay" onClick={() => setShowBulkModal(false)}>
          <div className="um-modal" onClick={(e) => e.stopPropagation()}>
            <h2>Bulk Update Roles</h2>
            <div className="um-modal-content">
              <p>
                Update role for <strong>{selectedUsers.length}</strong> selected
                user(s)
              </p>
              <div className="um-form-group">
                <label>New Role:</label>
                <select
                  value={bulkRole}
                  onChange={(e) => setBulkRole(e.target.value)}
                >
                  <option value="developer">Developer</option>
                  <option value="admin">Admin</option>
                </select>
              </div>
            </div>
            <div className="um-modal-actions">
              <button className="um-submit-btn" onClick={handleBulkUpdate}>
                Apply to All
              </button>
              <button
                className="um-cancel-btn"
                onClick={() => setShowBulkModal(false)}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default UserManagement;
