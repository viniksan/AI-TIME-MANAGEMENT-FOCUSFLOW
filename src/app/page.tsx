"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  BrainCircuit, CalendarDays, Check, CheckSquare, ChevronRight, Clock3,
  LayoutDashboard, LogOut, Menu, Plus, Shield, Sparkles, Target, TrendingUp,
  X, Eye, EyeOff, Trash2, Pencil, Bell,
} from "lucide-react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AdminDashboard } from "@/components/AdminDashboard";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type AuthUser = { id: number; public_id: string; full_name: string; username: string; email: string; phone?: string | null; is_admin?: boolean; is_active?: boolean };
type Task = { id: number; title: string; category: string; priority: "High" | "Medium" | "Low"; duration_minutes: number; completed: boolean; due_date: string | null; created_at: string };
type Schedule = { id: number; title: string; start_time: string; end_time: string; notes: string | null };
type AppNotification = { id: number; title: string; message: string; created_at: string; read: boolean };
type Dashboard = {
  user: AuthUser; date: string; productivity_score: number; total_tasks: number; completed_tasks: number;
  pending_tasks: number; overdue_tasks: number; today_minutes: number;
  today_schedule: Schedule[]; weekly_productivity: { label: string; score: number }[];
  recommendations: string[];
};

export default function Home() {
  const [authMode, setAuthMode] = useState<"login" | "register" | "admin">("login");
  const [token, setToken] = useState("");
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [booting, setBooting] = useState(true);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem("focusflow_token") || sessionStorage.getItem("focusflow_token");
    if (!saved) {
      queueMicrotask(() => setBooting(false));
      return;
    }
    fetch(`${API_URL}/api/auth/me`, { headers: { Authorization: `Bearer ${saved}` } })
      .then(async (res) => {
        if (!res.ok) throw new Error();
        setToken(saved);
        setCurrentUser(await res.json());
      })
      .catch(() => {
        localStorage.removeItem("focusflow_token");
        sessionStorage.removeItem("focusflow_token");
      })
      .finally(() => setBooting(false));
  }, []);

  async function logout() {
    if (token) await fetch(`${API_URL}/api/auth/logout`, { method: "POST", headers: { Authorization: `Bearer ${token}` } }).catch(() => null);
    localStorage.removeItem("focusflow_token");
    sessionStorage.removeItem("focusflow_token");
    setToken("");
    setCurrentUser(null);
  }

  if (booting) return <LoadingScreen />;
  if (!currentUser) return (
    <AuthScreen mode={authMode} setMode={setAuthMode} onAuthenticated={(nextToken, user) => {
      setToken(nextToken);
      setCurrentUser(user);
    }} />
  );
  if (currentUser.is_admin) return (
    <AdminDashboard user={currentUser} token={token} onLogout={logout} />
  );
  return <DashboardApp user={currentUser} token={token} onLogout={logout} menuOpen={menuOpen} setMenuOpen={setMenuOpen} />;
}

function LoadingScreen() {
  return <main className="auth-shell"><div className="loading-mark"><BrainCircuit /></div><p>Loading your workspace...</p></main>;
}

function formatApiError(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: unknown[] };
    if (first?.msg) {
      const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : null;
      return field && typeof field === "string" ? `${field}: ${first.msg}` : first.msg;
    }
  }
  return fallback;
}

function formatFetchError(error: unknown, fallback: string): string {
  if (error instanceof TypeError) {
    return process.env.NODE_ENV === "production"
      ? "Cannot connect to the API. Deploy the FastAPI backend and set NEXT_PUBLIC_API_URL in Vercel."
      : `Cannot connect to the API at ${API_URL}. Make sure the FastAPI backend is running.`;
  }
  return error instanceof Error ? error.message : fallback;
}

