import React, { useEffect, useMemo, useState } from 'react';
import {
  Activity, AlertTriangle, ArrowUpRight, Bell, BrainCircuit, Building2,
  ChartNoAxesCombined, CheckCircle2, ChevronDown, ChevronRight, CircleHelp,
  Clock3, Database, Download, FileText, FlaskConical, Key, Layers3, LogIn,
  LogOut, Menu, Play, Plug, Plus, RefreshCw, Search, Server, Settings,
  Shield, ShieldAlert, ShieldCheck, Sparkles, Terminal, Trash2, Users,
  Workflow, X, Zap
} from 'lucide-react';
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis
} from 'recharts';
import { apiRequest, clearAuthState, getAuthState, setAuthState } from './api';
import AuthModal from './components/AuthModal';
import MarkdownView from './components/MarkdownView';
import { AlertPopupStack, NotificationDrawer, useRealtimeAlerts } from './components/AlertPopupSystem';
import { CompliancePage, CopilotPromptSection, FloatingAskAssistant } from './components/CopilotHome';
import { AdminPage, IntegrationsPage, SettingsPage } from './components/SettingsPages';
import {
  AppMonitoringPage,
  ApplicationRegistryPage,
  BugTrackingRcaPage,
  PerfSecurityReleasePage,
  TestManagementPage,
} from './components/QualityEngineeringPages';

const money = (n) => '$' + Number(n || 0).toFixed(4);
const num = (n) => Number(n || 0).toLocaleString();

function formatDelta(val, suffix = '%', invertGood = false) {
  if (val === null || val === undefined) return { text: '—', cls: '' };
  const sign = val > 0 ? '+' : '';
  const good = invertGood ? val <= 0 : val >= 0;
  return { text: `${sign}${val}${suffix}`, cls: good ? 'up' : 'warn' };
}

const NAV_GROUPS = [
  {
    id: 'overview',
    label: 'OVERVIEW',
    items: [
      { id: 'Dashboard', label: 'Dashboard', icon: ChartNoAxesCombined, color: '#7957E8' },
      { id: 'Aether Copilot', label: 'Aether Copilot', icon: Sparkles, color: '#16BDE0' },
      { id: 'Compliance (PII)', label: 'Compliance (PII)', icon: ShieldCheck, color: '#20B77A' },
    ],
  },
  {
    id: 'testing',
    label: 'AI TESTING',
    items: [
      { id: 'Test Suites', label: 'Test Suites', icon: FlaskConical, color: '#397BEE' },
      { id: 'Test Cases', label: 'Test Cases', icon: FileText, color: '#16BDE0' },
      { id: 'Test Runs', label: 'Test Runs', icon: Play, color: '#17B8A6' },
      { id: 'Regression Testing', label: 'Regression Testing', icon: RefreshCw, color: '#7952D4' },
      { id: 'Load Testing', label: 'Load Testing', icon: Activity, color: '#F39B55' },
    ],
  },
  {
    id: 'validation',
    label: 'AI VALIDATION',
    items: [
      { id: 'Accuracy', label: 'Accuracy', icon: CheckCircle2, color: '#20B77A' },
      { id: 'Hallucination', label: 'Hallucination', icon: ShieldAlert, color: '#EA70B5' },
      { id: 'Groundedness', label: 'Groundedness', icon: ShieldCheck, color: '#17B8A6' },
      { id: 'Safety', label: 'Safety', icon: Shield, color: '#397BEE' },
      { id: 'Bias Detection', label: 'Bias Detection', icon: Sparkles, color: '#7957E8' },
    ],
  },
  {
    id: 'evaluation',
    label: 'AI EVALUATION',
    items: [
      { id: 'Datasets', label: 'Datasets', icon: Database, color: '#397BEE' },
      { id: 'Evaluators', label: 'Evaluators', icon: BrainCircuit, color: '#7957E8' },
      { id: 'Evaluation Runs', label: 'Evaluation Runs', icon: Play, color: '#20B77A' },
      { id: 'Reports', label: 'Reports', icon: FileText, color: '#16BDE0' },
    ],
  },
  {
    id: 'observability',
    label: 'OBSERVABILITY',
    items: [
      { id: 'Traces', label: 'Traces', icon: Workflow, color: '#7957E8' },
      { id: 'Spans', label: 'Spans', icon: Layers3, color: '#397BEE' },
      { id: 'Logs', label: 'Logs', icon: Terminal, color: '#17B8A6' },
      { id: 'Sessions', label: 'Sessions', icon: Clock3, color: '#F39B55' },
    ],
  },
  {
    id: 'monitoring',
    label: 'AI MONITORING',
    items: [
      { id: 'Models', label: 'Models', icon: Layers3, color: '#7952D4' },
      { id: 'Applications', label: 'Applications', icon: Server, color: '#397BEE' },
      { id: 'AI Agents', label: 'AI Agents', icon: BrainCircuit, color: '#16BDE0' },
      { id: 'Providers', label: 'Providers', icon: Plug, color: '#20B77A' },
    ],
  },
  {
    id: 'intelligence',
    label: 'INTELLIGENCE',
    items: [
      { id: 'AI Insights', label: 'AI Insights', icon: Sparkles, color: '#7957E8' },
      { id: 'Anomalies', label: 'Anomalies', icon: AlertTriangle, color: '#F39B55' },
      { id: 'Incidents', label: 'Incidents', icon: Bell, color: '#EA70B5' },
    ],
  },
  {
    id: 'management',
    label: 'MANAGEMENT',
    items: [
      { id: 'Cost Analytics', label: 'Cost Analytics', icon: Zap, color: '#20B77A' },
      { id: 'Alerts', label: 'Alerts', icon: Bell, color: '#F39B55' },
      { id: 'Integrations', label: 'Integrations', icon: Plug, color: '#397BEE' },
      { id: 'API Keys', label: 'API Keys', icon: Key, color: '#7957E8' },
    ],
  },
  {
    id: 'administration',
    label: 'ADMINISTRATION',
    items: [
      { id: 'Team Members', label: 'Team Members', icon: Users, color: '#397BEE' },
      { id: 'Organizations', label: 'Organizations', icon: Building2, color: '#7952D4' },
      { id: 'Workspaces', label: 'Workspaces', icon: Layers3, color: '#17B8A6' },
      { id: 'Settings', label: 'Settings', icon: Settings, color: '#64748B' },
    ],
  },
  {
    id: 'quality_engineering',
    label: 'QUALITY ENGINEERING',
    items: [
      { id: 'Application Registry', label: 'Application Registry', icon: Server, color: '#397BEE' },
      { id: 'Test Management', label: 'Test Management', icon: FlaskConical, color: '#7957E8' },
      { id: 'Manual Testing', label: 'Manual Testing', icon: Play, color: '#16BDE0' },
      { id: 'Automated Testing', label: 'Automated Testing', icon: Zap, color: '#17B8A6' },
      { id: 'Bug Tracking', label: 'Bug Tracking', icon: ShieldAlert, color: '#EA70B5' },
      { id: 'Root-Cause Analysis', label: 'Root-Cause Analysis', icon: BrainCircuit, color: '#7952D4' },
      { id: 'Performance Testing', label: 'Performance Testing', icon: Activity, color: '#F39B55' },
      { id: 'Security Testing', label: 'Security Testing', icon: Shield, color: '#20B77A' },
      { id: 'Release Readiness', label: 'Release Readiness', icon: CheckCircle2, color: '#397BEE' },
    ],
  },
  {
    id: 'app_monitoring',
    label: 'APPLICATION MONITORING',
    items: [
      { id: 'Application Health', label: 'Application Health', icon: Activity, color: '#20B77A' },
      { id: 'Frontend Monitoring', label: 'Frontend Monitoring', icon: Sparkles, color: '#397BEE' },
      { id: 'Backend Monitoring', label: 'Backend Monitoring', icon: Server, color: '#7957E8' },
      { id: 'Infrastructure Monitoring', label: 'Infrastructure Monitoring', icon: Database, color: '#17B8A6' },
    ],
  },
];

