import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Html5Qrcode, Html5QrcodeSupportedFormats } from 'html5-qrcode';
import { Chart as ChartJS, CategoryScale, LinearScale, BarElement, ArcElement, PointElement, LineElement, Title, Tooltip, Legend, Filler } from 'chart.js';
import { Bar, Line, Pie } from 'react-chartjs-2';
import './styles.css';
import AiProviderStatus from './ai/AiProviderStatus';
import AiCopilot from './ai/AiCopilot';
import AgentDevPanel from './ai_agent/AgentDevPanel';
import AIAssistantPanel from './ai_agent/AIAssistantPanel';
import AIInsightsPanel from './ai_agent/AIInsightsPanel';

ChartJS.register(CategoryScale, LinearScale, BarElement, ArcElement, PointElement, LineElement, Title, Tooltip, Legend, Filler);

const API = '/api';

async function ensureCsrf() {
  if (!document.cookie.includes('csrftoken=')) {
    await fetch(`${API}/auth/csrf/`, { credentials: 'include' });
  }
}

function getCsrfToken() {
  return document.cookie.match(/csrftoken=([^;]+)/)?.[1] || '';
}

async function api(path, opts = {}) {
  const isForm = typeof FormData !== 'undefined' && opts.body instanceof FormData;
  const method = (opts.method || 'GET').toUpperCase();
  const headers = { ...(isForm ? {} : { 'Content-Type': 'application/json' }), ...(opts.headers || {}) };
  if (['POST','PUT','PATCH','DELETE'].includes(method)) {
    const token = getCsrfToken();
    if (token) headers['X-CSRFToken'] = token;
  }
  let res = await fetch(`${API}${path}`, { ...opts, credentials: 'include', headers });
  if (res.status === 403 && !headers['X-CSRFToken']) {
    await ensureCsrf();
    res = await fetch(`${API}${path}`, { ...opts, credentials: 'include', headers: { ...headers, 'X-CSRFToken': getCsrfToken() } });
  }
  const type = res.headers.get('content-type') || '';
  if (!res.ok) {
    const payload = type.includes('application/json') ? await res.json() : await res.text();
    throw new Error(payload?.detail || payload || res.statusText);
  }
  return type.includes('application/json') ? res.json() : res.blob();
}

const TEXT = {
  en: {
    app: 'SMART INVENTORY', dashboard: 'Dashboard', users: 'Users', roles: 'Roles', warehouses: 'Warehouses', locations: 'Locations',
    items: 'Items', masters: 'Master Data', inventory: 'Inventory', requisitions: 'Requisitions', transfers: 'Transfers', audits: 'Stock Audit',
    reorder: 'Reorder', reports: 'Reports', hardware: 'Hardware', notifications: 'Notifications', barcodes: 'Barcodes', settings: 'Master Settings',
    scan: 'Scan / Barcode', profile: 'Profile', history: 'Login History', logout: 'Logout', search: 'Search', save: 'Save', create: 'Create', refresh: 'Refresh', agent: 'Agent Dev',     ai_assistant: 'AI Assistant', ai_insights: 'AI Insights'
  },
  bn: {
    app: 'স্মার্ট ইনভেন্টরি', dashboard: 'ড্যাশবোর্ড', users: 'ব্যবহারকারী', roles: 'রোল', warehouses: 'গুদাম', locations: 'লোকেশন',
    items: 'আইটেম', masters: 'মাস্টার ডাটা', inventory: 'ইনভেন্টরি', requisitions: 'রিকুইজিশন', transfers: 'স্থানান্তর', audits: 'স্টক অডিট',
    reorder: 'রিঅর্ডার', reports: 'রিপোর্ট', hardware: 'হার্ডওয়্যার', notifications: 'নোটিফিকেশন', barcodes: 'বারকোড', settings: 'মাস্টার সেটিংস', stock: 'স্টক',
    scan: 'স্ক্যান / বারকোড', profile: 'প্রোফাইল', history: 'লগইন ইতিহাস', logout: 'লগআউট', search: 'সার্চ', save: 'সংরক্ষণ', create: 'তৈরি', refresh: 'রিফ্রেশ', ai_assistant: 'আইআই সহকারী'
  }
};

const navConfig = [
  ['dashboard', 'Dashboard', '▦'], ['users', 'Users', '●'], ['roles', 'Roles', '◆'], ['warehouses', 'Warehouses', '⌂'],
  ['locations', 'Locations', '⌖'],   ['masters', 'Master Data', '★'], ['items', 'Items', '□'], ['inventory', 'Inventory', '◈'], ['stock', 'Stock Levels', '📊'], ['requisitions', 'Requisitions', '≡'],
  ['transfers', 'Transfers', '⇄'], ['audits', 'Stock Audit', '✓'], ['reorder', 'Reorder', '⚠'], ['reports', 'Reports', '▤'],
   ['hardware', 'Hardware', '⌁'], ['notifications', 'Notifications', '●'], ['barcodes', 'Barcodes', '🏷'], ['ai', 'AI', '🧠'], ['agent', 'Agent Dev', '🤖'],    ['ai_assistant', 'AI Assistant', '🤖'], ['ai_insights', 'AI Insights', '📊'], ['tracking', 'Barcode Tracking', '🔍'], ['dsearch', 'DSearch', '🔍'], ['settings', 'Master Settings', '⚙'], ['profile', 'Profile', '◎'], ['history', 'Login History', '◷'], ['scan', 'Scan / Barcode', '♦']
];

function Login({ onLogin }) {
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const submit = async (e) => {
    e.preventDefault(); setError(''); setLoading(true);
    try {
      await ensureCsrf();
      const token = document.cookie.match(/csrftoken=([^;]+)/)?.[1] || '';
      const me = await api('/auth/login/', { method: 'POST', headers: { 'X-CSRFToken': token }, body: JSON.stringify({ username: identifier, password }) });
      onLogin(me);
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  };
  return <div className="ai-login-page">
    <div className="ai-login-bg">
      <div className="ai-grid"></div>
      <div className="ai-particles"></div>
    </div>
    <div className="ai-login-card-wrapper">
      <div className="ai-logo-frame">
        <div className="ai-logo-glow"></div>
        <div className="ai-brain-logo"><svg width="32" height="32" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg"><circle cx="16" cy="16" r="12" stroke="currentColor" strokeWidth="1.5" opacity="0.3"/><circle cx="10" cy="10" r="2.5" fill="currentColor"/><circle cx="22" cy="10" r="2.5" fill="currentColor"/><circle cx="10" cy="22" r="2.5" fill="currentColor"/><circle cx="22" cy="22" r="2.5" fill="currentColor"/><circle cx="16" cy="16" r="3" fill="currentColor"/><line x1="10" y1="10" x2="16" y2="16" stroke="currentColor" strokeWidth="1" opacity="0.5"/><line x1="22" y1="10" x2="16" y2="16" stroke="currentColor" strokeWidth="1" opacity="0.5"/><line x1="10" y1="22" x2="16" y2="16" stroke="currentColor" strokeWidth="1" opacity="0.5"/><line x1="22" y1="22" x2="16" y2="16" stroke="currentColor" strokeWidth="1" opacity="0.5"/><path d="M16 2 C19 2 22 4 22 8 C22 12 16 14 16 14 C16 14 10 12 10 8 C10 4 13 2 16 2 Z" fill="currentColor" opacity="0.7"/></svg></div>
      </div>
      <h1 className="ai-login-title">Smart AI Inventory Management</h1>
      <form className="ai-login-card" onSubmit={submit}>
        {error && <div className="ai-alert danger">{error}</div>}
        <div className="ai-input-group">
          <input
            id="ai-identifier"
            type="text"
            placeholder=" "
            autoFocus
            value={identifier}
            onChange={e => setIdentifier(e.target.value)}
            required
          />
          <label htmlFor="ai-identifier">Username or email</label>
        </div>
        <div className="ai-input-group">
          <input
            id="ai-password"
            type={showPassword ? 'text' : 'password'}
            placeholder=" "
            value={password}
            onChange={e => setPassword(e.target.value)}
            required
          />
          <label htmlFor="ai-password">Password</label>
          <button
            type="button"
            className="ai-toggle-password"
            onClick={() => setShowPassword(!showPassword)}
            aria-label={showPassword ? 'Hide password' : 'Show password'}
          >
            {showPassword ? 'Hide' : 'Show'}
          </button>
        </div>
        <button className="ai-primary wide" type="submit" disabled={loading}>
          {loading ? <span className="ai-spinner"></span> : 'Sign in'}
        </button>
        <button
          className="link-button"
          type="button"
          onClick={async () => {
            const email = prompt('Enter account email');
            if (email) {
              await api('/auth/password-reset/request/', { method: 'POST', body: JSON.stringify({ email }) });
              alert('If the account exists, reset instructions were sent.');
            }
          }}
        >
          Forgot password?
        </button>
      </form>
    </div>
  </div>;
}

function App() {
  const [me, setMe] = useState(null);
  const [page, setPage] = useState('dashboard');
  const [lang, setLang] = useState(localStorage.getItem('lang') || 'en');
  const [theme, setTheme] = useState(localStorage.getItem('theme') || 'spectrum');
  const [busy, setBusy] = useState(true);
  useEffect(() => { api('/auth/me/').then(setMe).catch(() => setMe(null)).finally(() => setBusy(false)); }, []);
  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem('theme', theme); localStorage.setItem('lang', lang); }, [theme, lang]);
  if (busy) return <div className="loading-screen">Loading Smart Inventory…</div>;
  if (!me) return <Login onLogin={setMe} />;
  const T = TEXT[lang];
  const title = navConfig.find(([key]) => key === page)?.[1] || page;
  const logout = async () => { await api('/auth/logout/', { method: 'POST' }); setMe(null); };
  return <div className="shell">
    <aside className="sidebar">
      <div className="sidebar-brand"><div className="mark">SI</div><div><b>{T.app}</b><small>WAREHOUSE PLATFORM</small></div></div>
      <nav>{navConfig.map(([key, label, icon]) => <button key={key} className={page === key ? 'nav active' : 'nav'} onClick={() => setPage(key)}><span className="nav-icon">{icon}</span>{T[key] || label}</button>)}</nav>
      <div className="sidebar-bottom"><button className="nav" onClick={() => setLang(lang === 'en' ? 'bn' : 'en')}><span className="nav-icon">文</span>{lang === 'en' ? 'বাংলা' : 'English'}</button><button className="nav" onClick={logout}><span className="nav-icon">↪</span>{T.logout}</button></div>
    </aside>
    <main className="main">
      <header className="topbar"><div><div className="eyebrow">SMART INVENTORY CONTROL CENTER</div><h2>{T[page] || title}</h2></div><div className="top-actions"><select value={theme} onChange={e => setTheme(e.target.value)}><option value="spectrum">Spectrum</option><option value="default">Default</option><option value="light">Light</option><option value="dark">Dark</option></select><div className="user-chip"><span className="avatar">{(me.first_name || me.username).slice(0, 1).toUpperCase()}</span><div><b>{me.first_name ? `${me.first_name} ${me.last_name || ''}` : me.username}</b><small>{me.profile?.designation || 'User'}</small></div></div></div></header>
      <div className="content"><Page page={page} me={me} lang={lang} setPage={setPage} /></div>
    </main>
  </div>;
}

