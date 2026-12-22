"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Bell, CalendarDays, Check, CheckSquare, Clock3, Database,
  Eye, LayoutDashboard, LogOut, RefreshCw, Search, Shield,
  Trash2, UserCheck, UserX, Users, X,
} from "lucide-react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type AdminUser = {
  id: number;
  public_id: string;
  full_name: string;
  username: string;
  email: string;
  phone?: string | null;
  is_admin?: boolean;
  is_active?: boolean;
};

type AdminOverview = {
  total_users: number;
  active_users: number;
  total_tasks: number;
  completed_tasks: number;
  pending_tasks: number;
  total_schedules: number;
  total_notifications: number;
  total_focus_minutes: number;
};

type AdminUserRow = {
  id: number;
  public_id: string;
  full_name: string;
  username: string;
  email: string;
  phone: string | null;
  is_admin: boolean;
  is_active: boolean;
  created_at: string;
  task_count: number;
  completed_tasks: number;
  schedule_count: number;
  focus_minutes: number;
};

type AdminTaskRow = {
  id: number;
  title: string;
  category: string;
  priority: string;
  duration_minutes: number;
  completed: boolean;
  due_date: string | null;
  created_at: string;
  owner_id: number;
  owner_public_id: string;
  owner_username: string;
  owner_name: string;
};

type AdminScheduleRow = {
  id: number;
  title: string;
  schedule_date: string;
  start_time: string;
  end_time: string;
  notes: string | null;
  owner_id: number;
  owner_public_id: string;
  owner_username: string;
  owner_name: string;
};

type AdminNotificationRow = {
  id: number;
  title: string;
  message: string;
  created_at: string;
  read: boolean;
  owner_id: number;
  owner_public_id: string;
  owner_username: string;
  owner_name: string;
};

type UserDetail = {
  user: Omit<AdminUserRow, "task_count" | "completed_tasks" | "schedule_count" | "focus_minutes">;
  tasks: { id: number; title: string; category: string; priority: string; duration_minutes: number; completed: boolean; due_date: string | null; created_at: string }[];
  schedules: { id: number; title: string; schedule_date: string; start_time: string; end_time: string; notes: string | null }[];
  notifications: { id: number; title: string; message: string; created_at: string; read: boolean }[];
  time_entries: { id: number; task_id: number | null; minutes: number; entry_date: string }[];
};

type AdminTab = "overview" | "users" | "tasks" | "schedules" | "notifications";