function App() {
  const [page, setPageState] = useState(() => {
    const h = decodeURIComponent((window.location.hash || '').replace(/^#\/?/, ''));
    return h || 'Dashboard';
  });
  const setPage = (next) => {
    setPageState(next);
    window.location.hash = `#/${encodeURIComponent(next)}`;
    if (!['Traces', 'Spans', 'Logs', 'Sessions'].includes(next)) {
      setQuery('');
    }
  };
  useEffect(() => {
    const onHash = () => {
      const h = decodeURIComponent((window.location.hash || '').replace(/^#\/?/, ''));
      if (h) setPageState(h);
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  const [expandedGroups, setExpandedGroups] = useState({
    overview: true,
    testing: true,
    validation: false,
    evaluation: true,
    observability: true,
    monitoring: true,
    intelligence: true,
    management: true,
    administration: true,
    quality_engineering: true,
    app_monitoring: true,
  });
  const [timeRange, setTimeRange] = useState('24h');
  const [mobileMenu, setMobileMenu] = useState(false);
  const [showAuth, setShowAuth] = useState(false);
  const [showHelp, setShowHelp] = useState(false);

  const [user, setUser] = useState(null);
  const [workspaces, setWorkspaces] = useState([]);
  const [workspaceId, setWorkspaceId] = useState(() => getAuthState().workspaceId);
  const [orgId, setOrgId] = useState('');

  const [overview, setOverview] = useState({});
  const [events, setEvents] = useState([]);
  const [breakdown, setBreakdown] = useState({ services: [], models: [] });
  const [alerts, setAlerts] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [anomaliesData, setAnomaliesData] = useState({ anomalies: [] });
  const [evals, setEvals] = useState([]);
  const [datasets, setDatasets] = useState([]);
  const [suites, setSuites] = useState([]);
  const [services, setServices] = useState([]);
  const [envFilter, setEnvFilter] = useState('');
  const [modelAnalytics, setModelAnalytics] = useState([]);
  const [costSummary, setCostSummary] = useState({});
  const [budget, setBudget] = useState({});
  const [adminHealth, setAdminHealth] = useState({});
  const [compliance, setCompliance] = useState({});

  const [insightData, setInsightData] = useState(null);
  const [insightHistory, setInsightHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [selected, setSelected] = useState(null);
  const [traceTimeline, setTraceTimeline] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedIncident, setSelectedIncident] = useState(null);
  const [incidentComment, setIncidentComment] = useState('');
  const [toast, setToast] = useState('');

  // Forms
  const [newRuleName, setNewRuleName] = useState('');
  const [newRuleMetric, setNewRuleMetric] = useState('error_rate');
  const [newRuleThreshold, setNewRuleThreshold] = useState('5');
  const [newRuleSeverity, setNewRuleSeverity] = useState('critical');
  const [budgetInput, setBudgetInput] = useState('500');
  const [dsName, setDsName] = useState('');
  const [casePrompt, setCasePrompt] = useState('');
  const [caseExpected, setCaseExpected] = useState('');
  const [selectedDs, setSelectedDs] = useState('');

  const notify = (m) => {
    setToast(m);
    setTimeout(() => setToast(''), 3200);
  };

  const realtime = useRealtimeAlerts(workspaceId, () => refresh());

  async function loadUser() {
    const { accessToken } = getAuthState();
    if (!accessToken) {
      setUser(null);
      setWorkspaces([]);
      setOrgId('');
      return;
    }
    try {
      const me = await apiRequest('/api/v1/auth/me');
      setUser(me);
      setWorkspaces(me.workspaces || []);
      const activeWs =
        workspaceId && (me.workspaces || []).some((w) => w.id === workspaceId)
          ? workspaceId
          : me.workspaces?.[0]?.id || '';
      if (activeWs !== workspaceId) {
        setWorkspaceId(activeWs);
        setAuthState({ workspaceId: activeWs });
      }
      setOrgId(me.organizations?.[0]?.id || '');
    } catch {
      setUser(null);
    }
  }

  async function refresh() {
    setLoading(true);
    try {
      const qs = `time_range=${timeRange}`;
      const [ov, ev, bd, al, inc, anm, evl, svcs, ma, cs, bg, adm, hist, comp] = await Promise.all([
        apiRequest(`/api/v1/overview?${qs}`),
        apiRequest(`/api/v1/events?${qs}&limit=200`),
        apiRequest(`/api/v1/breakdown?${qs}`),
        apiRequest('/api/v1/alerts'),
        apiRequest('/api/v1/incidents'),
        apiRequest('/api/v1/ai/anomalies'),
        apiRequest('/api/v1/evaluations'),
        apiRequest(`/api/v1/services${envFilter ? `?environment=${envFilter}` : ''}`),
        apiRequest(`/api/v1/models/analytics?${qs}`),
        apiRequest(`/api/v1/costs/summary?${qs}`),
        apiRequest('/api/v1/costs/budget'),
        apiRequest('/api/v1/admin/health'),
        apiRequest('/api/v1/ai/insights/history'),
        apiRequest('/api/v1/ai/compliance'),
      ]);
      setOverview(ov);
      setEvents(ev);
      setBreakdown(bd);
      setAlerts(al);
      setIncidents(inc);
      setAnomaliesData(anm);
      setEvals(evl);
      setServices(svcs);
      setModelAnalytics(ma);
      setCostSummary(cs);
      setBudget(bg);
      setBudgetInput(String(bg.monthly_limit_usd ?? 500));
      setAdminHealth(adm);
      setInsightHistory(hist);
      setCompliance(comp);

      const [dss, sts] = await Promise.all([
        apiRequest('/api/v1/evaluations/datasets'),
        apiRequest('/api/v1/evaluations/suites'),
      ]);
      setDatasets(dss);
      setSuites(sts);
      if (dss.length && !selectedDs) setSelectedDs(dss[0].id);
    } catch (e) {
      notify(e.message || 'API connection failed');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadUser().then(refresh);
  }, []);

  useEffect(() => {
    refresh();
  }, [timeRange, workspaceId, envFilter]);

  async function seed() {
    try {
      const r = await apiRequest('/api/v1/demo/seed', { method: 'POST' });
      notify(r.message);
      refresh();
    } catch (e) {
      notify(e.message);
    }
  }

  async function runAI() {
    setLoading(true);
    try {
      const r = await apiRequest('/api/v1/ai/insights', { method: 'POST' });
      setInsightData(r);
      setPage('AI Insights');
      refresh();
    } catch (e) {
      notify(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function openTrace(ev) {
    setSelected(ev);
    setTraceTimeline(null);
    const tid = ev.trace_id || ev.id;
    try {
      const tl = await apiRequest(`/api/v1/traces/${encodeURIComponent(tid)}`);
      setTraceTimeline(tl);
    } catch {
      // ignore
    }
  }

  const filtered = useMemo(
    () =>
      events.filter(
        (e) =>
          (statusFilter === 'all' || (statusFilter === 'error' ? e.status !== 'ok' : e.status === 'ok')) &&
          [e.service, e.name, e.model, e.id, e.trace_id].join(' ').toLowerCase().includes(query.toLowerCase())
      ),
    [events, statusFilter, query]
  );

  const chart = useMemo(() => {
    const map = {};
    events
      .slice()
      .reverse()
      .forEach((e) => {
        const d = new Date(e.timestamp);
        const k = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        map[k] ??= { time: k, requests: 0, errors: 0 };
        map[k].requests++;
        if (e.status !== 'ok') map[k].errors++;
      });
    return Object.values(map).slice(-20);
  }, [events]);

  const firingCount = alerts.filter((a) => a.status === 'firing').length;
  const openIncidentsCount = incidents.filter((i) => i.status !== 'resolved').length;
  const avgQuality = evals.length
    ? (evals.reduce((acc, e) => acc + Number(e.quality || 0), 0) / evals.length).toFixed(1)
    : '—';
  const avgLatency = services.length
    ? Math.round(services.reduce((acc, s) => acc + Number(s.avg_latency_ms || 0), 0) / services.length)
    : Math.round(overview.p95_latency_ms || 0);
  const successReqs = Math.max(0, Number(overview.requests || 0) - Number(overview.errors || 0));

  const deltas = overview.deltas || {};
  const kpis = [
    ['Total AI Requests', num(overview.requests), 'Across all services', formatDelta(deltas.requests_pct), Activity, 'var(--grad-primary)'],
    ['Successful Requests', num(successReqs), 'Completed with OK status', formatDelta(deltas.requests_pct), CheckCircle2, 'var(--grad-success)'],
    ['Error Rate', (overview.error_rate || 0) + '%', 'Failed / total calls', formatDelta(deltas.error_rate_diff, ' pts', true), AlertTriangle, 'var(--grad-warm)'],
    ['Average Latency', num(avgLatency) + ' ms', `P95: ${num(overview.p95_latency_ms)} ms`, formatDelta(deltas.p95_latency_pct, '%', true), Clock3, 'var(--grad-analytics)'],
    ['Total Tokens', num(overview.tokens), 'Input + output tokens', formatDelta(deltas.tokens_pct), BrainCircuit, 'var(--grad-secondary)'],
    ['AI Expenditure', money(overview.spend_usd), 'Estimated model spend', formatDelta(deltas.spend_pct, '%', true), Zap, 'var(--grad-success)'],
    ['AI Quality Score', avgQuality === '—' ? '—' : `${avgQuality}/100`, `${evals.length} evaluation runs`, { text: 'Live', cls: 'up' }, ShieldCheck, 'var(--grad-primary)'],
    ['Active Incidents', String(openIncidentsCount), `${firingCount} alert rules firing`, { text: openIncidentsCount ? 'Action needed' : 'Nominal', cls: openIncidentsCount ? 'warn' : 'up' }, Bell, 'var(--grad-warm)'],
  ];

  // Map sidebar sub-pages cleanly to functional sections
  const isTestingOrEval = ['Test Suites', 'Test Cases', 'Test Runs', 'Regression Testing', 'Load Testing', 'Accuracy', 'Hallucination', 'Groundedness', 'Safety', 'Bias Detection', 'Datasets', 'Evaluators', 'Evaluation Runs', 'Reports'].includes(page);
  const isTraces = ['Traces', 'Spans', 'Logs', 'Sessions'].includes(page);
  const isMonitoring = ['Models', 'Applications', 'AI Agents', 'Providers'].includes(page);
  const isIntelligence = ['AI Insights', 'Anomalies'].includes(page);
  const isAlertsIncidents = ['Alerts', 'Incidents'].includes(page);
  const isIntegrations = ['Integrations', 'API Keys'].includes(page);
  const isSettings = ['Team Members', 'Organizations', 'Workspaces', 'Settings'].includes(page);
  const isQeApps = page === 'Application Registry';
  const isQeTests = ['Test Management', 'Manual Testing', 'Automated Testing'].includes(page);
  const isQeBugs = ['Bug Tracking', 'Root-Cause Analysis'].includes(page);
  const isQePerfSec = ['Performance Testing', 'Security Testing', 'Release Readiness'].includes(page);
  const isAppMonitoring = ['Application Health', 'Frontend Monitoring', 'Backend Monitoring', 'Infrastructure Monitoring'].includes(page);

  return (
    <div className="app">
      <div className="app-bg-accent" aria-hidden="true" />
      <div className={`sidebar-backdrop ${mobileMenu ? 'open' : ''}`} onClick={() => setMobileMenu(false)} />

      <aside className={`sidebar ${mobileMenu ? 'open' : ''}`}>
        <div className="brand">
          <div className="brandmark"><Activity size={21} /></div>
          <div style={{ flex: 1 }}>
            <b>AETHER<span>OPS</span></b>
            <small>AI OBSERVABILITY</small>
          </div>
          <button className="iconbtn sidebar-close-btn" onClick={() => setMobileMenu(false)} aria-label="Close menu">
            <X size={16} />
          </button>
        </div>

        <div className="workspace">
          <div className="workspace-icon">{user ? (workspaces.find((w) => w.id === workspaceId)?.name?.[0] || 'W') : 'D'}</div>
          <div style={{ flex: 1, minWidth: 0 }}>
            {user && workspaces.length > 0 ? (
              <select
                value={workspaceId}
                onChange={(e) => {
                  setWorkspaceId(e.target.value);
                  setAuthState({ workspaceId: e.target.value });
                }}
              >
                {workspaces.map((w) => (
                  <option key={w.id} value={w.id}>{w.name}</option>
                ))}
              </select>
            ) : (
              <b style={{ fontSize: 13 }}>Production Workspace</b>
            )}
            <small style={{ display: 'block', fontSize: 11, color: '#64748b' }}>
              {user ? user.organizations?.[0]?.name : 'Sign in to connect'}
            </small>
          </div>
        </div>

        <button
          className="btn primary"
          style={{ width: '100%', justifyContent: 'center', marginBottom: 12 }}
          onClick={() => {
            setPage('Alerts');
            setMobileMenu(false);
          }}
        >
          <Plus size={16} /> Add monitor
        </button>

        {NAV_GROUPS.map((grp) => {
          const isOpen = !!expandedGroups[grp.id];
          return (
            <div className="navgroup" key={grp.id}>
              <button
                className="navgroup-btn"
                onClick={() => setExpandedGroups((prev) => ({ ...prev, [grp.id]: !prev[grp.id] }))}
              >
                <span>{grp.label}</span>
                {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              </button>
              {isOpen &&
                grp.items.map((item) => {
                  const Icon = item.icon;
                  const badge =
                    item.id === 'Alerts' && firingCount > 0
                      ? firingCount
                      : item.id === 'Incidents' && openIncidentsCount > 0
                      ? openIncidentsCount
                      : 0;
                  return (
                    <button
                      key={item.id}
                      className={`navitem ${page === item.id ? 'active' : ''}`}
                      onClick={() => {
                        setPage(item.id);
                        setMobileMenu(false);
                      }}
                    >
                      <Icon size={17} style={{ color: item.color }} />
                      <span>{item.label}</span>
                      {badge > 0 && <em>{badge}</em>}
                    </button>
                  );
                })}
            </div>
          );
        })}

        <div className="sidebar-bottom">
          <div className="user">
            <div className="avatar">{user ? user.full_name.slice(0, 2).toUpperCase() : 'DM'}</div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <b>{user ? user.full_name : 'Guest (Demo)'}</b>
              <small>{user ? user.email : 'Sign in for multi-tenant'}</small>
            </div>
            {user ? (
              <button
                className="iconbtn"
                title="Sign out"
                onClick={() => {
                  clearAuthState();
                  setUser(null);
                  setWorkspaceId('');
                  notify('Signed out');
                  refresh();
                }}
              >
                <LogOut size={15} />
              </button>
            ) : (
              <button className="iconbtn" title="Sign in" onClick={() => setShowAuth(true)}>
                <LogIn size={15} />
              </button>
            )}
          </div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div className="crumb">
            <button className="iconbtn mobile-menu-btn" onClick={() => setMobileMenu(true)} aria-label="Open menu">
              <Menu size={18} />
            </button>
            <span>Workspace</span>
            <ChevronRight size={14} />
            <b>{page}</b>
          </div>

          <div className="topbar-search">
            <Search size={15} color="#64748b" />
            <input
              placeholder="Search traces, models, services..."
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                if (page === 'Dashboard' && e.target.value) setPage('Traces');
              }}
            />
            {query && (
              <button className="iconbtn" style={{ padding: 4, border: 0 }} onClick={() => setQuery('')} aria-label="Clear search">
                <X size={13} />
              </button>
            )}
          </div>

          <div className="topright">
            <select className="select-pill" value={timeRange} onChange={(e) => setTimeRange(e.target.value)}>
              <option value="1h">Last 1h</option>
              <option value="24h">Last 24h</option>
              <option value="7d">Last 7d</option>
              <option value="30d">Last 30d</option>
              <option value="all">All time</option>
            </select>
            <button className="iconbtn" style={{ position: 'relative' }} onClick={() => setDrawerOpen(true)} title="Notifications">
              <Bell size={17} />
              {realtime.unreadCount > 0 && <span className="notif-badge">{realtime.unreadCount}</span>}
            </button>
            <button className="iconbtn" onClick={() => setShowHelp(true)} title="Help & Quickstart">
              <CircleHelp size={17} />
            </button>
            <button className="iconbtn" onClick={refresh} title="Refresh">
              <RefreshCw size={17} />
            </button>
            {!user && (
              <button className="btn primary small" onClick={() => setShowAuth(true)}>
                <LogIn size={14} /> Sign in
              </button>
            )}
          </div>
        </header>

        <div className="content">
          <div className="pagehead">
            <div>
              <div className="eyebrow">AETHEROPS ENTERPRISE · {page.toUpperCase()}</div>
              <h1>{page === 'Dashboard' ? 'AI Operations Command Center' : page}</h1>
              <p>Unified AI testing, validation, distributed tracing, cost governance, and real-time anomaly detection.</p>
            </div>
            <div className="actions">
              <button className="btn secondary" onClick={() => setPage('Application Registry')}><Server size={16} /> Connect App</button>
              <button className="btn primary" onClick={runAI}><Sparkles size={16} /> AI analysis</button>
            </div>
          </div>

          {loading && !events.length && <div className="skeleton" style={{ marginBottom: 16 }} />}

          {page === 'Aether Copilot' && (
            <CopilotPromptSection
              user={user}
              services={services}
              notifications={realtime.notifications}
              onNavigate={(target) => setPage(target)}
            />
          )}

          {page === 'Compliance (PII)' && <CompliancePage compliance={compliance} />}

          {page === 'Dashboard' && (
            <>
              <div className="metricgrid">
                {kpis.map(([title, val, sub, delta, Icon, grad]) => (
                  <div className="metric card" key={title}>
                    <div className="metric-top">
                      <span>{title}</span>
                      <div className="metric-icon" style={{ background: grad }}><Icon size={18} /></div>
                    </div>
                    <strong>{val}</strong>
                    <div className="metric-bottom">
                      <span>{sub}</span>
                      <span className={delta.cls}>{delta.text}</span>
                    </div>
                  </div>
                ))}
              </div>

              <div className="grid-main">
                <section className="card chartcard">
                  <div className="sectionhead">
                    <div><h3>AI Request & Error Analytics</h3><p>Live traffic over selected time window</p></div>
                  </div>
                  <div className="chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={chart}>
                        <defs>
                          <linearGradient id="fillReqLight" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0%" stopColor="#7957E8" stopOpacity={0.28} />
                            <stop offset="100%" stopColor="#16BDE0" stopOpacity={0.02} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid stroke="#e8ecf4" vertical={false} />
                        <XAxis dataKey="time" tick={{ fill: '#64748b', fontSize: 12 }} axisLine={false} tickLine={false} />
                        <YAxis tick={{ fill: '#64748b', fontSize: 12 }} axisLine={false} tickLine={false} />
                        <Tooltip contentStyle={{ background: '#ffffff', border: '1px solid #e8ecf4', borderRadius: 12, color: '#172033' }} />
                        <Area type="monotone" dataKey="requests" stroke="#7957E8" strokeWidth={2.5} fill="url(#fillReqLight)" />
                        <Area type="monotone" dataKey="errors" stroke="#ef4444" strokeWidth={2} fill="none" />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </section>

                <section className="card healthcard">
                  <div className="sectionhead">
                    <div><h3>System & Validation Health</h3><p>Live infrastructure & quality posture</p></div>
                    <span className={`status-pill ${overview.error_rate >= 5 ? 'degraded' : ''}`}>
                      {overview.error_rate >= 5 ? 'Degraded' : 'Healthy'}
                    </span>
                  </div>
                  <div className="healthscore">
                    <div className="ring">
                      <div><b>{overview.requests ? Math.max(0, Math.round(100 - (overview.error_rate || 0))) : 100}</b><small>SCORE</small></div>
                    </div>
                    <div>
                      <b>{services.length} monitored services</b>
                      <small style={{ color: '#64748b' }}>{openIncidentsCount} open incidents · {evals.length} eval runs</small>
                    </div>
                  </div>
                  <div className="healthrow"><span>Database</span><b>{adminHealth.database || 'checking'}</b></div>
                  <div className="healthrow"><span>Ingestion Queue</span><b>{adminHealth.redis || 'sync'} ({adminHealth.queue_depth ?? 0})</b></div>
                  <div className="healthrow"><span>Budget Utilization</span><b>{budget.percent_used ?? 0}%</b></div>
                  <div className="healthrow"><span>Active Alerts Firing</span><b>{firingCount}</b></div>
                </section>
              </div>

              <div className="grid-main">
                <section className="card tablecard">
                  <div className="sectionhead">
                    <div><h3>Recent Traces</h3><p>Latest model and agent executions</p></div>
                    <button className="btn secondary small" onClick={() => setPage('Traces')}>View all <ArrowUpRight size={14} /></button>
                  </div>
                  <TraceTable rows={events.slice(0, 6)} onSelect={openTrace} />
                </section>

                <section className="card modelcard">
                  <div className="sectionhead">
                    <div><h3>Model Usage & Spend</h3><p>Requests by model</p></div>
                    <Layers3 size={18} color="#7957E8" />
                  </div>
                  {(breakdown.models || []).slice(0, 5).map((m) => (
                    <div key={m.name} style={{ marginTop: 14 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 15 }}>
                        <b>{m.name}</b>
                        <span>{num(m.requests)} · {money(m.cost)}</span>
                      </div>
                      <div className="progress">
                        <i style={{ width: Math.max(8, (m.requests / Math.max(1, ...breakdown.models.map((x) => x.requests))) * 100) + '%' }} />
                      </div>
                    </div>
                  ))}
                </section>
              </div>
            </>
          )}

          {isTraces && (
            <section className="card tablecard">
              <div className="sectionhead">
                <div><h3>{page} Explorer</h3><p>Search, filter, inspect span timelines, and export CSV/JSON</p></div>
                <button
                  className="btn secondary small"
                  onClick={() => {
                    const csv = [
                      'timestamp,trace_id,service,model,status,latency_ms,input_tokens,output_tokens,cost_usd',
                      ...filtered.map((e) => [e.timestamp, e.trace_id || e.id, e.service, e.model, e.status, e.latency_ms, e.input_tokens, e.output_tokens, e.cost_usd].join(',')),
                    ].join('\n');
                    const a = document.createElement('a');
                    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
                    a.download = 'aetherops-traces.csv';
                    a.click();
                  }}
                >
                  <Download size={14} /> Export CSV
                </button>
              </div>
              <div className="filters">
                <div className="search">
                  <Search size={15} color="#64748b" />
                  <input placeholder="Search service, model, trace ID..." value={query} onChange={(e) => setQuery(e.target.value)} />
                </div>
                <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                  <option value="all">All statuses</option>
                  <option value="ok">Successful</option>
                  <option value="error">Errors</option>
                </select>
                <span style={{ fontSize: 13, color: '#64748b' }}>{filtered.length} events</span>
              </div>
              <TraceTable rows={filtered} onSelect={openTrace} />
            </section>
          )}

          {(page === 'Cost Analytics' || page === 'Models' || page === 'Providers') && (
            <div className="grid-2">
              <section className="card tablecard">
                <div className="sectionhead">
                  <div><h3>Model Performance & Latency</h3><p>P50 / P95 / P99 from actual telemetry</p></div>
                </div>
                <div className="tablewrap">
                  <table>
                    <thead><tr><th>MODEL</th><th>REQUESTS</th><th>ERR %</th><th>P50 / P95 / P99</th><th>COST</th></tr></thead>
                    <tbody>
                      {modelAnalytics.map((m) => (
                        <tr key={`${m.provider}-${m.model}`}>
                          <td><b>{m.model}</b><small>{m.provider}</small></td>
                          <td>{num(m.requests)}</td>
                          <td>{m.error_rate}%</td>
                          <td>{m.p50_latency_ms} / {m.p95_latency_ms} / {m.p99_latency_ms} ms</td>
                          <td>{money(m.cost_usd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="card tablecard">
                <div className="sectionhead">
                  <div><h3>Cost & Budget Governance</h3><p>Projected monthly: {money(costSummary.projected_monthly_usd)}</p></div>
                  <span className={`status-pill ${budget.alert_triggered ? 'firing' : ''}`}>
                    {budget.percent_used || 0}% used
                  </span>
                </div>
                <div className="chart" style={{ height: 190 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={costSummary.daily || []}>
                      <CartesianGrid stroke="#e8ecf4" vertical={false} />
                      <XAxis dataKey="date" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ background: '#ffffff', border: '1px solid #e8ecf4', borderRadius: 10 }} />
                      <Bar dataKey="cost_usd" fill="#397BEE" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <form
                  className="filters"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      await apiRequest('/api/v1/costs/budget', {
                        method: 'PUT',
                        body: JSON.stringify({ monthly_limit_usd: Number(budgetInput), alert_threshold_pct: 80 }),
                      });
                      refresh();
                      notify('Budget updated');
                    } catch (err) {
                      notify(err.message);
                    }
                  }}
                >
                  <input className="select-pill" type="number" step="0.01" value={budgetInput} onChange={(e) => setBudgetInput(e.target.value)} />
                  <button className="btn primary small" type="submit">Update monthly limit ($)</button>
                </form>
              </section>
            </div>
          )}

          {isIntelligence && (
            <div className="grid-main">
              <section className="card tablecard">
                <div className="sectionhead">
                  <div><h3>{page === 'Anomalies' ? 'Live Anomaly Detection' : 'AI Operations Analyst'}</h3><p>Confirmed telemetry evidence separated from hypotheses</p></div>
                  <button className="btn primary small" onClick={runAI}><RefreshCw size={14} /> Run analysis</button>
                </div>
                {page === 'Anomalies' && (
                  <div style={{ marginTop: 14 }}>
                    {(anomaliesData.anomalies || []).length === 0 ? (
                      <p style={{ color: '#64748b' }}>No active anomalies detected in the current window.</p>
                    ) : (
                      anomaliesData.anomalies.map((a, idx) => (
                        <div key={idx} className="alertrow">
                          <div style={{ flex: 1 }}><b>{a.detail}</b><small style={{ color: '#64748b' }}>{a.type} · {a.metric}={a.value}</small></div>
                          <span className={`status-pill ${a.severity}`}>{a.severity}</span>
                        </div>
                      ))
                    )}
                  </div>
                )}
                {insightData && (
                  <div style={{ marginTop: 16 }}>
                    <div className="actions" style={{ marginBottom: 12 }}>
                      <span className="status-pill">Source: {insightData.source}</span>
                      <span className={`status-pill ${insightData.severity}`}>{insightData.severity}</span>
                    </div>
                    <div className="codebox" style={{ background: '#f8faff', border: '1px solid #e8ecf4', borderRadius: 12, padding: 16 }}>
                      <MarkdownView content={insightData.insight} />
                    </div>
                  </div>
                )}
              </section>

              <section className="card tablecard">
                <h3>Analysis History ({insightHistory.length})</h3>
                {insightHistory.map((h) => (
                  <div key={h.id} className="healthrow" style={{ cursor: 'pointer' }} onClick={() => setInsightData(h)}>
                    <div>
                      <b>{h.severity.toUpperCase()} · {h.source}</b>
                      <small style={{ display: 'block', color: '#64748b' }}>{new Date(h.created_at).toLocaleString()}</small>
                    </div>
                    <ChevronRight size={15} />
                  </div>
                ))}
              </section>
            </div>
          )}

          {isTestingOrEval && (
            <div className="grid-2">
              <section className="card tablecard">
                <h3>{page} — Datasets & Test Cases</h3>
                <form
                  className="filters"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      const ds = await apiRequest('/api/v1/evaluations/datasets', {
                        method: 'POST',
                        body: JSON.stringify({ name: dsName }),
                      });
                      setDsName('');
                      setSelectedDs(ds.id);
                      refresh();
                      notify('Dataset created');
                    } catch (err) {
                      notify(err.message);
                    }
                  }}
                >
                  <input className="select-pill" placeholder="Dataset name" value={dsName} onChange={(e) => setDsName(e.target.value)} required />
                  <button className="btn primary small" type="submit"><Plus size={14} /> New dataset</button>
                </form>

                {datasets.length > 0 && (
                  <form
                    style={{ marginTop: 16 }}
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        await apiRequest(`/api/v1/evaluations/datasets/${selectedDs}/cases`, {
                          method: 'POST',
                          body: JSON.stringify({ input_prompt: casePrompt, expected_output: caseExpected }),
                        });
                        setCasePrompt('');
                        setCaseExpected('');
                        notify('Test case added');
                      } catch (err) {
                        notify(err.message);
                      }
                    }}
                  >
                    <div className="field">
                      <label>Target dataset</label>
                      <select value={selectedDs} onChange={(e) => setSelectedDs(e.target.value)}>
                        {datasets.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                      </select>
                    </div>
                    <div className="field">
                      <label>Test prompt</label>
                      <input value={casePrompt} onChange={(e) => setCasePrompt(e.target.value)} required placeholder="How do I reset my password?" />
                    </div>
                    <div className="field">
                      <label>Expected output</label>
                      <input value={caseExpected} onChange={(e) => setCaseExpected(e.target.value)} required placeholder="Use the forgot password link." />
                    </div>
                    <div className="actions">
                      <button className="btn secondary small" type="submit"><Plus size={14} /> Add test case</button>
                      <button
                        className="btn primary small"
                        type="button"
                        onClick={async () => {
                          const st = await apiRequest('/api/v1/evaluations/suites', {
                            method: 'POST',
                            body: JSON.stringify({ dataset_id: selectedDs, name: `${page} ${new Date().toLocaleTimeString()}`, model: 'gpt-4o-mini' }),
                          });
                          await apiRequest(`/api/v1/evaluations/suites/${st.id}/run`, { method: 'POST', body: '{}' });
                          refresh();
                          notify('Evaluation executed');
                        }}
                      >
                        <Play size={14} /> Run suite
                      </button>
                    </div>
                  </form>
                )}
              </section>

              <section className="card tablecard">
                <h3>Validation & Evaluation Results ({evals.length})</h3>
                <div className="evalgrid">
                  {evals.map((e) => (
                    <div className="evalcard" key={e.id}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                        <b>{e.suite}</b>
                        <span className="status-pill">{e.model}</span>
                      </div>
                      <div className="evalscores">
                        {[['Quality', e.quality], ['Grounded', e.groundedness], ['Safety', e.safety]].map(([n, v]) => (
                          <div key={n}>
                            <small style={{ color: '#64748b', fontSize: 12 }}>{n}</small>
                            <strong style={{ display: 'block', fontSize: 18 }}>{Number(v).toFixed(1)}</strong>
                            <div className="progress"><i style={{ width: `${v}%` }} /></div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}

          {isAlertsIncidents && (
            <div className="grid-2">
              <section className="card tablecard">
                <div className="sectionhead">
                  <div><h3>Alert Rules</h3><p>Threshold & intelligent detection rules</p></div>
                  <div className="actions">
                    <button
                      className="btn secondary small"
                      onClick={async () => {
                        const r = await apiRequest('/api/v1/alerts/detect', { method: 'POST' });
                        refresh();
                        realtime.loadNotifications();
                        notify(`Detection scan: ${r.detected} new alert(s)`);
                      }}
                    >
                      Run detection
                    </button>
                    <button
                      className="btn primary small"
                      onClick={async () => {
                        await apiRequest('/api/v1/alerts/test', { method: 'POST', body: JSON.stringify({ severity: 'critical' }) });
                        notify('Test alert triggered');
                      }}
                    >
                      Test alert
                    </button>
                  </div>
                </div>

                <form
                  className="filters"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      await apiRequest('/api/v1/alerts', {
                        method: 'POST',
                        body: JSON.stringify({
                          name: newRuleName,
                          metric: newRuleMetric,
                          condition: 'gt',
                          threshold: Number(newRuleThreshold),
                          severity: newRuleSeverity,
                        }),
                      });
                      setNewRuleName('');
                      refresh();
                      notify('Alert rule created');
                    } catch (err) {
                      notify(err.message);
                    }
                  }}
                >
                  <input className="select-pill" placeholder="Rule name" value={newRuleName} onChange={(e) => setNewRuleName(e.target.value)} required />
                  <select value={newRuleMetric} onChange={(e) => setNewRuleMetric(e.target.value)}>
                    <option value="error_rate">error_rate</option>
                    <option value="p95_latency_ms">p95_latency_ms</option>
                    <option value="p99_latency_ms">p99_latency_ms</option>
                    <option value="spend_usd">spend_usd</option>
                    <option value="tokens">tokens</option>
                  </select>
                  <select value={newRuleSeverity} onChange={(e) => setNewRuleSeverity(e.target.value)}>
                    <option value="critical">critical</option>
                    <option value="high">high</option>
                    <option value="medium">medium</option>
                    <option value="low">low</option>
                  </select>
                  <input className="select-pill" style={{ width: 90 }} type="number" value={newRuleThreshold} onChange={(e) => setNewRuleThreshold(e.target.value)} />
                  <button className="btn secondary small" type="submit"><Plus size={14} /> Add rule</button>
                </form>

                {alerts.map((a) => (
                  <div className="alertrow" key={a.id || a.name}>
                    <div style={{ flex: 1 }}>
                      <b>{a.name}</b>
                      <small style={{ display: 'block', color: '#64748b' }}>{a.metric} &gt; {a.threshold} (current: {Number(a.value).toFixed(2)}) · {a.severity}</small>
                    </div>
                    <span className={`status-pill ${a.status}`}>{a.status}</span>
                    {a.id && (
                      <button
                        className="btn danger small"
                        aria-label={`Delete alert rule ${a.name}`}
                        onClick={async () => {
                          await apiRequest(`/api/v1/alerts/${a.id}`, { method: 'DELETE' });
                          refresh();
                        }}
                      >
                        <Trash2 size={13} />
                      </button>
                    )}
                  </div>
                ))}
              </section>

              <section className="card tablecard">
                <div className="sectionhead">
                  <div><h3>Incidents ({incidents.length})</h3><p>Click any incident for AI explanation & audit trail</p></div>
                </div>
                {incidents.length === 0 ? (
                  <p style={{ color: '#64748b', marginTop: 14 }}>No incidents recorded.</p>
                ) : (
                  incidents.map((inc) => (
                    <div className="alertrow" key={inc.id} style={{ cursor: 'pointer' }} onClick={() => setSelectedIncident(inc)}>
                      <div style={{ flex: 1 }}>
                        <b>{inc.title}</b>
                        <small style={{ display: 'block', color: '#64748b' }}>
                          {inc.severity} · {inc.status} {inc.assigned_to ? `· ${inc.assigned_to}` : ''} · {new Date(inc.triggered_at).toLocaleString()}
                        </small>
                      </div>
                      <div className="actions" onClick={(e) => e.stopPropagation()}>
                        {inc.status === 'open' && (
                          <button className="btn secondary small" onClick={async () => { await apiRequest(`/api/v1/incidents/${inc.id}/acknowledge`, { method: 'POST', body: '{}' }); refresh(); realtime.loadNotifications(); }}>
                            Ack
                          </button>
                        )}
                        {inc.status !== 'resolved' ? (
                          <button className="btn primary small" onClick={async () => { await apiRequest(`/api/v1/incidents/${inc.id}/resolve`, { method: 'POST', body: '{}' }); refresh(); realtime.loadNotifications(); }}>
                            Resolve
                          </button>
                        ) : (
                          <button className="btn secondary small" onClick={async () => { await apiRequest(`/api/v1/incidents/${inc.id}/reopen`, { method: 'POST', body: '{}' }); refresh(); realtime.loadNotifications(); }}>
                            Reopen
                          </button>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </section>
            </div>
          )}

          {(page === 'Applications' || page === 'AI Agents') && (
            <section className="card tablecard">
              <div className="sectionhead">
                <div><h3>{page} Inventory</h3><p>Real health derived from telemetry</p></div>
                <select className="select-pill" value={envFilter} onChange={(e) => setEnvFilter(e.target.value)}>
                  <option value="">All environments</option>
                  <option value="production">production</option>
                  <option value="staging">staging</option>
                  <option value="development">development</option>
                </select>
              </div>
              <div className="servicegrid">
                {services.map((s) => (
                  <div className="servicebox" key={`${s.service}-${s.environment}`}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <b style={{ fontSize: 16 }}>{s.service}</b>
                      <span className={`status-pill ${s.status}`}>{s.status}</span>
                    </div>
                    <small style={{ color: '#64748b' }}>{s.environment} · {s.models.join(', ')}</small>
                    <div className="detailgrid" style={{ gridTemplateColumns: 'repeat(3,1fr)', marginTop: 12, marginBottom: 0 }}>
                      <div><small>Requests</small><b>{num(s.requests)}</b></div>
                      <div><small>Error %</small><b>{s.error_rate}%</b></div>
                      <div><small>P95</small><b>{s.p95_latency_ms} ms</b></div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {isIntegrations && <IntegrationsPage workspaceId={workspaceId} notify={notify} />}
          {isSettings && (
            <>
              <SettingsPage user={user} orgId={orgId} workspaceId={workspaceId} onRefreshUser={loadUser} notify={notify} />
              <div style={{ marginTop: 16 }}>
                <AdminPage adminHealth={adminHealth} onRefresh={refresh} notify={notify} />
              </div>
            </>
          )}
          {isQeApps && <ApplicationRegistryPage notify={notify} />}
          {isQeTests && <TestManagementPage notify={notify} subTab={page} />}
          {isQeBugs && <BugTrackingRcaPage notify={notify} />}
          {isQePerfSec && <PerfSecurityReleasePage notify={notify} />}
          {isAppMonitoring && <AppMonitoringPage notify={notify} />}

          <footer>
            <span>© 2026 AetherOps Enterprise AI Observability</span>
            <span>API v1.3 · Database: {adminHealth.database || 'checking'} · Queue: {adminHealth.redis || 'sync'}</span>
          </footer>
        </div>
      </main>

      {selected && (
        <div className="modalback" onClick={() => setSelected(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="sectionhead">
              <div><span className="eyebrow">TRACE TIMELINE</span><h2>{selected.name}</h2></div>
              <button className="iconbtn" onClick={() => setSelected(null)} aria-label="Close trace modal"><X size={17} /></button>
            </div>
            <div className="detailgrid">
              {[
                ['Service', selected.service],
                ['Model', selected.model],
                ['Status', selected.status],
                ['Latency', selected.latency_ms + ' ms'],
                ['Input tokens', selected.input_tokens],
                ['Output tokens', selected.output_tokens],
                ['Cost', money(selected.cost_usd)],
                ['Environment', selected.environment],
              ].map(([k, v]) => (
                <div key={k}><small>{k}</small><b>{v}</b></div>
              ))}
            </div>
            {traceTimeline && traceTimeline.spans?.length > 1 && (
              <>
                <h4>Execution Spans ({traceTimeline.span_count})</h4>
                {traceTimeline.spans.map((sp) => (
                  <div key={sp.id} className="healthrow">
                    <span>{sp.kind}: {sp.name} ({sp.model})</span>
                    <b>{sp.latency_ms} ms</b>
                  </div>
                ))}
              </>
            )}
            <h4>Prompt</h4>
            <pre className="codebox">{selected.prompt || 'No prompt captured'}</pre>
            <h4>Completion / Response</h4>
            <pre className="codebox">{selected.completion || 'No completion captured'}</pre>
            <h4>Metadata</h4>
            <pre className="codebox">{JSON.stringify(selected.metadata, null, 2)}</pre>
          </div>
        </div>
      )}

      {selectedIncident && (
        <div className="modalback" onClick={() => setSelectedIncident(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="sectionhead">
              <div><span className="eyebrow">INCIDENT INVESTIGATION</span><h2>{selectedIncident.title}</h2></div>
              <button className="iconbtn" onClick={() => setSelectedIncident(null)} aria-label="Close incident modal"><X size={17} /></button>
            </div>
            <div className="actions" style={{ margin: '12px 0' }}>
              <button
                className="btn primary small"
                onClick={async () => {
                  const exp = await apiRequest(`/api/v1/incidents/${selectedIncident.id}/explain`, { method: 'POST' });
                  setSelectedIncident({ ...selectedIncident, ai_explanation: exp });
                  refresh();
                }}
              >
                <Sparkles size={14} /> AI Explain Alert
              </button>
              <button
                className="btn secondary small"
                onClick={async () => {
                  const upd = await apiRequest(`/api/v1/incidents/${selectedIncident.id}/investigate`, { method: 'POST', body: '{}' });
                  setSelectedIncident(upd);
                  refresh();
                }}
              >
                Mark Investigating
              </button>
            </div>
            {selectedIncident.ai_explanation && (
              <pre className="codebox">{JSON.stringify(selectedIncident.ai_explanation, null, 2)}</pre>
            )}
            <h4>Comments ({(selectedIncident.comments || []).length})</h4>
            <form
              className="filters"
              onSubmit={async (e) => {
                e.preventDefault();
                const upd = await apiRequest(`/api/v1/incidents/${selectedIncident.id}/comments`, {
                  method: 'POST',
                  body: JSON.stringify({ text: incidentComment }),
                });
                setIncidentComment('');
                setSelectedIncident(upd);
                refresh();
              }}
            >
              <input className="select-pill" style={{ flex: 1 }} placeholder="Add investigation comment..." value={incidentComment} onChange={(e) => setIncidentComment(e.target.value)} required />
              <button className="btn secondary small" type="submit">Post</button>
            </form>
            {(selectedIncident.comments || []).map((c, idx) => (
              <div key={idx} className="healthrow"><span>{c.text}</span><small>{c.author}</small></div>
            ))}
            <h4>Audit History</h4>
            {(selectedIncident.audit_history || []).map((a, idx) => (
              <div key={idx} className="healthrow"><span>{a.action} ({a.actor})</span><small>{new Date(a.timestamp).toLocaleString()}</small></div>
            ))}
          </div>
        </div>
      )}

      {showHelp && (
        <div className="modalback" onClick={() => setShowHelp(false)}>
          <div className="modal" style={{ width: 'min(520px, 100%)' }} onClick={(e) => e.stopPropagation()}>
            <div className="sectionhead">
              <div><span className="eyebrow">QUICKSTART GUIDE</span><h2>Using AetherOps</h2></div>
              <button className="iconbtn" onClick={() => setShowHelp(false)}><X size={17} /></button>
            </div>
            <p style={{ color: '#475569', lineHeight: 1.7 }}>
              1. Register or sign in, then connect your app in <b>Application Registry</b> or send telemetry via <b>API Keys</b>.<br />
              2. Click <b>Sign in</b> to create an organization, workspace, and workspace API key.<br />
              3. Use <b>Integrations</b> to copy Python or JavaScript SDK code for your AI app.<br />
              4. Use the <b>Notification Bell</b> or <b>Alerts → Test alert</b> to test real-time SSE alert pop-ups.
            </p>
          </div>
        </div>
      )}

      <AlertPopupStack
        popups={realtime.popups}
        onAction={realtime.actOnNotification}
        onDismiss={realtime.dismissPopup}
        onInspectTrace={async (tid) => {
          setPage('Traces');
          setQuery(tid);
        }}
      />
      <NotificationDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        notifications={realtime.notifications}
        soundEnabled={realtime.soundEnabled}
        setSoundEnabled={realtime.setSoundEnabled}
        browserPush={realtime.browserPush}
        enableBrowserPush={realtime.enableBrowserPush}
        onAction={realtime.actOnNotification}
        onTriggerTest={async () => {
          await apiRequest('/api/v1/alerts/test', { method: 'POST', body: JSON.stringify({ severity: 'critical' }) });
          notify('Test alert triggered');
        }}
      />
      <FloatingAskAssistant />
      {showAuth && <AuthModal onClose={() => setShowAuth(false)} onSuccess={() => loadUser().then(refresh)} notify={notify} />}
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}

function TraceTable({ rows, onSelect }) {
  return (
    <div className="tablewrap">
      <table>
        <thead>
          <tr><th>OPERATION</th><th>SERVICE / MODEL</th><th>STATUS</th><th>LATENCY</th><th>TOKENS</th><th>COST</th><th></th></tr>
        </thead>
        <tbody>
          {rows.map((e) => (
            <tr key={e.id} onClick={() => onSelect(e)}>
              <td><b>{e.name}</b><small>{new Date(e.timestamp).toLocaleString()}</small></td>
              <td><b>{e.service}</b><small>{e.model}</small></td>
              <td><span className={`trace-status ${e.status === 'ok' ? 'success' : 'failed'}`}>{e.status}</span></td>
              <td>{num(e.latency_ms)} ms</td>
              <td>{num(e.input_tokens + e.output_tokens)}</td>
              <td>{money(e.cost_usd)}</td>
              <td><ChevronRight size={15} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <div style={{ textAlign: 'center', padding: 24, color: '#64748b', fontSize: 14 }}>No events yet. Connect an application or send telemetry via the SDK/API.</div>}
    </div>
  );
}

export default App;