function Page({ page, me, lang, setPage }) {
  switch (page) {
    case 'dashboard': return <Dashboard setPage={setPage} />;
    case 'users': return <Users />;
    case 'roles': return <Roles />;
    case 'warehouses': return <Warehouses />;
    case 'locations': return <Locations />;
    case 'items': return <Items />;
    case 'masters': return <Masters />;
    case 'inventory': return <Inventory />;
    case 'stock': return <StockLevels />;
    case 'requisitions': return <Requisitions />;
    case 'transfers': return <Transfers />;
    case 'audits': return <Audits />;
    case 'reorder': return <Reorder />;
    case 'reports': return <Reports />;
    case 'hardware': return <Hardware />;
    case 'notifications': return <Notifications />;
    case 'barcodes': return <Barcodes />;
    case 'ai': return <AiCopilot />;
    case 'agent': return <AgentDevPanel />;
    case 'ai_assistant': return <AIAssistantPanel />;
    case 'ai_insights': return <AIInsightsPanel />;
    case 'tracking': return <BarcodeTracking />;
    case 'settings': return <Settings />;
    case 'profile': return <Profile me={me} />;
    case 'history': return <LoginHistory />;
    case 'dsearch': return <DSearch />;
    case 'scan': return <Scanner />;
    default: return null;
  }
}

function useApi(path, deps = []) {
  const [data, setData] = useState(null); const [error, setError] = useState(''); const [loading, setLoading] = useState(true);
  const load = async (overridePath = path) => { setLoading(true); try { setData(await api(overridePath)); setError(''); } catch (e) { setError(e.message); } finally { setLoading(false); } };
  useEffect(() => { load(); }, deps);
  return { data, error, loading, reload: load };
}

function Card({ title, value, meta, tone = '', icon = '📊' }) { return <div className={`kpi ${tone}`}><div className="kpi-label">{icon} {title}</div><div className="kpi-value">{value}</div>{meta && <div className="kpi-meta">{meta}</div>}</div>; }
function Section({ title, action, children }) { return <section className="panel"><div className="panel-head"><div><h3>{title}</h3></div>{action}</div>{children}</section>; }
function Empty({ text = 'No records found.' }) { return <div className="empty">{text}</div>; }
function Err({ error }) { return error ? <div className="alert danger">{error}</div> : null; }
function DataTable({ columns, rows, empty = 'No records found.' }) { return rows?.length ? <div className="table-wrap"><table><thead><tr>{columns.map(c => <th key={c.key}>{c.label}</th>)}</tr></thead><tbody>{rows.map((row, i) => <tr key={row.id || i}>{columns.map(c => <td key={c.key}>{c.render ? c.render(row) : String(row[c.key] ?? '—')}</td>)}</tr>)}</tbody></table></div> : <Empty text={empty} />; }

function Dashboard({ setPage }) {
  const [dateRange, setDateRange] = useState('month');
  const { data, error, loading, reload } = useApi(`/dashboard/?date_range=${dateRange}`, [dateRange]);

  const rangeOptions = [
    { value: 'today', label: 'Today' },
    { value: 'week', label: 'This Week (7d)' },
    { value: 'month', label: 'This Month (30d)' },
    { value: 'past_month', label: 'Past Month (60d)' },
    { value: 'year', label: 'This Year (365d)' },
    { value: 'all', label: 'All Time' },
  ];

  const kpiTone = (tone) => tone === 'warning' ? 'warning' : tone === 'danger' ? 'danger' : '';
  const formatDate = (iso) => new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });

  const whLabels = Object.keys(data?.stock_by_warehouse || {});
  const whValues = whLabels.map(k => Number(data?.stock_by_warehouse?.[k] || 0));
  const catLabels = Object.keys(data?.stock_by_category || {});
  const catValues = catLabels.map(k => Number(data?.stock_by_category?.[k] || 0));
  const dailyKeys = Object.keys(data?.daily_transactions || {}).sort();
  const dailyVals = dailyKeys.map(k => data?.daily_transactions[k] || 0);
  const typeLabels = Object.keys(data?.transactions_by_type || {});
  const typeVals = typeLabels.map(k => data?.transactions_by_type[k] || 0);

  const TYPE_COLORS = {
    OPENING: '#6366f1', RECEIPT: '#22c55e', ISSUE: '#ef4444',
    TRANSFER_DISPATCH: '#3b82f6', TRANSFER_RECEIVE: '#06b6d4',
    RETURN: '#a855f7', ADJUSTMENT: '#f59e0b', AUDIT_ADJUSTMENT: '#6b7280',
  };

  const sharedBarOpts = {
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { display: false } },
    scales: {
      y: { beginAtZero: true, grid: { display: false, color: '#e5e7eb' }, ticks: { font: { size: 10 } } },
      x: { grid: { display: false } },
    },
  };

  if (loading) return <div className="loading">Loading dashboard…</div>;
  return <div className="page-grid"><Err error={error}/>
    <div className="hero">
      <div>
        <div className="eyebrow">MANAGEMENT VIEW · SCOPE-AWARE</div>
        <h1>Inventory at a glance</h1>
        <p>All figures are calculated from the canonical inventory ledger and the current user's warehouse access.</p>
      </div>
      <div className="hero-actions">
        <select className="range-select" value={dateRange} onChange={e => setDateRange(e.target.value)}>
          {rangeOptions.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <button onClick={reload}>Refresh</button>
      </div>
    </div>

    <div className="kpi-grid">
      <Card title="Total Stock Qty" value={Number(data?.total_quantity||0).toLocaleString()} meta="On hand" icon="📦" />
      <Card title="Available" value={Number(data?.available_quantity||0).toLocaleString()} meta="After reservations" icon="✅" />
      <Card title="Reserved" value={Number(data?.reserved_quantity||0).toLocaleString()} meta="Committed" icon="🔒" />
      <Card title="Total Issued" value={Number(data?.total_issued||0).toLocaleString()} meta={`in ${rangeOptions.find(o=>o.value===dateRange)?.label}`} icon="📤" tone="warning" />
      <Card title="Total Transfers" value={Number(data?.total_transfers||0).toLocaleString()} meta={`in ${rangeOptions.find(o=>o.value===dateRange)?.label}`} icon="🚚" tone="warning" />
      <Card title="Stock Value" value={`৳ ${Number(data?.stock_value||0).toLocaleString()}`} meta="Book value" icon="💰" />
    </div>

    <div className="chart-grid">
      <Section title="Stock by warehouse">
        <div className="chart-canvas"><Bar data={{labels:whLabels,datasets:[{label:'Qty',data:whValues,backgroundColor:'linear-gradient(180deg,var(--primary),var(--primary-2))',borderColor:'transparent',borderRadius:4,barThickness:40}]}} options={sharedBarOpts} /></div>
      </Section>
      <Section title="Stock by category">
        <div className="chart-canvas"><Bar data={{labels:catLabels,datasets:[{label:'Qty',data:catValues,backgroundColor:'linear-gradient(180deg,#22c55e,#10b981)',borderColor:'transparent',borderRadius:4,barThickness:40}]}} options={sharedBarOpts} /></div>
      </Section>
      <Section title="Daily transaction volume">
        <div className="chart-canvas"><Line data={{labels:dailyKeys.map(formatDate),datasets:[{label:'Transactions',data:dailyVals,backgroundColor:'rgba(123,44,255,0.2)',borderColor:'var(--primary)',borderWidth:2,tension:0.3,fill:true}]}} options={{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{y:{beginAtZero:true,grid:{display:false}},x:{grid:{display:false}}}}}/></div>
      </Section>
      <Section title="Transactions by type">
        <div className="chart-canvas"><Pie data={{labels:typeLabels,datasets:[{data:typeVals,backgroundColor:typeLabels.map(l=>TYPE_COLORS[l]||'#9ca3af'),borderColor:'#fff',borderWidth:2}]}} options={{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:'bottom'}}}}/></div>
      </Section>
    </div>

    <div className="split">
      <Section title="Reorder alerts" action={<button onClick={() => setPage('reorder')}>Open reorder</button>}>
        <DataTable columns={[{key:'item',label:'Item'},{key:'warehouse',label:'Warehouse'},{key:'quantity',label:'Available'},{key:'reorder_point',label:'Reorder'}]} rows={data?.reorder_items || []} empty="No items are currently at reorder level."/>
      </Section>
      <Section title="Recent activity">
        <div className="activity-feed">
          {dailyKeys.length === 0 ? <Empty text="No transactions in this period" /> :
            dailyKeys.slice().reverse().slice(0, 8).map(d => <div key={d} className="activity-item"><span className="activity-date">{formatDate(d)}</span><span className="activity-count">{data?.daily_transactions[d]} transactions</span></div>)
          }
        </div>
      </Section>
    </div>
  </div>;
}
function BarList({ values, total }) { return <div>{Object.entries(values).map(([name, value]) => <div className="bar-row" key={name}><div className="bar-label"><span>{name}</span><b>{value}</b></div><div className="bar-track"><span style={{ width: `${Math.min(100, (Number(value) / Math.max(1, total)) * 100)}%` }}/></div></div>)}</div>; }
function Trend({ values }) { const entries = Object.entries(values); return <div className="trend">{entries.map(([month, value]) => <div className="trend-col" key={month}><div className="trend-bar" style={{height: `${Math.max(10, Math.min(140, Number(value)*12))}px`}}><span>{value}</span></div><small>{month.slice(5)}</small></div>)}</div>; }

function Users() {
  const users=useApi('/users/'); const roles=useApi('/roles/'); const wh=useApi('/warehouses/'); const assignments=useApi('/role-assignments/');
  const [form, setForm] = useState({ username:'', email:'', password:'', first_name:'', last_name:'', employee_id:'', designation:'', department:'', mobile:'' });
  const [assign,setAssign]=useState({user_id:'',role_id:'',warehouse_id:''});
  const [saving,setSaving]=useState(false); const [editing,setEditing]=useState(null);
  const save=async()=>{setSaving(true);try{const m=editing?api('/users/'+editing.id+'/',{method:'PATCH',body:JSON.stringify(form)}):api('/users/',{method:'POST',body:JSON.stringify(form)});await m;if(editing)setEditing(null);else setForm({...form,username:'',email:'',password:''});users.reload();}catch(e){alert(e.message)}finally{setSaving(false)}}; const startEdit=(row)=>{setEditing(row);setForm({username:row.username,email:row.email,first_name:row.first_name||'',last_name:row.last_name||'',employee_id:row.profile?.employee_id||'',designation:row.profile?.designation||'',department:row.profile?.department||'',mobile:row.profile?.mobile||''});};
  const doAssign=async()=>{try{await api('/role-assignments/',{method:'POST',body:JSON.stringify(assign)});assignments.reload();}catch(e){alert(e.message)}}; const udel=async(u)=>{if(confirm('Deactivate user '+u.username+'?')){try{await api('/users/'+u.id+'/',{method:'DELETE'});users.reload()}catch(e){alert(e.message)}}}
  return <div className="page-grid"><Section title="Create user"><div className="form-grid">{Object.keys(form).map(k=><label key={k}>{k.replaceAll('_',' ')}<input type={k==='password'?'password':'text'} value={form[k]} onChange={e=>setForm({...form,[k]:e.target.value})}/></label>)}</div><button className="primary" onClick={save} disabled={saving}>{saving?editing?'Updating…':'Creating…':(editing?'Update User':'Create User')}</button></Section>
    <Section title="Assign role to user"><div className="form-grid"><label>User<select value={assign.user_id} onChange={e=>setAssign({...assign,user_id:e.target.value})}><option value="">Select</option>{(users.data||[]).map(u=><option key={u.id} value={u.id}>{u.username}</option>)}</select></label><label>Role<select value={assign.role_id} onChange={e=>setAssign({...assign,role_id:e.target.value})}><option value="">Select</option>{(roles.data||[]).map(r=><option key={r.id} value={r.id}>{r.code}</option>)}</select></label><label>Warehouse<select value={assign.warehouse_id} onChange={e=>setAssign({...assign,warehouse_id:e.target.value})}><option value="">All / Global</option>{(wh.data||[]).map(w=><option key={w.id} value={w.id}>{w.code} · {w.name_en}</option>)}</select></label></div><button className="primary" onClick={doAssign}>Assign Role</button></Section>
    <Err error={users.error}/><Section title={`Users (${users.data?.length||0})`}><DataTable columns={[{key:'username',label:'Username'},{key:'email',label:'Email'},{key:'profile',label:'Profile',render:r=>r?.designation||'—'},{key:'is_active',label:'Status',render:r=><Status ok={r.is_active} text={r.is_active?'Active':'Inactive'}/>},{key:'roles',label:'Roles',render:r=><div className="tag-list">{(r.roles||[]).map(x=><span className="tag" key={x.id}>{x.role} · {x.warehouse}</span>)}</div>},{key:'actions',label:'',render:r=><div className="row-actions"><button className="mini" onClick={()=>startEdit(r)}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>udel(r)}>🗑</button></div>}]} rows={users.data||[]}/></Section>
    <Section title="Role assignments"><DataTable columns={[{key:'user',label:'User'},{key:'role',label:'Role'},{key:'warehouse',label:'Warehouse'}]} rows={assignments.data||[]}/></Section>
  </div>;
}