export function AdminDashboard({
  user,
  token,
  onLogout,
}: {
  user: AdminUser;
  token: string;
  onLogout: () => void;
}) {
  const [tab, setTab] = useState<AdminTab>("overview");
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [users, setUsers] = useState<AdminUserRow[]>([]);
  const [tasks, setTasks] = useState<AdminTaskRow[]>([]);
  const [schedules, setSchedules] = useState<AdminScheduleRow[]>([]);
  const [notifications, setNotifications] = useState<AdminNotificationRow[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<UserDetail | null>(null);
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const showToast = (type: "success" | "error", text: string) => {
    setToast({ type, text });
    window.setTimeout(() => setToast(null), 2800);
  };

  const loadAll = useCallback(async () => {
    setBusy(true);
    const headers = { Authorization: `Bearer ${token}` };
    try {
      const [ovRes, uRes, tRes, sRes, nRes] = await Promise.all([
        fetch(`${API_URL}/api/admin/overview`, { headers }),
        fetch(`${API_URL}/api/admin/users`, { headers }),
        fetch(`${API_URL}/api/admin/tasks`, { headers }),
        fetch(`${API_URL}/api/admin/schedules`, { headers }),
        fetch(`${API_URL}/api/admin/notifications`, { headers }),
      ]);
      if (ovRes.ok) setOverview(await ovRes.json());
      if (uRes.ok) setUsers(await uRes.json());
      if (tRes.ok) setTasks(await tRes.json());
      if (sRes.ok) setSchedules(await sRes.json());
      if (nRes.ok) setNotifications(await nRes.json());
    } finally {
      setBusy(false);
    }
  }, [token]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function inspectUser(userId: number) {
    const res = await fetch(`${API_URL}/api/admin/users/${userId}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.ok) {
      setSelectedDetail(await res.json());
    } else {
      showToast("error", "Could not load user database records");
    }
  }

  async function toggleUserStatus(row: AdminUserRow) {
    const res = await fetch(`${API_URL}/api/admin/users/${row.id}/status`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ is_active: !row.is_active }),
    });
    if (res.ok) {
      showToast("success", `${row.username} is now ${!row.is_active ? "active" : "deactivated"}`);
      await loadAll();
      if (selectedDetail?.user.id === row.id) await inspectUser(row.id);
    } else {
      const data = await res.json().catch(() => ({}));
      showToast("error", data.detail || "Unable to update user status");
    }
  }

  async function deleteUser(row: AdminUserRow) {
    if (!window.confirm(`Delete user "${row.username}" (${row.public_id}) and all their records?`)) return;
    const res = await fetch(`${API_URL}/api/admin/users/${row.id}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.ok) {
      showToast("success", `Deleted user ${row.username}`);
      if (selectedDetail?.user.id === row.id) setSelectedDetail(null);
      await loadAll();
    } else {
      const data = await res.json().catch(() => ({}));
      showToast("error", data.detail || "Unable to delete user");
    }
  }

  const q = query.trim().toLowerCase();
  const filteredUsers = q
    ? users.filter((u) =>
        u.username.toLowerCase().includes(q) ||
        u.full_name.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q) ||
        u.public_id.toLowerCase().includes(q)
      )
    : users;
  const filteredTasks = q
    ? tasks.filter((t) =>
        t.title.toLowerCase().includes(q) ||
        t.owner_username.toLowerCase().includes(q) ||
        t.owner_public_id.toLowerCase().includes(q)
      )
    : tasks;

  return (
    <main className="app-shell admin-shell">
      {toast && (
        <div className={`toast ${toast.type}`}>
          {toast.type === "success" ? <Check size={18} /> : <X size={18} />}
          <span>{toast.text}</span>
        </div>
      )}
      <aside className="sidebar admin-sidebar">
        <div className="sidebar-brand">
          <div className="brand-icon admin-icon"><Shield /></div>
          <div><strong>FocusFlow</strong><span>Admin Console</span></div>
        </div>
        <p className="nav-label">Database Access</p>
        <nav>
          <button className={tab === "overview" ? "admin-nav active" : "admin-nav"} onClick={() => setTab("overview")}><LayoutDashboard />Overview</button>
          <button className={tab === "users" ? "admin-nav active" : "admin-nav"} onClick={() => setTab("users")}><Users />Users Database</button>
          <button className={tab === "tasks" ? "admin-nav active" : "admin-nav"} onClick={() => setTab("tasks")}><CheckSquare />All Tasks</button>
          <button className={tab === "schedules" ? "admin-nav active" : "admin-nav"} onClick={() => setTab("schedules")}><CalendarDays />All Schedules</button>
          <button className={tab === "notifications" ? "admin-nav active" : "admin-nav"} onClick={() => setTab("notifications")}><Bell />Notifications</button>
        </nav>
        <div className="focus-card admin-badge-card">
          <div className="focus-icon"><Database /></div>
          <strong>Single Admin Mode</strong>
          <p>Full read &amp; management access to all user databases.</p>
        </div>
        <button className="logout-button admin-logout" onClick={onLogout}><LogOut />Log out</button>
      </aside>

      <section className="workspace">
        <header className="topbar admin-topbar">
          <div>
            <strong>Admin Control Center</strong>
            <span>Signed in as {user.username} ({user.public_id})</span>
          </div>
          <div className="topbar-actions">
            <button className="admin-refresh-btn" onClick={() => void loadAll()} disabled={busy}>
              <RefreshCw size={15} className={busy ? "spin" : ""} /> Refresh
            </button>
            <div className="profile-pill">
              <div className="avatar admin-avatar"><Shield size={16} /></div>
              <div><strong>{user.full_name}</strong><span>SUPER ADMIN</span></div>
            </div>
          </div>
        </header>

        <div className="dashboard">
          <div className="welcome-row">
            <div>
              <p className="eyebrow">ADMINISTRATOR PROFILE</p>
              <h1>System Database Overview</h1>
              <p>Monitor and manage every user, task, schedule, and notification across FocusFlow.</p>
            </div>
            {(tab === "users" || tab === "tasks") && (
              <div className="admin-search">
                <Search size={16} />
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={tab === "users" ? "Search users..." : "Search tasks or owners..."}
                />
              </div>
            )}
          </div>

          <div className="metric-grid">
            <AdminMetric title="Total Users" value={overview?.total_users ?? 0} note={`${overview?.active_users ?? 0} active`} icon={<Users />} tone="indigo" />
            <AdminMetric title="Total Tasks" value={overview?.total_tasks ?? 0} note={`${overview?.completed_tasks ?? 0} completed`} icon={<CheckSquare />} tone="green" />
            <AdminMetric title="Schedules" value={overview?.total_schedules ?? 0} note="Across all accounts" icon={<CalendarDays />} tone="orange" />
            <AdminMetric title="Focus Minutes" value={overview?.total_focus_minutes ?? 0} note={`${overview?.total_notifications ?? 0} notifications`} icon={<Clock3 />} tone="red" />
          </div>

          {tab === "overview" && (
            <div className="dashboard-grid">
              <section className="card">
                <div className="section-heading">
                  <div><h2>Registered Users</h2><p>Click any user to inspect their database records</p></div>
                  <span className="count-badge">{users.length} accounts</span>
                </div>
                <div className="admin-table-wrap">
                  <table className="admin-table">
                    <thead>
                      <tr><th>ID</th><th>User</th><th>Email</th><th>Role</th><th>Tasks</th><th>Action</th></tr>
                    </thead>
                    <tbody>
                      {users.map((row) => (
                        <tr key={row.id}>
                          <td className="mono">{row.public_id}</td>
                          <td><strong>{row.full_name}</strong><small>{row.username}</small></td>
                          <td>{row.email}</td>
                          <td><span className={`role-pill ${row.is_admin ? "admin" : "user"}`}>{row.is_admin ? "Admin" : "User"}</span></td>
                          <td>{row.completed_tasks}/{row.task_count}</td>
                          <td><button className="admin-action-btn" onClick={() => void inspectUser(row.id)}><Eye size={14} /> View</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
              <section className="card">
                <div className="section-heading"><div><h2>Recent Activity</h2><p>Latest notifications across users</p></div></div>
                <div className="task-list">
                  {notifications.slice(0, 6).map((n) => (
                    <div className="admin-mini-item" key={n.id}>
                      <strong>{n.title}</strong>
                      <span>{n.message}</span>
                      <small>{n.owner_username} ({n.owner_public_id})</small>
                    </div>
                  ))}
                  {notifications.length === 0 && <div className="empty-state compact"><Bell /><strong>No activity yet</strong></div>}
                </div>
              </section>
            </div>
          )}

          {tab === "users" && (
            <section className="card">
              <div className="section-heading">
                <div><h2>Users Database</h2><p>Complete list of registered accounts (password hashes are never exposed)</p></div>
                <span className="count-badge">{filteredUsers.length} shown</span>
              </div>
              <div className="admin-table-wrap">
                <table className="admin-table">
                  <thead>
                    <tr><th>ID</th><th>Name / Username</th><th>Email</th><th>Role</th><th>Status</th><th>Tasks</th><th>Schedules</th><th>Actions</th></tr>
                  </thead>
                  <tbody>
                    {filteredUsers.map((row) => (
                      <tr key={row.id}>
                        <td className="mono">{row.public_id}</td>
                        <td><strong>{row.full_name}</strong><small>@{row.username}</small></td>
                        <td>{row.email}</td>
                        <td><span className={`role-pill ${row.is_admin ? "admin" : "user"}`}>{row.is_admin ? "Admin" : "User"}</span></td>
                        <td><span className={`status-pill ${row.is_active ? "active" : "inactive"}`}>{row.is_active ? "Active" : "Disabled"}</span></td>
                        <td>{row.completed_tasks}/{row.task_count}</td>
                        <td>{row.schedule_count}</td>
                        <td className="admin-actions-cell">
                          <button className="admin-action-btn" onClick={() => void inspectUser(row.id)} title="View database"><Eye size={14} /></button>
                          {!row.is_admin && (
                            <>
                              <button className="admin-action-btn" onClick={() => void toggleUserStatus(row)} title={row.is_active ? "Deactivate" : "Activate"}>
                                {row.is_active ? <UserX size={14} /> : <UserCheck size={14} />}
                              </button>
                              <button className="admin-action-btn danger" onClick={() => void deleteUser(row)} title="Delete user">
                                <Trash2 size={14} />
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {tab === "tasks" && (
            <section className="card">
              <div className="section-heading">
                <div><h2>All User Tasks</h2><p>Read-only view across every account</p></div>
                <span className="count-badge">{filteredTasks.length} tasks</span>
              </div>
              <div className="admin-table-wrap">
                <table className="admin-table">
                  <thead>
                    <tr><th>Owner</th><th>Task Title</th><th>Priority</th><th>Duration</th><th>Due Date</th><th>Status</th></tr>
                  </thead>
                  <tbody>
                    {filteredTasks.map((t) => (
                      <tr key={t.id}>
                        <td><strong>{t.owner_username}</strong><small>{t.owner_public_id}</small></td>
                        <td>{t.title}</td>
                        <td><span className={`priority ${t.priority.toLowerCase()}`}>{t.priority}</span></td>
                        <td>{t.duration_minutes} min</td>
                        <td>{t.due_date || "—"}</td>
                        <td><span className={`status-pill ${t.completed ? "active" : "inactive"}`}>{t.completed ? "Done" : "Pending"}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {filteredTasks.length === 0 && <div className="empty-state compact"><CheckSquare /><strong>No tasks found</strong></div>}
              </div>
            </section>
          )}

          {tab === "schedules" && (
            <section className="card">
              <div className="section-heading">
                <div><h2>All User Schedules</h2><p>Scheduled blocks across every account</p></div>
                <span className="count-badge">{schedules.length} blocks</span>
              </div>
              <div className="admin-table-wrap">
                <table className="admin-table">
                  <thead>
                    <tr><th>Owner</th><th>Title</th><th>Date</th><th>Time</th><th>Notes</th></tr>
                  </thead>
                  <tbody>
                    {schedules.map((s) => (
                      <tr key={s.id}>
                        <td><strong>{s.owner_username}</strong><small>{s.owner_public_id}</small></td>
                        <td>{s.title}</td>
                        <td>{s.schedule_date}</td>
                        <td>{s.start_time.slice(0, 5)} – {s.end_time.slice(0, 5)}</td>
                        <td>{s.notes || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {schedules.length === 0 && <div className="empty-state compact"><CalendarDays /><strong>No schedules found</strong></div>}
              </div>
            </section>
          )}

          {tab === "notifications" && (
            <section className="card">
              <div className="section-heading">
                <div><h2>All Notifications</h2><p>System-wide in-app notifications</p></div>
                <span className="count-badge">{notifications.length} items</span>
              </div>
              <div className="admin-table-wrap">
                <table className="admin-table">
                  <thead>
                    <tr><th>Owner</th><th>Title</th><th>Message</th><th>Status</th><th>Created</th></tr>
                  </thead>
                  <tbody>
                    {notifications.map((n) => (
                      <tr key={n.id}>
                        <td><strong>{n.owner_username}</strong><small>{n.owner_public_id}</small></td>
                        <td>{n.title}</td>
                        <td>{n.message}</td>
                        <td><span className={`status-pill ${n.read ? "active" : "inactive"}`}>{n.read ? "Read" : "Unread"}</span></td>
                        <td>{new Date(n.created_at).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      </section>

      {selectedDetail && (
        <div className="admin-modal-backdrop" onClick={() => setSelectedDetail(null)}>
          <div className="admin-modal" onClick={(e) => e.stopPropagation()}>
            <div className="admin-modal-head">
              <div>
                <p className="eyebrow">USER DATABASE RECORD</p>
                <h2>{selectedDetail.user.full_name} <span className="mono">({selectedDetail.user.public_id})</span></h2>
                <p>@{selectedDetail.user.username} · {selectedDetail.user.email}</p>
              </div>
              <button className="delete-button" onClick={() => setSelectedDetail(null)} aria-label="Close"><X /></button>
            </div>
            <div className="admin-modal-body">
              <h3>Tasks ({selectedDetail.tasks.length})</h3>
              {selectedDetail.tasks.length ? (
                <div className="admin-detail-list">
                  {selectedDetail.tasks.map((t) => (
                    <div key={t.id} className="admin-detail-row">
                      <span>{t.title}</span>
                      <small>{t.priority} · {t.duration_minutes}m · {t.completed ? "Completed" : "Pending"}</small>
                    </div>
                  ))}
                </div>
              ) : <p className="muted-note">No tasks.</p>}

              <h3>Schedules ({selectedDetail.schedules.length})</h3>
              {selectedDetail.schedules.length ? (
                <div className="admin-detail-list">
                  {selectedDetail.schedules.map((s) => (
                    <div key={s.id} className="admin-detail-row">
                      <span>{s.title}</span>
                      <small>{s.schedule_date} · {s.start_time.slice(0, 5)}–{s.end_time.slice(0, 5)}</small>
                    </div>
                  ))}
                </div>
              ) : <p className="muted-note">No schedules.</p>}

              <h3>Notifications ({selectedDetail.notifications.length})</h3>
              {selectedDetail.notifications.length ? (
                <div className="admin-detail-list">
                  {selectedDetail.notifications.map((n) => (
                    <div key={n.id} className="admin-detail-row">
                      <span>{n.title}: {n.message}</span>
                      <small>{n.read ? "Read" : "Unread"}</small>
                    </div>
                  ))}
                </div>
              ) : <p className="muted-note">No notifications.</p>}
            </div>
          </div>
        </div>
      )}
    </main>
  );
}

function AdminMetric({ title, value, note, icon, tone }: { title: string; value: number; note: string; icon: React.ReactNode; tone: string }) {
  return (
    <div className="metric-card">
      <div><p>{title}</p><strong>{value}</strong><span>{note}</span></div>
      <div className={`metric-icon ${tone}`}>{icon}</div>
    </div>
  );
}