function AuthScreen({ mode, setMode, onAuthenticated }: {
  mode: "login" | "register" | "admin";
  setMode: (mode: "login" | "register" | "admin") => void;
  onAuthenticated: (token: string, user: AuthUser) => void;
}) {
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [forgot, setForgot] = useState(false);
  const [resetToken, setResetToken] = useState("");
  const [registeredId, setRegisteredId] = useState("");

  function switchMode(nextMode: "login" | "register" | "admin") {
    setMode(nextMode);
    setToast(null);
    setShowPassword(false);
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setToast(null);
    const form = new FormData(e.currentTarget);
    const endpoint = mode === "register" ? "/api/auth/register" : "/api/auth/login";
    const body = mode === "register"
      ? {
          full_name: form.get("full_name"), username: form.get("username"), email: form.get("email"),
          password: form.get("password"), confirm_password: form.get("confirm_password"),
        }
      : { identifier: form.get("identifier"), password: form.get("password"), remember_me: remember };
    try {
      const res = await fetch(`${API_URL}${endpoint}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(formatApiError(data.detail, "Request failed"));
      if (mode === "register") {
        setRegisteredId(data.user.public_id);
        setToast({ type: "success", text: `Welcome to FocusFlow, ${data.user.full_name}! Your User ID is ${data.user.public_id}` });
        setTimeout(() => switchMode("login"), 2200);
      } else {
        if (mode === "admin" && !data.user?.is_admin) {
          throw new Error("Admin access only. Sign in with the admin credentials.");
        }
        if (remember) localStorage.setItem("focusflow_token", data.access_token);
        else sessionStorage.setItem("focusflow_token", data.access_token);
        setToast({ type: "success", text: "Welcome back! Opening your dashboard..." });
        onAuthenticated(data.access_token, data.user);
      }
    } catch (error) {
      setToast({ type: "error", text: formatFetchError(error, "Unable to continue") });
    } finally {
      setBusy(false);
    }
  }

  async function requestReset(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const res = await fetch(`${API_URL}/api/auth/forgot-password`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: form.get("email") }),
    });
    const data = await res.json();
    setResetToken(data.reset_token || "");
    setToast({ type: "success", text: data.reset_token ? "Reset token generated below." : "If the email exists, reset instructions were generated." });
  }

  async function resetPassword(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const res = await fetch(`${API_URL}/api/auth/reset-password`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: form.get("token"), new_password: form.get("new_password") }),
    });
    const data = await res.json();
    if (!res.ok) setToast({ type: "error", text: data.detail });
    else { setToast({ type: "success", text: "Password reset successful." }); setForgot(false); }
  }

  return (
    <main className="auth-shell">
      <div className="auth-orb orb-one" /><div className="auth-orb orb-two" />
      {toast && <div className={`toast ${toast.type}`}>{toast.type === "success" ? <Check size={18} /> : <X size={18} />}<span>{toast.text}</span></div>}
      <section className="auth-card">
        <div className="brand"><div className="brand-icon"><BrainCircuit /></div><div><strong>FocusFlow</strong><span>AI Time Management</span></div></div>
        {forgot ? (
          <div className="auth-form-wrap">
            <button className="text-button" onClick={() => setForgot(false)}>← Back to login</button>
            <h1>Reset password</h1><p>Enter your account email to generate a secure reset token.</p>
            <form onSubmit={requestReset} className="auth-form">
              <label>Email address<input name="email" type="email" placeholder="you@example.com" required /></label>
              <button className="primary-button" type="submit">Generate reset token</button>
            </form>
            {resetToken && <form onSubmit={resetPassword} className="auth-form">
              <label>Reset token<input name="token" defaultValue={resetToken} required /></label>
              <label>New password<div className="password-field"><input name="new_password" type={showPassword ? "text" : "password"} minLength={8} required /><button type="button" onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff /> : <Eye />}</button></div></label>
              <button className="primary-button" type="submit">Update password</button>
            </form>}
          </div>
        ) : (
          <>
            <div className="auth-tabs three"><button className={mode === "login" ? "active" : ""} onClick={() => switchMode("login")}>Sign in</button><button className={mode === "register" ? "active" : ""} onClick={() => switchMode("register")}>Create account</button><button className={mode === "admin" ? "active" : ""} onClick={() => switchMode("admin")}>Admin</button></div>
            {mode === "admin" ? (
              <>
                <div className="auth-heading">
                  <h1>Admin Portal</h1>
                  <p>Single-admin access to view and manage user databases.</p>
                </div>
                <div className="admin-status-note">
                  <Shield size={16} />
                  <span>Admin login only · Registration is disabled</span>
                </div>
                <form key="admin-login" onSubmit={submit} className="auth-form">
                  <label>Admin username<input name="identifier" placeholder="viniksan" required /></label>
                  <label>Password<div className="password-field"><input name="password" type={showPassword ? "text" : "password"} placeholder="••••••••" required /><button type="button" onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff /> : <Eye />}</button></div></label>
                  <button className="primary-button" type="submit" disabled={busy}>{busy ? <span className="spinner" /> : <>Open Admin Console<ChevronRight /></>}</button>
                </form>
              </>
            ) : (
            <>
            <div className="auth-heading"><h1>{mode === "login" ? "Welcome back" : "Create your account"}</h1><p>{mode === "login" ? "Sign in to your personalized workspace." : "Start organizing your time with AI."}</p></div>
            {registeredId && <div className="success-id"><Check /><div><strong>Registration successful</strong><span>Your User ID: {registeredId}</span></div></div>}
            <form key={mode} onSubmit={submit} className="auth-form">
              {mode === "register" && <>
                <label>Full name<input name="full_name" placeholder="Alex Morgan" minLength={2} required /></label>
                <label>Username<input name="username" placeholder="alex.morgan" pattern="[A-Za-z0-9_.-]+" minLength={3} required /></label>
              </>}
              <label>{mode === "login" ? "User ID, username or email" : "Email address"}<input name={mode === "login" ? "identifier" : "email"} type={mode === "login" ? "text" : "email"} placeholder={mode === "login" ? "ATM10001 or alex@email.com" : "alex@example.com"} required /></label>
              <label>Password<div className="password-field"><input name="password" type={showPassword ? "text" : "password"} minLength={mode === "register" ? 8 : 1} placeholder="••••••••" required /><button type="button" onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff /> : <Eye />}</button></div></label>
              {mode === "register" ? (
                <label>Confirm password<div className="password-field"><input name="confirm_password" type={showPassword ? "text" : "password"} minLength={8} placeholder="••••••••" required /></div></label>
              ) : (
                <div className="form-options"><label className="check-label"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /><span>Remember me</span></label><button type="button" className="text-button" onClick={() => setForgot(true)}>Forgot password?</button></div>
              )}
              <button className="primary-button" type="submit" disabled={busy}>{busy ? <span className="spinner" /> : <>{mode === "login" ? "Sign in" : "Create account"}<ChevronRight /></>}</button>
            </form>
            </>
            )}
          </>
        )}
      </section>
    </main>
  );
}

function DashboardApp({ user, token, onLogout, menuOpen, setMenuOpen }: {
  user: AuthUser; token: string; onLogout: () => void; menuOpen: boolean; setMenuOpen: (open: boolean) => void;
}) {
  const [data, setData] = useState<Dashboard | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [editingTaskId, setEditingTaskId] = useState<number | null>(null);
  const [toast, setToast] = useState("");
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  const load = useCallback(async () => {
    const headers = { Authorization: `Bearer ${token}` };
    const [dashRes, tasksRes, notificationsRes] = await Promise.all([
      fetch(`${API_URL}/api/dashboard`, { headers }),
      fetch(`${API_URL}/api/tasks`, { headers }),
      fetch(`${API_URL}/api/notifications`, { headers }),
    ]);
    if (dashRes.ok) setData(await dashRes.json());
    if (tasksRes.ok) setTasks(await tasksRes.json());
    if (notificationsRes.ok) setNotifications(await notificationsRes.json());
  }, [token]);
  useEffect(() => {
    const initialLoad = window.setTimeout(() => void load(), 0);
    const timer = window.setInterval(load, 15000);
    return () => {
      window.clearTimeout(initialLoad);
      window.clearInterval(timer);
    };
  }, [load]);

  async function markNotificationRead(notification: AppNotification) {
    if (!notification.read) {
      await fetch(`${API_URL}/api/notifications/${notification.id}/read`, {
        method: "PATCH",
        headers: { Authorization: `Bearer ${token}` },
      });
      setNotifications((current) => current.map((item) => item.id === notification.id ? { ...item, read: true } : item));
    }
  }

  async function addTask(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const res = await fetch(`${API_URL}/api/tasks`, {
      method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({
        title: form.get("title"),
        priority: form.get("priority"),
        duration_minutes: Number(form.get("duration")),
        due_date: form.get("due_date") || null,
      }),
    });
    if (res.ok) { setShowForm(false); setToast("Task added successfully"); await load(); setTimeout(() => setToast(""), 2200); }
  }
  async function toggleTask(task: Task) {
    await fetch(`${API_URL}/api/tasks/${task.id}`, {
      method: "PATCH", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ completed: !task.completed }),
    });
    await load();
  }
  async function deleteTask(id: number) {
    await fetch(`${API_URL}/api/tasks/${id}`, { method: "DELETE", headers: { Authorization: `Bearer ${token}` } });
    await load();
  }
  async function updateTask(e: FormEvent<HTMLFormElement>, id: number) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const dueDate = String(form.get("due_date") || "");
    const res = await fetch(`${API_URL}/api/tasks/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({
        title: form.get("title"),
        priority: form.get("priority"),
        duration_minutes: Number(form.get("duration")),
        due_date: dueDate || null,
      }),
    });
    if (res.ok) {
      setEditingTaskId(null);
      setToast("Task updated successfully");
      await load();
      setTimeout(() => setToast(""), 2200);
    }
  }

  return (
    <main className="app-shell">
      {toast && <div className="toast success"><Check size={18} /><span>{toast}</span></div>}
      <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
        <div className="sidebar-brand"><div className="brand-icon"><BrainCircuit /></div><div><strong>FocusFlow</strong><span>AI Time Management</span></div><button onClick={() => setMenuOpen(false)} className="mobile-close"><X /></button></div>
        <p className="nav-label">Workspace</p>
        <nav>
          <a className="active" href="#dashboard"><LayoutDashboard />Dashboard</a>
          <a href="#tasks"><CheckSquare />My Tasks</a>
          <a href="#schedule"><CalendarDays />Schedule</a>
          <a href="#insights"><TrendingUp />Productivity</a>
        </nav>
        <div className="focus-card"><div className="focus-icon"><Sparkles /></div><strong>Stay focused!</strong><p>Small steps every day create big results.</p></div>
        <button className="logout-button" onClick={onLogout}><LogOut />Log out</button>
      </aside>
      {menuOpen && <button className="sidebar-backdrop" aria-label="Close menu" onClick={() => setMenuOpen(false)} />}
      <section className="workspace">
        <header className="topbar">
          <button className="menu-button" onClick={() => setMenuOpen(true)}><Menu /></button>
          <div><strong>{data ? new Date(`${data.date}T12:00:00`).toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" }) : "Today"}</strong><span>Personal workspace</span></div>
          <div className="topbar-actions">
            <div className="notification-wrap">
              <button className="notification-button" aria-label="Notifications" onClick={() => setNotificationsOpen(!notificationsOpen)}>
                <Bell />
                {notifications.some((item) => !item.read) && <span className="notification-dot" />}
              </button>
              {notificationsOpen && <div className="notification-panel">
                <div className="notification-panel-head"><strong>Notifications</strong><span>{notifications.filter((item) => !item.read).length} new</span></div>
                {notifications.length ? notifications.map((item) => <button key={item.id} className={`notification-item ${item.read ? "" : "unread"}`} onClick={() => markNotificationRead(item)}>
                  <span className="notification-symbol"><Bell /></span>
                  <span className="notification-copy"><strong>{item.title}</strong><span>{item.message}</span><small>{new Date(item.created_at).toLocaleString()}</small></span>
                </button>) : <div className="notification-empty">You&apos;re all caught up.</div>}
              </div>}
            </div>
            <div className="profile-pill"><div className="avatar">{user.full_name.charAt(0).toUpperCase()}</div><div><strong>{user.full_name}</strong><span>{user.public_id}</span></div></div>
          </div>
        </header>
        <div className="dashboard" id="dashboard">
          <div className="welcome-row"><div><p className="eyebrow">YOUR DAILY OVERVIEW</p><h1>Welcome back, {user.full_name.split(" ")[0]} <span>👋</span></h1><p>Plan your day, protect your focus, and finish strong.</p></div><button className="primary-button add-button" onClick={() => setShowForm(!showForm)}><Plus />Add new task</button></div>
          {showForm && <form onSubmit={addTask} className="task-form"><input name="title" placeholder="What needs to get done?" required /><select name="priority" defaultValue="Medium"><option>High</option><option>Medium</option><option>Low</option></select><input name="duration" type="number" min="5" max="1440" defaultValue="60" aria-label="Duration" /><input name="due_date" type="date" aria-label="Due date" /><button className="primary-button" type="submit">Save task</button></form>}
          <div className="metric-grid">
            <Metric title="Total tasks" value={data?.total_tasks ?? 0} note="All tasks" icon={<CheckSquare />} tone="indigo" />
            <Metric title="Completed" value={data?.completed_tasks ?? 0} note="Tasks finished" icon={<Check />} tone="green" />
            <Metric title="Pending" value={data?.pending_tasks ?? 0} note="Tasks remaining" icon={<Clock3 />} tone="orange" />
            <Metric title="Overdue" value={data?.overdue_tasks ?? 0} note="Needs attention" icon={<Target />} tone="red" />
          </div>
          <div className="dashboard-grid">
            <section className="card task-card" id="tasks"><div className="section-heading"><div><h2>Today&apos;s tasks</h2><p>Manage your daily activities</p></div><span className="count-badge">{tasks.length} tasks</span></div>
              <div className="task-list">{tasks.map((task) => editingTaskId === task.id ? (
                <form className="task-edit-form" key={task.id} onSubmit={(event) => updateTask(event, task.id)}>
                  <input name="title" defaultValue={task.title} required />
                  <select name="priority" defaultValue={task.priority}><option>High</option><option>Medium</option><option>Low</option></select>
                  <input name="duration" type="number" min="5" max="1440" defaultValue={task.duration_minutes} aria-label="Duration" />
                  <input name="due_date" type="date" defaultValue={task.due_date || ""} aria-label="Due date" />
                  <button className="primary-button" type="submit">Save</button>
                  <button className="delete-button" type="button" onClick={() => setEditingTaskId(null)} aria-label="Cancel edit"><X /></button>
                </form>
              ) : (
                <div className={`task-row ${task.completed ? "completed" : ""}`} key={task.id}>
                  <button className="task-check" onClick={() => toggleTask(task)} aria-label={task.completed ? "Mark incomplete" : "Mark complete"}>{task.completed && <Check />}</button>
                  <div className="task-copy"><strong>{task.title}</strong><span>{task.category} · {task.duration_minutes} min{task.due_date ? ` · Due ${task.due_date}` : ""}</span></div>
                  <span className={`priority ${task.priority.toLowerCase()}`}>{task.priority}</span>
                  <button className="delete-button" onClick={() => setEditingTaskId(task.id)} aria-label="Edit task"><Pencil /></button>
                  <button className="delete-button" onClick={() => deleteTask(task.id)} aria-label="Delete task"><Trash2 /></button>
                </div>
              ))}
              {tasks.length === 0 && <div className="empty-state"><CheckSquare /><strong>No tasks yet</strong><p>Add your first task and start your focused day.</p></div>}</div>
            </section>
            <section className="card progress-card" id="insights"><div className="section-heading"><div><h2>Daily progress</h2><p>Task completion</p></div></div><div className="progress-ring" style={{ "--progress": `${data?.productivity_score ?? 0}%` } as React.CSSProperties}><div><strong>{data?.productivity_score ?? 0}%</strong><span>Completed</span></div></div><div className="progress-stats"><span><b>{data?.completed_tasks ?? 0}</b> completed</span><span><b>{data?.pending_tasks ?? 0}</b> remaining</span></div></section>
          </div>
          <div className="dashboard-grid lower">
            <section className="card chart-card"><div className="section-heading"><div><h2>Weekly productivity</h2><p>Your 7-day performance</p></div><span className="trend"><TrendingUp /> {data?.productivity_score ?? 0}%</span></div><div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={data?.weekly_productivity || []}><defs><linearGradient id="score" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="#4f46e5" stopOpacity={0.28}/><stop offset="95%" stopColor="#4f46e5" stopOpacity={0}/></linearGradient></defs><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#edf0f5"/><XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fill:"#94a3b8", fontSize:12 }}/><YAxis domain={[0,100]} axisLine={false} tickLine={false} tick={{ fill:"#94a3b8", fontSize:12 }}/><Tooltip/><Area type="monotone" dataKey="score" stroke="#4f46e5" strokeWidth={3} fill="url(#score)" animationDuration={900}/></AreaChart></ResponsiveContainer></div></section>
            <section className="card ai-card"><div className="ai-heading"><div className="focus-icon"><BrainCircuit /></div><div><span>AI INSIGHTS</span><h2>Recommendations</h2></div></div><div className="recommendations">{data?.recommendations.map((item, index) => <div key={item}><span>{index + 1}</span><p>{item}</p></div>)}</div></section>
          </div>
          <section className="card schedule-card" id="schedule"><div className="section-heading"><div><h2>Today&apos;s schedule</h2><p>{data?.today_schedule.length || 0} scheduled blocks</p></div></div>{data?.today_schedule.length ? <div className="schedule-list">{data.today_schedule.map((item) => <div className="schedule-row" key={item.id}><div className="schedule-time"><Clock3 /><strong>{item.start_time.slice(0,5)}</strong></div><div><strong>{item.title}</strong><span>{item.start_time.slice(0,5)}–{item.end_time.slice(0,5)}</span></div></div>)}</div> : <div className="empty-state compact"><CalendarDays /><strong>No schedule yet</strong><p>Your focused blocks will appear here.</p></div>}</section>
          <footer>FocusFlow · AI Time Management System</footer>
        </div>
      </section>
    </main>
  );
}

function Metric({ title, value, note, icon, tone }: { title: string; value: number; note: string; icon: React.ReactNode; tone: string }) {
  return <div className="metric-card"><div><p>{title}</p><strong>{value}</strong><span>{note}</span></div><div className={`metric-icon ${tone}`}>{icon}</div></div>;
}