function Roles() {
  const role = useApi('/roles/'); const perms = useApi('/permissions/'); const wh = useApi('/warehouses/');
  const [form, setForm] = useState({code:'',name_en:'',name_bn:'',permission_ids:[],warehouse_ids:[]}); const [editing,setEditing]=useState(null);
  const toggle = (field,id) => setForm(x=>({...x,[field]:x[field].includes(id)?x[field].filter(v=>v!==id):[...x[field],id]}));
  const save = async()=>{ try{const m=editing?api('/roles/'+editing.id+'/',{method:'PATCH',body:JSON.stringify(form)}):api('/roles/',{method:'POST',body:JSON.stringify(form)});await m;if(editing)setEditing(null);else setForm({code:'',name_en:'',name_bn:'',permission_ids:[],warehouse_ids:[]});role.reload();}catch(e){alert(e.message)} }; const rdel=async(r)=>{if(confirm('Deactivate role '+r.code+'?')){try{await api('/roles/'+r.id+'/',{method:'DELETE'});role.reload()}catch(e){alert(e.message)}}}; const startEdit=(row)=>{setEditing(row);setForm({code:row.code,name_en:row.name_en||'',name_bn:row.name_bn||'',permission_ids:(row.permissions_display||[]).map(x=>x.id),warehouse_ids:(row.warehouses_display||[]).map(x=>x)});};
  return <div className="page-grid"><Section title="Role builder"><div className="form-grid"><label>Code<input value={form.code} onChange={e=>setForm({...form,code:e.target.value.toUpperCase()})}/></label><label>English name<input value={form.name_en} onChange={e=>setForm({...form,name_en:e.target.value})}/></label><label>Bangla name<input value={form.name_bn} onChange={e=>setForm({...form,name_bn:e.target.value})}/></label></div><h4>Permissions</h4><div className="check-grid">{(perms.data||[]).map(p=><label key={p.id}><input type="checkbox" checked={form.permission_ids.includes(p.id)} onChange={()=>toggle('permission_ids',p.id)}/>{p.code}</label>)}</div><h4>Warehouse access</h4><div className="check-grid">{(wh.data||[]).map(w=><label key={w.id}><input type="checkbox" checked={form.warehouse_ids.includes(w.id)} onChange={()=>toggle('warehouse_ids',w.id)}/>{w.code} · {w.name_en}</label>)}</div><button className="primary" onClick={save}>{editing?'Update Role':'Create Role'}</button></Section><Section title={`Defined roles (${role.data?.length || 0})`}><DataTable columns={[{key:'code',label:'Code'},{key:'name_en',label:'Name'},{key:'permissions_display',label:'Permissions',render:r=><span>{(r.permissions_display||[]).length}</span>},{key:'warehouses_display',label:'Warehouses',render:r=><span>{(r.warehouses_display||[]).join(', ') || 'None'}</span>},{key:'actions',label:'',render:r=><div className="row-actions"><button className="mini" onClick={()=>startEdit(r)}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>rdel(r)}>🗑</button></div>}]} rows={role.data||[]}/></Section></div>;
}

function Warehouses() { const list=useApi('/warehouses/'); const [f,setF]=useState({code:'',name_en:'',name_bn:'',address_en:''}); const [editing,setEditing]=useState(null); const add=async()=>{try{const m=editing?api('/warehouses/'+editing.id+'/',{method:'PATCH',body:JSON.stringify(f)}):api('/warehouses/',{method:'POST',body:JSON.stringify(f)});await m;if(editing)setEditing(null);else setF({code:'',name_en:'',name_bn:'',address_en:''});list.reload()}catch(e){alert(e.message)}}; const wdel=async(row)=>{if(confirm('Deactivate warehouse '+row.code+'?')){try{await api('/warehouses/'+row.id+'/',{method:'DELETE'});list.reload()}catch(e){alert(e.message)}}}; const startEdit=(row)=>{setEditing(row);setF({code:row.code,name_en:row.name_en||'',name_bn:row.name_bn||'',address_en:row.address_en||''})}; return <div className="page-grid"><Section title={editing?'Edit warehouse':'Create warehouse'}><div className="form-grid"><label>Code<input value={f.code} onChange={e=>setF({...f,code:e.target.value})}/></label><label>English name<input value={f.name_en} onChange={e=>setF({...f,name_en:e.target.value})}/></label><label>Bangla name<input value={f.name_bn} onChange={e=>setF({...f,name_bn:e.target.value})}/></label><label>Address<textarea value={f.address_en} onChange={e=>setF({...f,address_en:e.target.value})}/></label></div><button className="primary" onClick={add}>{editing?'Update':'Create'} Warehouse</button>{editing&&<button onClick={()=>{setEditing(null);setF({code:'',name_en:'',name_bn:'',address_en:''})}}>Cancel</button>}</Section><Section title="Warehouses"><DataTable columns={[{key:'code',label:'Code'},{key:'name_en',label:'Name'},{key:'status',label:'Status',render:r=><Status ok={r.status!=='INACTIVE'} text={r.status}/>},{key:'address_en',label:'Address'},{key:'actions',label:'',render:r=><div><button className="mini" onClick={()=>startEdit(r)}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>wdel(r)}>🗑</button></div>}]} rows={list.data||[]}/></Section></div>; }

function Locations() { const wh=useApi('/warehouses/'); const loc=useApi('/locations/'); const [f,setF]=useState({id:null,warehouse:'',parent:null,location_type:'ZONE',code:'',name_en:'',name_bn:'',capacity_quantity:''}); const [editing,setEditing]=useState(false); const add=async()=>{try{const m=editing?api('/locations/'+f.id+'/',{method:'PATCH',body:JSON.stringify({warehouse:f.warehouse,parent:f.parent||null,location_type:f.location_type,code:f.code,name_en:f.name_en,name_bn:f.name_bn,capacity_quantity:f.capacity_quantity||null})}):api('/locations/',{method:'POST',body:JSON.stringify({warehouse:f.warehouse,parent:f.parent||null,location_type:f.location_type,code:f.code,name_en:f.name_en,name_bn:f.name_bn,capacity_quantity:f.capacity_quantity||null})});await m;if(editing)setEditing(false);setF({id:null,warehouse:'',parent:null,location_type:'ZONE',code:'',name_en:'',name_bn:'',capacity_quantity:''});loc.reload()}catch(e){alert(e.message)}}; const startEdit=(row)=>{setEditing(true);setF({id:row.id,warehouse:row.warehouse||'',parent:row.parent||null,location_type:row.location_type||'ZONE',code:row.code||'',name_en:row.name_en||'',name_bn:row.name_bn||'',capacity_quantity:row.capacity_quantity||''})}; const ldel=async(row)=>{if(confirm('Deactivate location '+row.code+'?')){try{await api('/locations/'+row.id+'/',{method:'DELETE'});loc.reload()}catch(e){alert(e.message)}}}; return <div className="page-grid"><Section title={editing?"Edit location":"Add location"}> <div className="form-grid"><label>Warehouse<select value={f.warehouse} onChange={e=>setF({...f,warehouse:e.target.value,parent:null})}><option value="">Select</option>{(wh.data||[]).map(w=><option key={w.id} value={w.id}>{w.name_en}</option>)}</select></label><label>Parent<select value={f.parent||''} onChange={e=>setF({...f,parent:e.target.value||null})}><option value="">None</option>{(loc.data||[]).filter(x=>String(x.warehouse)===String(f.warehouse)).map(x=><option key={x.id} value={x.id}>{x.code} · {x.name_en}</option>)}</select></label><label>Type<select value={f.location_type} onChange={e=>setF({...f,location_type:e.target.value})}>{['ZONE','SHED','SECTION','RACK','SHELF','BIN'].map(x=><option key={x} value={x}>{x}</option>)}</select></label><label>Code<input value={f.code} onChange={e=>setF({...f,code:e.target.value})}/></label><label>English name<input value={f.name_en} onChange={e=>setF({...f,name_en:e.target.value})}/></label><label>Bangla name<input value={f.name_bn} onChange={e=>setF({...f,name_bn:e.target.value})}/></label><label>Capacity quantity<input type="number" step="1" value={f.capacity_quantity} onChange={e=>setF({...f,capacity_quantity:e.target.value})}/></label></div><button className="primary" onClick={add}>{editing?"Update Location":"Create Location"}</button>{editing&&<button onClick={()=>{setEditing(false);setF({id:null,warehouse:"",parent:null,location_type:"ZONE",code:"",name_en:"",name_bn:"",capacity_quantity:""})}}>Cancel</button>}</Section><Section title="Location tree data"><DataTable columns={[{key:'warehouse',label:'Warehouse'},{key:'code',label:'Code'},{key:'name_en',label:'Name'},{key:'location_type',label:'Type'},{key:'parent',label:'Parent',render:r=>r.parent||'—'},{key:'status',label:'Status'},{key:'actions',label:'',render:r=><div><button className="mini" onClick={()=>startEdit(r)}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>ldel(r)}>🗑</button></div>}]} rows={(loc.data||[]).map(x=>({...x,warehouse:(wh.data||[]).find(w=>w.id===x.warehouse)?.code||x.warehouse}))}/></Section></div>; }

function Masters() {
  const cats=useApi('/categories/'); const uoms=useApi('/uoms/'); const types=useApi('/item-types/'); const suppliers=useApi('/suppliers/'); const brands=useApi('/brands/'); const makers=useApi('/manufacturers/');
  const [cat,setCat]=useState({code:'',name_en:'',name_bn:''}); const [uom,setUom]=useState({code:'',name_en:'',name_bn:'',symbol:''}); const [sup,setSup]=useState({code:'',name_en:'',name_bn:'',contact_person:'',phone:'',email:''});
  const [brand,setBrand]=useState({code:'',name_en:'',name_bn:''}); const [maker,setMaker]=useState({code:'',name_en:'',name_bn:''});
  const [itype,setIType]=useState({code:'',name_en:'',name_bn:'',category:'',base_uom:'',tracking_mode:'BULK'});
   const add=async(path,body,reload)=>{try{await api(path,{method:'POST',body:JSON.stringify(body)});reload()}catch(e){alert(e.message)}}; const edit=async(path,body,reload)=>{try{await api(path,{method:'PATCH',body:JSON.stringify(body)});reload()}catch(e){alert(e.message)}}; const delAsync=async(path,reload,name)=>{if(confirm('Deactivate '+name+'?')){try{await api(path,{method:'DELETE'});reload()}catch(e){alert(e.message)}}}
  return <div className="page-grid"><Section title="Categories"><div className="form-grid"><label>Code<input value={cat.code} onChange={e=>setCat({...cat,code:e.target.value})}/></label><label>English<input value={cat.name_en} onChange={e=>setCat({...cat,name_en:e.target.value})}/></label><label>Bangla<input value={cat.name_bn} onChange={e=>setCat({...cat,name_bn:e.target.value})}/></label></div><button className="primary" onClick={()=>add('/categories/',cat,cats.reload)}>Add Category</button><DataTable columns={[{key:'code',label:'Code'},{key:'name_en',label:'English'},{key:'name_bn',label:'Bangla'},{key:'actions',label:'',render:r=><div><button className="mini" onClick={()=>{setCat({code:r.code,name_en:r.name_en||'',name_bn:r.name_bn||''});edit('/categories/'+r.id+'/',cat,cats.reload)}}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>delAsync('/categories/'+r.id+'/',cats.reload,'Category '+r.code)}>🗑</button></div>}]} rows={cats.data||[]}/></Section>
  <Section title="Units of measure"><div className="form-grid">{Object.keys(uom).map(k=><label key={k}>{k.replaceAll('_',' ')}<input value={uom[k]} onChange={e=>setUom({...uom,[k]:e.target.value})}/></label>)}</div><button className="primary" onClick={()=>add('/uoms/',uom,uoms.reload)}>Add UOM</button><DataTable columns={[{key:'code',label:'Code'},{key:'name_en',label:'Name'},{key:'symbol',label:'Symbol'},{key:'actions',label:'',render:r=><div><button className="mini" onClick={()=>{setUom({code:r.code,name_en:r.name_en||'',name_bn:r.name_bn||'',symbol:r.symbol||''});edit('/uoms/'+r.id+'/',uom,uoms.reload)}}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>delAsync('/uoms/'+r.id+'/',uoms.reload,'UOM '+r.code)}>🗑</button></div>}]} rows={uoms.data||[]}/></Section>
  <Section title="Suppliers"><div className="form-grid">{Object.keys(sup).map(k=><label key={k}>{k.replaceAll('_',' ')}<input value={sup[k]} onChange={e=>setSup({...sup,[k]:e.target.value})}/></label>)}</div><button className="primary" onClick={()=>add('/suppliers/',sup,suppliers.reload)}>Add Supplier</button><DataTable columns={[{key:'code',label:'Code'},{key:'name_en',label:'Supplier'},{key:'contact_person',label:'Contact'},{key:'phone',label:'Phone'},{key:'actions',label:'',render:r=><div><button className="mini" onClick={()=>{setSup({code:r.code,name_en:r.name_en||'',name_bn:r.name_bn||'',contact_person:r.contact_person||'',phone:r.phone||'',email:r.email||''});edit('/suppliers/'+r.id+'/',sup,suppliers.reload)}}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>delAsync('/suppliers/'+r.id+'/',suppliers.reload,'Supplier '+r.code)}>🗑</button></div>}]} rows={suppliers.data||[]}/></Section>
  <Section title="Brands"><div className="form-grid"><label>Code<input value={brand.code} onChange={e=>setBrand({...brand,code:e.target.value})}/></label><label>English name<input value={brand.name_en} onChange={e=>setBrand({...brand,name_en:e.target.value})}/></label><label>Bangla name<input value={brand.name_bn} onChange={e=>setBrand({...brand,name_bn:e.target.value})}/></label></div><button className="primary" onClick={()=>add('/brands/',brand,brands.reload)}>Add Brand</button><DataTable columns={[{key:'code',label:'Code'},{key:'name_en',label:'Name'},{key:'name_bn',label:'Bangla'},{key:'actions',label:'',render:r=><div><button className="mini" onClick={()=>{setBrand({code:r.code,name_en:r.name_en||'',name_bn:r.name_bn||''});edit('/brands/'+r.id+'/',brand,brands.reload)}}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>delAsync('/brands/'+r.id+'/',brands.reload,'Brand '+r.code)}>🗑</button></div>}]} rows={brands.data||[]}/></Section>
  <Section title="Manufacturers"><div className="form-grid"><label>Code<input value={maker.code} onChange={e=>setMaker({...maker,code:e.target.value})}/></label><label>English name<input value={maker.name_en} onChange={e=>setMaker({...maker,name_en:e.target.value})}/></label><label>Bangla name<input value={maker.name_bn} onChange={e=>setMaker({...maker,name_bn:e.target.value})}/></label></div><button className="primary" onClick={()=>add('/manufacturers/',maker,makers.reload)}>Add Manufacturer</button><DataTable columns={[{key:'code',label:'Code'},{key:'name_en',label:'Name'},{key:'name_bn',label:'Bangla'},{key:'actions',label:'',render:r=><div><button className="mini" onClick={()=>{setMaker({code:r.code,name_en:r.name_en||'',name_bn:r.name_bn||''});edit('/manufacturers/'+r.id+'/',maker,makers.reload)}}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>delAsync('/manufacturers/'+r.id+'/',makers.reload,'Manufacturer '+r.code)}>🗑</button></div>}]} rows={makers.data||[]}/></Section>
  <Section title="Item types"><div className="form-grid"><label>Code<input value={itype.code} onChange={e=>setIType({...itype,code:e.target.value})}/></label><label>English name<input value={itype.name_en} onChange={e=>setIType({...itype,name_en:e.target.value})}/></label><label>Bangla name<input value={itype.name_bn} onChange={e=>setIType({...itype,name_bn:e.target.value})}/></label><label>Category<select value={itype.category} onChange={e=>setIType({...itype,category:e.target.value})}><option value="">Select</option>{(cats.data||[]).map(x=><option key={x.id} value={x.id}>{x.name_en}</option>)}</select></label><label>Base UOM<select value={itype.base_uom} onChange={e=>setIType({...itype,base_uom:e.target.value})}><option value="">Select</option>{(uoms.data||[]).map(x=><option key={x.id} value={x.id}>{x.name_en}</option>)}</select></label><label>Tracking mode<select value={itype.tracking_mode} onChange={e=>setIType({...itype,tracking_mode:e.target.value})}>{['BULK','LOT','SERIALIZED'].map(x=><option key={x} value={x}>{x}</option>)}</select></label></div><button className="primary" onClick={()=>add('/item-types/',itype,types.reload)}>Add Item Type</button><DataTable columns={[{key:'code',label:'Code'},{key:'name_en',label:'Type'},{key:'category_name',label:'Category'},{key:'base_uom_name',label:'Base UOM'},{key:'tracking_mode',label:'Tracking'},{key:'actions',label:'',render:r=><div><button className="mini" onClick={()=>{setIType({code:r.code,name_en:r.name_en||'',name_bn:r.name_bn||'',category:r.category||'',base_uom:r.base_uom||'',tracking_mode:r.tracking_mode||'BULK'});edit('/item-types/'+r.id+'/',itype,types.reload)}}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>delAsync('/item-types/'+r.id+'/',types.reload,'Item Type '+r.code)}>🗑</button></div>}]} rows={types.data||[]}/></Section>
  </div>;
}

function Items() { const items=useApi('/items/'); const cats=useApi('/categories/'); const types=useApi('/item-types/'); const brands=useApi('/brands/'); const makers=useApi('/manufacturers/'); const [f,setF]=useState({id:null,sku:'',name_en:'',name_bn:'',category:'',item_type:'',brand:'',manufacturer:'',model_number:'',part_number:''}); const add=async()=>{try{const m=f.id?api('/items/'+f.id+'/',{method:'PATCH',body:JSON.stringify(f)}):api('/items/',{method:'POST',body:JSON.stringify(f)});await m;if(f.id)setF({sku:'',name_en:'',name_bn:'',category:'',item_type:'',brand:'',manufacturer:'',model_number:'',part_number:''});items.reload();}catch(e){alert(e.message)}}; const startEdit=(row)=>{setF({...row,category:row.category||'',item_type:row.item_type||'',brand:row.brand||'',manufacturer:row.manufacturer||''})}; const idel=async(row)=>{if(confirm('Deactivate item '+row.sku+'?')){try{await api('/items/'+row.id+'/',{method:'DELETE'});items.reload()}catch(e){alert(e.message)}}}; return <div className="page-grid"><Section title="Create item/SKU"><div className="form-grid"><label>SKU<input value={f.sku} onChange={e=>setF({...f,sku:e.target.value})}/></label><label>Name<input value={f.name_en} onChange={e=>setF({...f,name_en:e.target.value})}/></label><label>Bangla name<input value={f.name_bn} onChange={e=>setF({...f,name_bn:e.target.value})}/></label><label>Category<select value={f.category} onChange={e=>setF({...f,category:e.target.value})}><option value="">Select</option>{(cats.data||[]).map(x=><option key={x.id} value={x.id}>{x.name_en}</option>)}</select></label><label>Item type<select value={f.item_type} onChange={e=>setF({...f,item_type:e.target.value})}><option value="">Select</option>{(types.data||[]).map(x=><option key={x.id} value={x.id}>{x.name_en}</option>)}</select></label><label>Brand<select value={f.brand} onChange={e=>setF({...f,brand:e.target.value})}><option value="">None</option>{(brands.data||[]).map(x=><option key={x.id} value={x.id}>{x.name_en}</option>)}</select></label><label>Manufacturer<select value={f.manufacturer} onChange={e=>setF({...f,manufacturer:e.target.value})}><option value="">None</option>{(makers.data||[]).map(x=><option key={x.id} value={x.id}>{x.name_en}</option>)}</select></label><label>Model<input value={f.model_number} onChange={e=>setF({...f,model_number:e.target.value})}/></label><label>Part number<input value={f.part_number} onChange={e=>setF({...f,part_number:e.target.value})}/></label></div><button className="primary" onClick={add}>{f.id?'Update Item':'Create Item'}</button><p className="muted small">Tracking modes are controlled by Item Type: Bulk, Lot or Serialized.</p></Section><Section title={`Item master (${items.data?.length || 0})`}><DataTable columns={[{key:'sku',label:'SKU'},{key:'name_en',label:'Item'},{key:'category_name',label:'Category'},{key:'item_type_name',label:'Type'},{key:'tracking_mode',label:'Tracking'},{key:'brand',label:'Brand'},{key:'actions',label:'',render:r=><div><button className="mini" onClick={()=>startEdit(r)}>✎</button><button className="mini" style={{color:'red'}} onClick={()=>idel(r)}>🗑</button></div>}]} rows={items.data||[]}/></Section></div>; }

function Inventory() { const stock=useApi('/inventory/'); const txns=useApi('/inventory/transactions/'); const items=useApi('/items/'); const wh=useApi('/warehouses/'); const loc=useApi('/locations/'); const [f,setF]=useState({operation:'RECEIPT',warehouse_id:'',item_id:'',quantity:'10',unit_cost:'0',location_id:'',lot_number:'',note:''});    const post=async()=>{if(!f.warehouse_id||!f.item_id){alert('Warehouse and Item are required');return}try{const r=await api('/stock/',{method:'POST',body:JSON.stringify({...f,quantity:Number(f.quantity),unit_cost:Number(f.unit_cost)})});alert(`Posted ${r.number}`);stock.reload();txns.reload()}catch(e){alert(e.message)}}; return <div className="page-grid"><Section title="Stock operation"><div className="form-grid"><label>Operation<select value={f.operation} onChange={e=>setF({...f,operation:e.target.value})}>{['RECEIPT','ISSUE','OPENING','RETURN','ADJUSTMENT','DAMAGE'].map(x=><option key={x}>{x}</option>)}</select></label><label>Warehouse<select value={f.warehouse_id} onChange={e=>setF({...f,warehouse_id:e.target.value})}><option value="">Select</option>{(wh.data||[]).map(x=><option key={x.id} value={x.id}>{x.code} · {x.name_en}</option>)}</select></label><label>Item<select value={f.item_id} onChange={e=>setF({...f,item_id:e.target.value})}><option value="">Select</option>{(items.data||[]).map(x=><option key={x.id} value={x.id}>{x.sku} · {x.name_en}</option>)}</select></label><label>Quantity<input type="number" step="1" value={f.quantity} onChange={e=>setF({...f,quantity:e.target.value})}/></label><label>Unit cost<input type="number" step="0.0001" value={f.unit_cost} onChange={e=>setF({...f,unit_cost:e.target.value})}/></label><label>Location<select value={f.location_id} onChange={e=>setF({...f,location_id:e.target.value})}><option value="">None</option>{(loc.data||[]).filter(x=>!f.warehouse_id||x.warehouse===f.warehouse_id).map(x=><option key={x.id} value={x.id}>{x.code} · {x.name_en}</option>)}</select></label><label>Lot number<input value={f.lot_number} onChange={e=>setF({...f,lot_number:e.target.value})}/></label><label>Note<input value={f.note} onChange={e=>setF({...f,note:e.target.value})}/></label></div><button className="primary" onClick={post}>Post transaction</button></Section><Section title="Current stock"><div className="toolbar"><input placeholder="Search SKU or item…" onChange={e=>stock.reload(`?q=${encodeURIComponent(e.target.value)}`)} /></div><DataTable columns={[{key:'item_sku',label:'SKU'},{key:'item_name',label:'Item'},{key:'warehouse_name',label:'Warehouse'},{key:'location_name',label:'Location'},{key:'quantity',label:'On Hand',render:r=>Number(r.quantity||0).toLocaleString()},{key:'reserved_quantity',label:'Reserved',render:r=>Number(r.reserved_quantity||0).toLocaleString()},{key:'available_quantity',label:'Available',render:r=>Number(r.available_quantity||0).toLocaleString()},{key:'unit_cost',label:'Unit Cost',render:r=>r.unit_cost?parseFloat(r.unit_cost).toFixed(2):''},{key:'value',label:'Value',render:r=>r.value?parseFloat(r.value).toFixed(2):''}]} rows={stock.data||[]}/></Section><Section title="Transaction history"><div className="toolbar"><input placeholder="Search transactions…" onChange={e=>txns.reload(`?q=${encodeURIComponent(e.target.value)}`)} /></div><DataTable columns={[{key:'transaction_number',label:'#'},{key:'transaction_type',label:'Type',render:r=><Status text={r.transaction_type}/>},{key:'posted_at',label:'Date/Time',render:r=>r.posted_at?new Date(r.posted_at).toLocaleString():'-'},{key:'performed_by',label:'User',render:r=>r.performed_by||'-'},{key:'warehouse_name',label:'Warehouse'},{key:'item_sku',label:'SKU'},{key:'item_name',label:'Item'},{key:'quantity',label:'Qty',render:r=>Number(r.quantity||0).toLocaleString()},{key:'location',label:'Location',render:r=>r.location_name||r.location||'-'},{key:'lot_number',label:'Lot',render:r=>r.lot_number||'-'}]} rows={txns.data||[]}/></Section></div>; }


function Requisitions() { const req=useApi('/requisitions/'); const items=useApi('/items/'); const wh=useApi('/warehouses/'); const [f,setF]=useState({warehouse_id:'',item_id:'',quantity:'1',purpose:''}); const create=async()=>{try{await api('/requisitions/',{method:'POST',body:JSON.stringify({warehouse_id:f.warehouse_id,purpose:f.purpose,lines:[{item_id:f.item_id,quantity:Number(f.quantity)}]})});req.reload()}catch(e){alert(e.message)}};   const act=async(id,a)=>{try{await api(`/requisitions/${id}/${a}/`,{method:'POST',body:JSON.stringify({})});req.reload()}catch(e){alert(e.message)}}; const issue=async(id)=>{try{const r=await api(`/requisitions/${id}/issue/`,{method:'POST',body:JSON.stringify({})});alert(`Issued: ${r.issues?.length||0} items`);req.reload()}catch(e){alert(e.message)}}; return <div className="page-grid"><Section title="Create requisition"><div className="form-grid"><label>Warehouse<select value={f.warehouse_id} onChange={e=>setF({...f,warehouse_id:e.target.value})}><option value="">Select</option>{(wh.data||[]).map(x=><option key={x.id} value={x.id}>{x.name_en}</option>)}</select></label><label>Item<select value={f.item_id} onChange={e=>setF({...f,item_id:e.target.value})}><option value="">Select</option>{(items.data||[]).map(x=><option key={x.id} value={x.id}>{x.sku}</option>)}</select></label><label>Quantity<input type="number" step="1" value={f.quantity} onChange={e=>setF({...f,quantity:e.target.value})}/></label><label>Purpose<input value={f.purpose} onChange={e=>setF({...f,purpose:e.target.value})}/></label></div><button className="primary" onClick={create}>Submit</button></Section><Section title="Requisitions"><DataTable columns={[{key:'number',label:'Number'},{key:'requester_name',label:'Requester'},{key:'warehouse_name',label:'Warehouse'},{key:'status',label:'Status',render:r=><Status text={r.status}/>},{key:'lines',label:'Lines',render:r=>(r.lines||[]).map(l=><div key={l.id}>{l.item_name} · {l.requested_quantity}</div>)},{key:'actions',label:'Actions',render:r=><div className="row-actions">{['APPROVE','REJECT','CANCEL'].map(a=><button key={a} onClick={()=>act(r.id,a)}>{a}</button>)}{r.status==='APPROVED'&&<button className="primary" onClick={()=>issue(r.id)}>Issue</button>}</div>}]} rows={req.data||[]}/></Section></div>; }

function Transfers() { const list=useApi('/transfers/'); const items=useApi('/items/'); const wh=useApi('/warehouses/'); const [f,setF]=useState({source_warehouse_id:'',destination_warehouse_id:'',item_id:'',quantity:'1',note:''}); const create=async()=>{try{await api('/transfers/',{method:'POST',body:JSON.stringify({source_warehouse_id:f.source_warehouse_id,destination_warehouse_id:f.destination_warehouse_id,note:f.note,lines:[{item_id:f.item_id,quantity:Number(f.quantity)}]})});list.reload()}catch(e){alert(e.message)}}; const act=async(id,a)=>{try{await api(`/transfers/${id}/${a}/`,{method:'POST',body:JSON.stringify({})});list.reload()}catch(e){alert(e.message)}}; return <div className="page-grid"><Section title="Create warehouse transfer"><div className="form-grid"><label>Source<select value={f.source_warehouse_id} onChange={e=>setF({...f,source_warehouse_id:e.target.value})}><option value="">Select</option>{(wh.data||[]).map(w=><option key={w.id} value={w.id}>{w.code}</option>)}</select></label><label>Destination<select value={f.destination_warehouse_id} onChange={e=>setF({...f,destination_warehouse_id:e.target.value})}><option value="">Select</option>{(wh.data||[]).map(w=><option key={w.id} value={w.id}>{w.code}</option>)}</select></label><label>Item<select value={f.item_id} onChange={e=>setF({...f,item_id:e.target.value})}><option value="">Select</option>{(items.data||[]).map(i=><option key={i.id} value={i.id}>{i.sku}</option>)}</select></label><label>Quantity<input type="number" value={f.quantity} onChange={e=>setF({...f,quantity:e.target.value})}/></label></div><button className="primary" onClick={create}>Create Transfer</button></Section><Section title="Transfers"><DataTable columns={[{key:'number',label:'Number'},{key:'source_warehouse_name',label:'Source'},{key:'destination_warehouse_name',label:'Destination'},{key:'status',label:'Status',render:r=><Status text={r.status}/>},{key:'actions',label:'Actions',render:r=><div className="row-actions">{['APPROVE','DISPATCH','RECEIVE','CANCEL'].map(a=><button key={a} onClick={()=>act(r.id,a)}>{a}</button>)}</div>}]} rows={list.data||[]}/></Section></div>; }

function Audits() { const list=useApi('/audits/'); const wh=useApi('/warehouses/'); const users=useApi('/users/'); const [f,setF]=useState({warehouse_id:'',auditor_ids:[]}); const create=async()=>{try{await api('/audits/',{method:'POST',body:JSON.stringify(f)});list.reload()}catch(e){alert(e.message)}}; const act=async(id,a)=>{try{await api(`/audits/${id}/${a}/`,{method:'POST',body:JSON.stringify({})});list.reload()}catch(e){alert(e.message)}}; return <div className="page-grid"><Section title="Create physical stock audit"><div className="form-grid"><label>Warehouse<select value={f.warehouse_id} onChange={e=>setF({...f,warehouse_id:e.target.value})}><option value="">Select</option>{(wh.data||[]).map(w=><option key={w.id} value={w.id}>{w.name_en}</option>)}</select></label><label>Auditor<select multiple value={f.auditor_ids} onChange={e=>setF({...f,auditor_ids:[...e.target.selectedOptions].map(o=>Number(o.value))})}>{(users.data||[]).map(u=><option key={u.id} value={u.id}>{u.username}</option>)}</select></label></div><button className="primary" onClick={create}>Start audit assignment</button></Section><Section title="Audit register"><DataTable columns={[{key:'number',label:'Number'},{key:'warehouse',label:'Warehouse',render:r=>(wh.data||[]).find(w=>w.id===r.warehouse)?.name_en||r.warehouse},{key:'status',label:'Status',render:r=><Status text={r.status}/>},{key:'actions',label:'Actions',render:r=><div className="row-actions">{['START','SUBMIT','APPROVE','REJECT'].map(a=><button key={a} onClick={()=>act(r.id,a)}>{a}</button>)}</div>}]} rows={list.data||[]}/></Section></div>; }

function Reorder() { const list=useApi('/reorder/'); const items=useApi('/items/'); const wh=useApi('/warehouses/'); const [f,setF]=useState({item_id:'',warehouse_id:'',reorder_point:'10',maximum_stock:'100',reorder_quantity:'50',safety_stock:'0'}); const save=async()=>{if(!f.item_id||!f.warehouse_id){alert('Item and Warehouse are required');return}try{await api('/reorder/',{method:'POST',body:JSON.stringify(f)});list.reload()}catch(e){alert(e.message)}}; return <div className="page-grid"><Section title="Configure reorder policy"><div className="form-grid"><label>Item<select value={f.item_id} onChange={e=>setF({...f,item_id:e.target.value})}><option value="">Select</option>{(items.data||[]).map(i=><option key={i.id} value={i.id}>{i.sku} · {i.name_en}</option>)}</select></label><label>Warehouse<select value={f.warehouse_id} onChange={e=>setF({...f,warehouse_id:e.target.value})}><option value="">Select</option>{(wh.data||[]).map(w=><option key={w.id} value={w.id}>{w.name_en}</option>)}</select></label>{['reorder_point','maximum_stock','reorder_quantity','safety_stock'].map(k=><label key={k}>{k.replaceAll('_',' ')}<input type="number" value={f[k]} onChange={e=>setF({...f,[k]:e.target.value})}/></label>)}</div><button className="primary" onClick={save}>Save policy</button></Section><Section title="Reorder policies"><DataTable columns={[{key:'sku',label:'SKU'},{key:'item',label:'Item'},{key:'warehouse',label:'Warehouse'},{key:'reorder_point',label:'Reorder point'},{key:'reorder_quantity',label:'Reorder qty'}]} rows={list.data||[]}/></Section></div>; }

function Reports() { const [data,setData]=useState(null); const [cols,setCols]=useState([]); const [format,setFormat]=useState('csv'); const [snap,setSnap]=useState(''); const load=async()=>{try{const d=await api('/reports/inventory/');setData(d);setCols(d.columns)}catch(e){alert(e.message)}}; useEffect(()=>{load()},[]); const exportReport=async()=>{try{const blob=await api('/reports/inventory/',{method:'POST',body:JSON.stringify({format,columns:cols})});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=`inventory-report.${format}`;a.click();URL.revokeObjectURL(a.href)}catch(e){alert(e.message)}}; const snapshot=async()=>{try{const d=await api('/reports/monthly-snapshot/',{method:'POST',body:JSON.stringify({})});setSnap(`Snapshot ${d.snapshot_month} created with ${d.lines} lines.`)}catch(e){setSnap(e.message)}}; return <div className="page-grid"><Section title="Inventory report" action={<div className="actions"><select value={format} onChange={e=>setFormat(e.target.value)}><option>csv</option><option>xlsx</option><option>pdf</option></select><button className="primary" onClick={exportReport}>Export</button><button onClick={snapshot}>Create Monthly Snapshot</button></div>}><div className="check-grid compact">{(data?.columns||[]).map(c=><label key={c}><input type="checkbox" checked={cols.includes(c)} onChange={e=>setCols(x=>e.target.checked?[...x,c]:x.filter(v=>v!==c))}/>{c}</label>)}</div><DataTable columns={(data?.columns||[]).map(c=>({key:c,label:c,render:/(Quantity|Reserved|Available|Cost|Value)/.test(c)?row=>Number(row[c]||0).toLocaleString():undefined}))} rows={(data?.rows||[]).map(r=>Object.fromEntries((data?.columns||[]).map((c,i)=>[c,r[i]])))}/>{snap&&<div className="notice">{snap}</div>}</Section></div>; }

function Hardware() { const devices=useApi('/hardware/devices/'); const [f,setF]=useState({name:'',device_type:'RFID_READER',manufacturer:'',model:'',device_identifier:'',connection_type:'USB',status:'ACTIVE'}); const add=async()=>{try{await api('/hardware/devices/',{method:'POST',body:JSON.stringify(f)});devices.reload()}catch(e){alert(e.message)}}; const simulate=async(d)=>{let eventType='RFID',eventValue='DEMO-RFID-001'; if(d.device_type==='BLE_GATEWAY'){eventType='BLUETOOTH';eventValue='DEMO-BLE-001'} else if(d.device_type==='BARCODE_SCANNER'){eventType='BARCODE';eventValue='DEMO-BC-001'} try{await api('/hardware/events/',{method:'POST',body:JSON.stringify({device_id:d.id,event_type:'DETECTED',identifier_type:eventType,identifier_value:eventValue,confidence_score:0.82,signal_strength:0.7})});alert('Simulated hardware event sent.')}catch(e){alert(e.message)}}; return <div className="page-grid"><Section title="Hardware registry"><div className="form-grid">{Object.keys(f).map(k=><label key={k}>{k.replaceAll('_',' ')}{k==='device_type'?<select value={f[k]} onChange={e=>setF({...f,[k]:e.target.value})}>{['BARCODE_SCANNER','RFID_READER','BLE_GATEWAY','CAMERA','OTHER'].map(x=><option key={x}>{x}</option>)}</select>:<input value={f[k]} onChange={e=>setF({...f,[k]:e.target.value})}/>}</label>)}</div><button className="primary" onClick={add}>Register device</button></Section><Section title="Devices"><DataTable columns={[{key:'name',label:'Name'},{key:'device_type',label:'Type'},{key:'manufacturer',label:'Manufacturer'},{key:'model',label:'Model'},{key:'status',label:'Status'},{key:'actions',label:'Simulation',render:r=><button onClick={()=>simulate(r)}>Send detection event</button>}]} rows={devices.data||[]}/></Section><Section title="Hardware architecture"><p className="muted">Barcode scanners use browser/keyboard input. RFID and BLE use the generic device/event layer so the inventory engine remains independent of vendor-specific readers. This page includes a simulator for testing without physical hardware.</p></Section></div>; }

function Notifications() { const list=useApi('/notifications/'); const mark=async(id)=>{await api(`/notifications/${id}/`,{method:'PATCH',body:JSON.stringify({is_read:true})});list.reload()}; return <div className="page-grid"><Section title="Notifications"><DataTable columns={[{key:'created_at',label:'Time'},{key:'event_code',label:'Event'},{key:'title_en',label:'Title'},{key:'message_en',label:'Message'},{key:'is_read',label:'Status',render:r=><Status text={r.is_read?'Read':'Unread'}/>},{key:'actions',label:'',render:r=>!r.is_read?<button onClick={()=>mark(r.id)}>Mark read</button>:null}]} rows={list.data||[]}/></Section></div>; }

function DSearch() { const [q,setQ]=useState(''); const [results,setResults]=useState(null); const search=async()=>{if(!q.trim())return;try{const d=await api('/dsearch/?q='+encodeURIComponent(q));setResults(d.results)}catch(e){alert(e.message)}}; const cols=[{key:'sku',label:'SKU'},{key:'name',label:'Item'},{key:'warehouse',label:'Warehouse'},{key:'location',label:'Location'},{key:'on_hand',label:'On Hand',render:r=>Number(r.on_hand||0).toLocaleString()},{key:'reserved',label:'Reserved',render:r=>Number(r.reserved||0).toLocaleString()},{key:'available',label:'Available',render:r=>Number(r.available||0).toLocaleString()},{key:'unit_cost',label:'Unit Cost',render:r=>r.unit_cost?parseFloat(r.unit_cost).toFixed(2):''},{key:'value',label:'Value',render:r=>r.value?parseFloat(r.value).toFixed(2):''},{key:'tracking_mode',label:'Tracking'}]; return <div className="page-grid"><Section title="Detailed search"><div className="form-grid"><label>Search by SKU, item name, or barcode<input autoFocus value={q} onChange={e=>setQ(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')search()}} placeholder="Type and press Enter"/></label></div><button className="primary" onClick={search} disabled={!q.trim()}>Search</button></Section><Section title={`Results (${results?.length||0})`}>{(!results&&<div className="notice">Enter a search term and click Search.</div>)}{(results&&<DataTable columns={cols} rows={results} empty="No stock found matching your search"/>)}</Section></div>; }

function BarcodeTracking() { const tr=useApi('/inventory-unit-tracking/'); const columns=[{key:'sku',label:'SKU'}, {key:'item_name',label:'Item'}, {key:'status',label:'Status'}, {key:'warehouse',label:'Warehouse'}, {key:'quantity',label:'Qty',render:r=>Number(r.quantity||0).toLocaleString()}, {key:'unit_price',label:'Unit Price',render:r=>r.unit_price?parseFloat(r.unit_price).toFixed(2):''}, {key:'location',label:'Location'}]; const statusCols=[{key:'STOCKED',label:'Stocked'},{key:'ISSUED',label:'Issued'},{key:'RECEIVED',label:'Received'},{key:'DAMAGED',label:'Damaged'},{key:'RETURNED',label:'Returned'},{key:'RECONDITIONED',label:'Reconditioned'}]; return <div className="page-grid"><Section title="Barcode tracking status"><div className="check-grid" style={{gridTemplateColumns:'repeat(6,1fr)'}}>{statusCols.map(c=><div key={c.key} className="stat-card"><b>{c.label}</b><div className="stat-value">{(tr.data||[]).filter(x=>x.status===c.key).length}</div></div>)}</div><DataTable columns={columns} rows={(tr.data||[]).map(x=>({sku:x.barcode, item_name:x.item?.name_en, status:x.status, warehouse:x.warehouse?.code, quantity:x.quantity, unit_price:x.unit_price, location:x.last_location?.code||''}))}/></Section></div>; }
function Settings() { const list=useApi('/settings/'); const [key,setKey]=useState('inventory.valuation_method'); const [value,setValue]=useState('WEIGHTED_AVERAGE'); const [email,setEmail]=useState({smtp_host:'',smtp_port:587,security_mode:'TLS',username:'',password:'',from_email:'',from_name:'Smart Inventory',reply_to:'',timeout_seconds:15,is_enabled:false}); const save=async()=>{try{await api('/settings/',{method:'POST',body:JSON.stringify({key,value})});list.reload();alert('Setting saved.')}catch(e){alert(e.message)}}; const saveEmail=async()=>{try{await api('/settings/email/',{method:'POST',body:JSON.stringify(email)});alert('Email configuration saved.')}catch(e){alert(e.message)}}; const resetDatabase=async()=>{if(!confirm('This will permanently delete ALL inventory data (items, categories, transactions, stock, etc.). This cannot be undone. Are you sure?')){return} try{const r=await api('/settings/reset/',{method:'POST'});alert(r.message||'Database reset complete. Users, roles, permissions, warehouses, and settings have been preserved.');}catch(e){alert(e.message)}}; return <div className="page-grid"><Section title="System settings"><div className="form-grid"><label>Setting key<input value={key} onChange={e=>setKey(e.target.value)}/></label><label>Value<input value={value} onChange={e=>setValue(e.target.value)}/></label></div><button className="primary" onClick={save}>Save setting</button><div className="setting-list">{(list.data||[]).map(s=><div key={s.key}><b>{s.key}</b><span>{s.sensitive?'••••••':JSON.stringify(s.value)}</span></div>)}</div></Section><Section title="Email configuration"><div className="form-grid">{Object.keys(email).map(k=><label key={k}>{k.replaceAll('_',' ')}{k==='security_mode'?<select value={email[k]} onChange={e=>setEmail({...email,[k]:e.target.value})}><option>TLS</option><option>SSL</option><option>NONE</option></select>:k==='is_enabled'?<input type="checkbox" checked={email[k]} onChange={e=>setEmail({...email,[k]:e.target.checked})}/>:<input type={k==='password'?'password':'text'} value={email[k]} onChange={e=>setEmail({...email,[k]:e.target.value})}/>}</label>)}</div><button className="primary" onClick={saveEmail}>Save email configuration</button></Section><Section title="Danger Zone"><div className="notice"><b>Reset Database:</b> Remove all inventory data (items, categories, transactions, stock, requisitions, transfers, audits, etc.) to deploy in a new office. Users, roles, permissions, warehouses, and settings will be preserved.</div><button className="danger" style={{background:'linear-gradient(135deg,#ef4444,#dc2626)'}} onClick={resetDatabase}>Reset Database</button></Section></div>; }

function Profile({ me }) { const [f,setF]=useState({email:me.email,first_name:me.first_name,last_name:me.last_name,employee_id:me.profile?.employee_id||'',designation:me.profile?.designation||'',department:me.profile?.department||'',mobile:me.profile?.mobile||'',preferred_language:me.profile?.language||'en',theme:me.profile?.theme||'spectrum',primary_color:me.profile?.primary_color||'',background_color:me.profile?.background_color||'',text_color:me.profile?.text_color||''}); const save=async()=>{try{await api('/auth/me/',{method:'PATCH',body:JSON.stringify(f)});alert('Profile saved.')}catch(e){alert(e.message)}}; return <div className="page-grid"><Section title="Profile"><div className="form-grid">{Object.keys(f).map(k=><label key={k}>{k.replaceAll('_',' ')}<input value={f[k]} onChange={e=>setF({...f,[k]:e.target.value})}/></label>)}</div><button className="primary" onClick={save}>Save Profile</button></Section></div>; }
function LoginHistory(){ const list=useApi('/login-history/'); const force=async(id)=>{try{await api(`/users/${id}/force-logout/`,{method:'POST',body:JSON.stringify({})});list.reload()}catch(e){alert(e.message)}}; return <div className="page-grid"><Section title="Login history"><DataTable columns={[{key:'user',label:'User'},{key:'login_at',label:'Login'},{key:'logout_at',label:'Logout'},{key:'ip_address',label:'IP'},{key:'device_type',label:'Device'},{key:'country',label:'Country'},{key:'region',label:'Region'},{key:'city',label:'City'},{key:'status',label:'Status',render:r=><Status text={r.status}/>},{key:'action',label:'Action',render:r=>r.user&&<button onClick={()=>{ if(confirm(`Force logout ${r.user}?`)) force(r.user_id) }}>Force logout</button>}]} rows={list.data||[]}/></Section></div>; }
function Status({ ok=true, text }) { return <span className={`status ${String(text).toLowerCase().includes('reject')||String(text).toLowerCase().includes('cancel')||String(text).toLowerCase().includes('inactive')?'bad':ok?'good':'bad'}`}>{text}</span>; }

function Barcodes() {
  const items=useApi('/items/'); const wh=useApi('/warehouses/');
  const [f,setF]=useState({item_id:'',warehouse_id:'',quantity:10,prefix:'',start_number:1,unit_price:'',manufacturing_date:'',expiry_date:'',location_id:'',print_all:false,format:'barcode'}); const [result,setResult]=useState(null); const [genParams,setGenParams]=useState(null);
  const generate=async()=>{try{const payload={item_id:f.item_id,warehouse_id:f.warehouse_id,quantity:Number(f.quantity),start_number:Number(f.start_number),format:f.format};if(f.prefix)payload.prefix=f.prefix;if(f.unit_price)payload.unit_price=f.unit_price;if(f.manufacturing_date)payload.manufacturing_date=f.manufacturing_date;if(f.expiry_date)payload.expiry_date=f.expiry_date;if(f.location_id)payload.location_id=f.location_id;if(f.print_all)payload.print_all=true;const r=await api('/barcode/bulk/',{method:'POST',body:JSON.stringify(payload)});setResult(r);setGenParams({item_id:f.item_id,warehouse_id:f.warehouse_id,prefix:f.prefix||'',start_number:Number(f.start_number),quantity:Number(f.quantity)})}catch(e){alert(e.message)}};
  const downloadBarcode=(val)=>{window.open(`/api/barcode/${encodeURIComponent(val)}/`,'_blank')};
  const downloadQR=(val)=>{window.open(`/api/qr/${encodeURIComponent(val)}/`,'_blank')};
  const downloadAllLabels=async()=>{if(result?.label_sheet_url){window.open(result.label_sheet_url,'_blank')}else{alert('Generate with Print All enabled first')}};
  const bulkLabelUrl=(item_id, warehouse_id, prefix, start_number, quantity, label_format)=>`/api/labels/bulk/?item_id=${encodeURIComponent(item_id)}&warehouse_id=${encodeURIComponent(warehouse_id)}&prefix=${encodeURIComponent(prefix)}&start_number=${start_number}&count=${quantity}&label_format=${label_format}`;
  const downloadAllBarcodeLabels=()=>{if(genParams)window.open(bulkLabelUrl(genParams.item_id,genParams.warehouse_id,genParams.prefix,genParams.start_number,genParams.quantity,'barcode'),'_blank')};
  const downloadAllQRLabels=()=>{if(genParams)window.open(bulkLabelUrl(genParams.item_id,genParams.warehouse_id,genParams.prefix,genParams.start_number,genParams.quantity,'qr'),'_blank')};
  const locations = useApi(`/locations/`);
  const filteredLocs = (locations.data||[]).filter(l => !f.warehouse_id || l.warehouse == f.warehouse_id);
  const history = useApi('/barcode/generation-history/');
  return <div className="page-grid"><Section title="Bulk barcode generation"><div className="form-grid"><label>Item<select value={f.item_id} onChange={e=>setF({...f,item_id:e.target.value})}><option value="">Select</option>{(items.data||[]).map(x=><option key={x.id} value={x.id}>{x.sku} — {x.name_en}</option>)}</select></label><label>Warehouse<select value={f.warehouse_id} onChange={e=>setF({...f,warehouse_id:e.target.value,location_id:''})}><option value="">Select</option>{(wh.data||[]).map(x=><option key={x.id} value={x.id}>{x.code} · {x.name_en}</option>)}</select></label><label>Quantity<input type="number" min="1" max="1000" value={f.quantity} onChange={e=>setF({...f,quantity:e.target.value})}/></label><label>Unit Price<input type="number" step="0.01" value={f.unit_price} onChange={e=>setF({...f,unit_price:e.target.value})}/></label><label>Manufacturing date<input type="date" value={f.manufacturing_date} onChange={e=>setF({...f,manufacturing_date:e.target.value})}/></label><label>Expiry date<input type="date" value={f.expiry_date} onChange={e=>setF({...f,expiry_date:e.target.value})}/></label>{f.warehouse_id&&filteredLocs.length>0&&<label>Pick location<select value={f.location_id} onChange={e=>setF({...f,location_id:e.target.value})}>{filteredLocs.map(l=><option key={l.id} value={l.id}>{l.code} · {l.name_en}</option>)}</select></label>}<label>Format<select value={f.format} onChange={e=>setF({...f,format:e.target.value})}><option value="barcode">Barcode (CODE128)</option><option value="qr">QR Code</option></select></label><label><input type="checkbox" checked={f.print_all} onChange={e=>setF({...f,print_all:e.target.checked})}/> Print all at once</label></div><button className="primary" onClick={generate} disabled={!f.item_id||!f.warehouse_id}>Generate Barcodes</button></Section>
  {result && <Section title={`Generated ${result.generated} codes`} action={<div className="actions"><button className="primary" onClick={downloadAllBarcodeLabels} disabled={!genParams}>Download all barcode PDF</button><button className="primary" onClick={downloadAllQRLabels} disabled={!genParams}>Download all QR PDF</button></div>}><DataTable columns={[{key:'identifier_value',label:'Value',render:r=><div><b>{r.identifier_value}</b><br/><small>Status: {r.status} · Unit: {r.unit_oid}</small></div>},{key:'item_name',label:'Item'},{key:'actions',label:'Actions',render:r=><div className="row-actions"><button onClick={()=>downloadBarcode(r.identifier_value)}>Barcode (PDF)</button><button onClick={()=>downloadQR(r.identifier_value)}>QR Code (PDF)</button></div>}]} rows={result.barcodes||[]} empty="No codes generated" />{result.label_sheet_url && <div className="notice">Combined label sheet ready: <a href={result.label_sheet_url} target="_blank">Open label sheet</a></div>}</Section>}
  {!result && <Section title="How it works"><p className="muted small">Generate sequential, unique barcodes/QR codes linked to individual inventory units. Each code is a unique tracking number. Optional unit price, manufacturing/expiration dates, and location can be assigned at generation time. Use "Print all" to download a combined label sheet.</p></Section>}
  {history.data && <Section title={`Generation history (${history.data.length})`} action={<button onClick={history.reload} className="mini">↻ Refresh</button>}><DataTable columns={[{key:'created_at',label:'Date & Time',render:r=>new Date(r.created_at).toLocaleString()},{key:'generated_by_name',label:'Generated By'},{key:'item',label:'Item',render:r=><div><b>{r.item_sku}</b><br/><small>{r.item_name}</small></div>},{key:'item_type',label:'Type'},{key:'warehouse_code',label:'Warehouse',render:r=>`${r.warehouse_code} · ${r.warehouse_name}`},{key:'format',label:'Format',render:r=><span className="status">{r.format}</span>},{key:'quantity',label:'Qty'},{key:'actions',label:'Actions',render:r=><div className="row-actions"><button onClick={()=>window.open(bulkLabelUrl(r.item_id,r.warehouse_id,r.prefix,r.start_number,r.quantity,'barcode'),'_blank')}>Barcode PDF</button><button onClick={()=>window.open(bulkLabelUrl(r.item_id,r.warehouse_id,r.prefix,r.start_number,r.quantity,'qr'),'_blank')}>QR PDF</button><button onClick={()=>downloadBarcode(r.first_identifier)}>Single Barcode</button><button onClick={()=>downloadQR(r.first_identifier)}>Single QR</button></div>}]} rows={history.data||[]} empty="No generation history yet" />{history.error && <Err error={history.error}/>}</Section>}
  </div>; }

function Scanner() {
  const [scanValue, setScanValue] = useState('');
  const [scanResult, setScanResult] = useState(null);
  const [scanError, setScanError] = useState('');
  const [scans, setScans] = useState([]);
  const [operation, setOperation] = useState('RECEIPT');
  const [warehouseId, setWarehouseId] = useState('');
  const [scanMode, setScanMode] = useState('manual');
  const [stream, setStream] = useState(null);
  const [html5Qrcode, setHtml5Qrcode] = useState(null);
  const [isCooldown, setIsCooldown] = useState(false);
  const videoRef = useRef(null);
  const intervalRef = useRef(null);
  const warehouses = useApi('/warehouses/');
  const supportsBarcodeDetection = typeof BarcodeDetector !== 'undefined';

  // Play beep sound
  const playBeep = () => {
    try {
      const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const oscillator = audioCtx.createOscillator();
      const gainNode = audioCtx.createGain();
      oscillator.connect(gainNode);
      gainNode.connect(audioCtx.destination);
      oscillator.frequency.value = 1000;
      oscillator.type = 'sine';
      gainNode.gain.value = 0.3;
      oscillator.start();
      setTimeout(() => {
        oscillator.stop();
        audioCtx.close();
      }, 150);
    } catch (e) {
      // Fallback: use a simple audio element
      const audio = new Audio('data:audio/wav;base64,UklGRnoGAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQoGAACBhYqFbF1fdJivrJBhNjVgodDbq2EcBj+a2/LDciUFLIHO8tiJNwgZaLvt559NEAxQp+PwtmMcBjiR1/LMeSwFJHfH8N2QQAoUXrTp66hVFApGn+DyvmwhBSuBzvLZiTYIG2m98OScTgwOUarm7blmGgU7k9n1unEiBC13yO/eizEIHWq+8+OWT');
      audio.volume = 0.3;
      audio.play().catch(() => {});
    }
  };

  const resolveScan = async (value) => {
    if (!value) return;
    setScanError(''); setScanResult(null);
    try {
      const result = await api('/scan/resolve/', {method: 'POST', body: JSON.stringify({scan_value: value})});
      setScanResult(result);
    } catch (e) { setScanError(e.message); }
  };

  const handleScanInput = (e) => {
    if (e.key === 'Enter') {
      const val = e.target.value.trim();
      if (val) {
        if (scans.some(s => s.scan_value === val)) {
          setScanError('Duplicate scan: already in batch');
        } else {
          setScans([...scans, {scan_value: val, quantity: '1', unit_cost: '0'}]);
          setScanValue('');
        }
        resolveScan(val);
      }
    }
  };

  const handleScan = (val) => {
    if (!val || scans.some(s => s.scan_value === val) || isCooldown) return;
    playBeep();
    setScans(prev => [...prev, {scan_value: val, quantity: '1', unit_cost: '0'}]);
    resolveScan(val);
    setIsCooldown(true);
    setTimeout(() => setIsCooldown(false), 5000);
  };

  const startCamera = async () => {
    try {
      const s = await navigator.mediaDevices.getUserMedia({video: {facingMode: 'environment'}});
      setStream(s);
      setScanError('');
      if (videoRef.current) videoRef.current.srcObject = s;
      
      if (supportsBarcodeDetection) {
        const detector = new BarcodeDetector({formats: ['code_128', 'ean_13', 'qr_code', 'code_39', 'data_bar', 'upc_a', 'upc_e']});
        intervalRef.current = setInterval(async () => {
          if (!videoRef.current || videoRef.current.readyState < 2 || isCooldown) return;
          try {
            const barcodes = await detector.detect(videoRef.current);
            if (barcodes.length > 0) {
              const val = barcodes[0].rawValue.trim();
              handleScan(val);
            }
          } catch (e) { /* ignore detection errors */ }
        }, 500);
      } else {
        // Use html5-qrcode as fallback
        const qrcode = new Html5Qrcode('qr-reader');
        setHtml5Qrcode(qrcode);
        try {
          await qrcode.start(
            { facingMode: 'environment' },
            { 
              fps: 10, 
              qrbox: { width: 250, height: 250 },
              formatsToSupport: [
                Html5QrcodeSupportedFormats.QR_CODE,
                Html5QrcodeSupportedFormats.CODE_128,
                Html5QrcodeSupportedFormats.EAN_13,
                Html5QrcodeSupportedFormats.EAN_8,
                Html5QrcodeSupportedFormats.UPC_A,
                Html5QrcodeSupportedFormats.UPC_E,
                Html5QrcodeSupportedFormats.CODE_39,
                Html5QrcodeSupportedFormats.CODE_93,
                Html5QrcodeSupportedFormats.CODABAR,
                Html5QrcodeSupportedFormats.ITF,
              ]
            },
            (decodedText) => {
              handleScan(decodedText);
            },
            (error) => { /* ignore scan errors */ }
          );
        } catch (e) {
          setScanError('Camera scanning failed: ' + e.message);
        }
      }
    } catch (e) { setScanError('Camera access denied: ' + e.message); }
  };

  const stopCamera = () => {
    if (intervalRef.current) clearInterval(intervalRef.current);
    if (html5Qrcode) {
      html5Qrcode.stop().catch(() => {});
      setHtml5Qrcode(null);
    }
    if (stream) stream.getTracks().forEach(t => t.stop());
    setStream(null);
    setScanError('');
  };

  useEffect(() => () => stopCamera(), []);

  const toggleScanMode = () => {
    if (scanMode === 'manual') { startCamera(); setScanMode('camera'); }
    else { stopCamera(); setScanMode('manual'); }
  };

  const handleBulkSubmit = async () => {
    if (!warehouseId || scans.length === 0) { alert('Select warehouse and add scans'); return; }
    try {
      const r = await api('/stock/bulk/', {method: 'POST', body: JSON.stringify({
        operation, warehouse_id: warehouseId, scans: scans.map(s => ({scan_value: s.scan_value, quantity: Number(s.quantity), unit_cost: Number(s.unit_cost)}))
      })});
      const ok = r.results.filter(x=>x.status==='OK').length;
      const dup = r.results.filter(x=>x.status==='DUPLICATE').length;
      const err = r.results.filter(x=>x.status==='ERROR').length;
      const msg = `Processed: ${ok} OK, ${dup} duplicates, ${err} errors.\n` +
        r.results.filter(x=>x.status==='OK').map(x=>`${x.scan_value}: ${x.unit_status||'N/A'}`).join('\n');
      alert(msg);
      setScans([]);
    } catch (e) { alert(e.message); }
  };

  const handleBarcodeDownload = (value, type) => {
    const url = `/api/${type === 'qr' ? 'qr' : 'barcode'}/${encodeURIComponent(value)}/`;
    window.open(url, '_blank');
  };

  const handleLabelDownload = () => {
    if (!scanResult?.item?.id) return;
    window.open(`/api/labels/?item_id=${scanResult.item.id}`, '_blank');
  };

  return <div className="page-grid">
    <Section title="Scan input">
      <div className="form-grid">
        <label>Scan mode
          <select value={scanMode} onChange={e=>{if(e.target.value==='camera')startCamera();else stopCamera();setScanMode(e.target.value)}}>
            <option value="manual">Manual / Keyboard scanner</option>
            <option value="camera">Camera (webcam)</option>
          </select>
        </label>
        {isCooldown && <div className="alert warning" style={{animation:'pulse 1s infinite'}}>⏳ Cooldown: 5 seconds...</div>}
        {scanMode === 'camera' && supportsBarcodeDetection && videoRef && (
          <div style={{position:'relative'}}>
            <video ref={videoRef} autoPlay playsInline style={{width:'100%',maxWidth:'480px',borderRadius:'8px'}} />
            <button className="secondary" onClick={stopCamera}>Stop camera</button>
          </div>
        )}
        {scanMode === 'camera' && !supportsBarcodeDetection && (
          <div>
            <div id="qr-reader" style={{width:'100%',maxWidth:'480px'}} />
            <button className="secondary" onClick={stopCamera}>Stop camera</button>
          </div>
        )}
        {scanMode === 'manual' && <>
        <label>Scan value<input autoFocus value={scanValue} onChange={(e) => setScanValue(e.target.value)} onKeyDown={handleScanInput} placeholder="Scan barcode/QR and press Enter" /></label>
        </>}
        {scanError && <div className="alert danger">{scanError}</div>}
        {scanResult && scanResult.found && <div className="notice">
          <div><b>Found:</b> {scanResult.identifier_type}</div>
          {scanResult.inventory_unit && <div><div><b>Item:</b> {scanResult.inventory_unit.sku} — {scanResult.inventory_unit.item}</div><div><b>Unit OID:</b> {scanResult.inventory_unit.oid}</div><div><b>Status:</b> <Status text={scanResult.inventory_unit.status}/></div>{scanResult.inventory_unit.location && <div><b>Location:</b> {scanResult.inventory_unit.location} ({scanResult.inventory_unit.location_code})</div>}{scanResult.inventory_unit.warehouse && <div><b>Warehouse:</b> {scanResult.inventory_unit.warehouse_name || scanResult.inventory_unit.warehouse}</div>}{scanResult.inventory_unit.unit_price && <div><b>Unit Price:</b> {scanResult.inventory_unit.unit_price}</div>}{scanResult.inventory_unit.manufacturing_date && <div><b>Mfg Date:</b> {scanResult.inventory_unit.manufacturing_date}</div>}{scanResult.inventory_unit.expiry_date && <div><b>Expiry:</b> {scanResult.inventory_unit.expiry_date}</div>}</div>}
          {!scanResult.inventory_unit && scanResult.item && <div><b>Item:</b> {scanResult.item.sku} — {scanResult.item.name}</div>}
          <div className="row-actions">
            <button className="link-button" onClick={() => handleBarcodeDownload(scanResult.inventory_unit?.oid || scanResult.item?.sku)}>Download barcode</button>
            <button className="link-button" onClick={() => handleBarcodeDownload(scanResult.inventory_unit?.oid || scanResult.item?.sku, 'qr')}>Download QR</button>
            <button className="link-button" onClick={handleLabelDownload}>Download label</button>
          </div>
        </div>}
        {!scanResult?.found && scanResult && <div className="alert danger">Scan not recognized.</div>}
      </div>
    </Section>
    <Section title="Batch operations">
      <div className="form-grid">
        <label>Warehouse<select value={warehouseId} onChange={e=>setWarehouseId(e.target.value)}>
          <option value="">Select</option>{(warehouses.data||[]).map(w=><option key={w.id} value={w.id}>{w.code} · {w.name_en}</option>)}</select></label>
        <label>Operation<select value={operation} onChange={e=>setOperation(e.target.value)}>{['RECEIPT','ISSUE','OPENING','RETURN','ADJUSTMENT'].map(x=><option key={x} value={x}>{x}</option>)}</select></label>
      </div>
      <DataTable
        columns={[{key:'scan_value',label:'Scan Value'},{key:'quantity',label:'Qty',render:r=>scans.find(s=>s.scan_value===r.scan_value)?.quantity||''},{key:'unit_cost',label:'Cost',render:r=>scans.find(s=>s.scan_value===r.scan_value)?.unit_cost||''}]}
        rows={scans}
        empty="Scan items to build a batch"
      />
      <div className="actions">
        <button className="primary" onClick={handleBulkSubmit} disabled={scans.length===0}>Process batch</button>
        <button onClick={()=>setScans([])}>Clear</button>
      </div>
    </Section>
    <Section title="How it works">
      <p className="muted small">Scan a barcode/QR — the system resolves it to the tracked inventory unit, showing product name, SKU, location, warehouse, price, and dates. Add multiple scans to the batch, select an operation (RECEIPT = stock in, ISSUE = stock out), and process. Each barcode is a unique tracking number registered at generation time.</p>
      <p className="muted small">Use a keyboard barcode scanner for fast input, or enable camera mode to scan with your laptop webcam via the native Barcode Detection API (Chrome/Edge recommended).</p>
    </Section>
  </div>;
}

function StockLevels() {
  const [whId, setWhId] = useState('');
  const wh = useApi('/warehouses/');
  const balances = useApi('/stock/balances/');
  const filtered = (balances.data||[]).filter(b => (!whId || b.warehouse_id === whId));
  const cols = [{key:'sku',label:'SKU'},{key:'name',label:'Name'},{key:'warehouse',label:'Warehouse'},{key:'location',label:'Location'},{key:'available',label:'Available',render:r=>Number(r.available||0).toLocaleString()},{key:'reserved',label:'Reserved',render:r=>Number(r.reserved||0).toLocaleString()},{key:'on_hand',label:'On Hand',render:r=>Number(r.on_hand||0).toLocaleString()},{key:'damaged',label:'Damaged',render:r=>Number(r.damaged||0).toLocaleString()},{key:'receipt',label:'Receipt',render:r=>Number(r.receipt||0).toLocaleString()},{key:'issued',label:'Issued',render:r=>Number(r.issued||0).toLocaleString()},{key:'opening',label:'Opening',render:r=>Number(r.opening||0).toLocaleString()},{key:'returned',label:'Returned',render:r=>Number(r.returned||0).toLocaleString()},{key:'unit_cost',label:'Cost',render:r=>r.unit_cost?`৳ ${parseFloat(r.unit_cost).toFixed(2)}`:''},{key:'status',label:'Status',render:r=><Status text={r.status}/>}];  return <div className="page-grid"><Section title="Filter"><div className="form-grid"><label>Warehouse<select value={whId} onChange={e=>{setWhId(e.target.value);balances.reload(e.target.value?'?warehouse_id='+encodeURIComponent(e.target.value):'')}}><option value="">All</option>{(wh.data||[]).map(w=><option key={w.id} value={w.id}>{w.code} · {w.name_en}</option>)}</select></label></div><button className="primary" onClick={()=>balances.reload(whId?'?warehouse_id='+encodeURIComponent(whId):'')}>Refresh</button></Section><Section title="Current stock levels"><DataTable columns={cols} rows={filtered} empty="No stock balances found"/></Section></div>;
}

createRoot(document.getElementById('root')).render(<App />);
