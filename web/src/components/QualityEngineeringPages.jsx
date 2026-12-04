import React, { useEffect, useState } from 'react';
import {
  Activity, Bug, CheckCircle2, Download, FlaskConical, Globe, Lock,
  Play, Plus, RefreshCw, Rocket, Server, Shield, Sparkles, Trash2
} from 'lucide-react';
import { apiRequest } from '../api';

const API_BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '');

function StatusPill({ value }) {
  const v = String(value || '').toLowerCase();
  const cls =
    v === 'pass' || v === 'healthy' || v === 'completed' || v === 'verified' || v === 'closed' || v === 'approved' || v === 'true'
      ? 'ok'
      : v === 'fail' || v === 'critical' || v === 'failed' || v === 'p0' || v === 'p1' || v === 'rejected'
        ? 'err'
        : 'warn';
  return <span className={`pill ${cls}`}>{String(value)}</span>;
}

export function ApplicationRegistryPage({ notify }) {
  const [apps, setApps] = useState([]);
  const [form, setForm] = useState({
    name: '',
    app_type: 'web',
    base_url: 'http://localhost:8000/health',
    environment: 'staging',
    tech_stack: 'React + FastAPI + PostgreSQL',
    owner: 'qa-team@aetherops.ai',
    description: '',
  });

  async function load() {
    try {
      setApps(await apiRequest('/api/v1/qe/applications'));
    } catch (e) {
      notify(e.message);
    }
  }

  useEffect(() => { load(); }, []);

  async function createApp(e) {
    e.preventDefault();
    try {
      await apiRequest('/api/v1/qe/applications', { method: 'POST', body: JSON.stringify(form) });
      setForm({ ...form, name: '', description: '' });
      notify('Application registered');
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  async function checkHealth(id) {
    try {
      const r = await apiRequest(`/api/v1/qe/applications/${id}/health-check`, { method: 'POST' });
      notify(`Health check: ${r.health_status} (${r.latency_ms} ms)`);
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  async function removeApp(id) {
    try {
      await apiRequest(`/api/v1/qe/applications/${id}`, { method: 'DELETE' });
      notify('Application deleted');
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  return (
    <div className="stack">
      <div className="card">
        <div className="sectionhead">
          <div>
            <span className="eyebrow">QUALITY ENGINEERING • APPLICATION REGISTRY</span>
            <h2>Register Application Under Test</h2>
          </div>
          <Globe size={18} color="#397BEE" />
        </div>
        <form className="grid3" onSubmit={createApp}>
          <div className="field">
            <label>Application Name</label>
            <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Customer Portal Web" />
          </div>
          <div className="field">
            <label>Type</label>
            <select value={form.app_type} onChange={(e) => setForm({ ...form, app_type: e.target.value })}>
              <option value="web">Web Application</option>
              <option value="rest_api">REST API</option>
              <option value="backend">Backend Service</option>
              <option value="microservice">Microservice</option>
              <option value="ai_llm">AI / LLM App</option>
              <option value="rag">RAG Application</option>
              <option value="agentic">Agentic AI App</option>
              <option value="mobile">Mobile API / App</option>
            </select>
          </div>
          <div className="field">
            <label>Environment</label>
            <select value={form.environment} onChange={(e) => setForm({ ...form, environment: e.target.value })}>
              <option value="development">Development</option>
              <option value="staging">Staging</option>
              <option value="production">Production</option>
            </select>
          </div>
          <div className="field">
            <label>Base / Health URL</label>
            <input required value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} />
          </div>
          <div className="field">
            <label>Technology Stack</label>
            <input value={form.tech_stack} onChange={(e) => setForm({ ...form, tech_stack: e.target.value })} />
          </div>
          <div className="field">
            <label>Owner</label>
            <input value={form.owner} onChange={(e) => setForm({ ...form, owner: e.target.value })} />
          </div>
          <div className="actions" style={{ gridColumn: '1 / -1' }}>
            <button className="primary" type="submit"><Plus size={15} /> Register Application</button>
          </div>
        </form>
      </div>

      <div className="card">
        <div className="sectionhead">
          <h3>Connected Applications ({apps.length})</h3>
          <button className="ghost" onClick={load}><RefreshCw size={14} /> Refresh</button>
        </div>
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Type</th>
                <th>Environment</th>
                <th>Target URL</th>
                <th>Health</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {apps.map((a) => (
                <tr key={a.id}>
                  <td><strong>{a.name}</strong><div className="muted">{a.tech_stack || a.owner}</div></td>
                  <td>{a.app_type}</td>
                  <td><span className="pill">{a.environment}</span></td>
                  <td className="mono">{a.base_url}</td>
                  <td><StatusPill value={a.health_status} /></td>
                  <td className="actions">
                    <button className="ghost" onClick={() => checkHealth(a.id)}><Activity size={14} /> Ping</button>
                    <button className="ghost" onClick={() => removeApp(a.id)}><Trash2 size={14} /></button>
                  </td>
                </tr>
              ))}
              {apps.length === 0 && (
                <tr><td colSpan={6} className="muted">No applications registered yet. Register one above to begin testing.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function TestManagementPage({ notify, subTab }) {
  const [suites, setSuites] = useState([]);
  const [cases, setCases] = useState([]);
  const [runs, setRuns] = useState([]);
  const [suiteForm, setSuiteForm] = useState({ name: '', suite_type: 'automated_api', module: 'Authentication', target_url: 'http://localhost:8000' });
  const [caseForm, setCaseForm] = useState({
    suite_id: '',
    module: 'Authentication',
    scenario: '',
    stepsText: '1. Send request\n2. Verify response',
    expected_result: 'HTTP 200 OK',
    automation_type: 'http_check',
    path: '/health',
    expected_status: 200,
  });
  const [probeUrl, setProbeUrl] = useState('http://localhost:5173');
  const [manualRecord, setManualRecord] = useState({});

  async function load() {
    try {
      const [s, c, r] = await Promise.all([
        apiRequest('/api/v1/qe/suites'),
        apiRequest('/api/v1/qe/cases'),
        apiRequest('/api/v1/qe/runs'),
      ]);
      setSuites(s);
      setCases(c);
      setRuns(r);
      if (s.length && !caseForm.suite_id) {
        setCaseForm((prev) => ({ ...prev, suite_id: s[0].id }));
      }
    } catch (e) {
      notify(e.message);
    }
  }

  useEffect(() => { load(); }, []);

  async function createSuite(e) {
    e.preventDefault();
    try {
      const created = await apiRequest('/api/v1/qe/suites', { method: 'POST', body: JSON.stringify(suiteForm) });
      setSuiteForm({ ...suiteForm, name: '' });
      setCaseForm((p) => ({ ...p, suite_id: created.id }));
      notify('Test suite created');
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  async function createCase(e) {
    e.preventDefault();
    if (!caseForm.suite_id) return notify('Create or select a suite first');
    try {
      await apiRequest('/api/v1/qe/cases', {
        method: 'POST',
        body: JSON.stringify({
          suite_id: caseForm.suite_id,
          module: caseForm.module,
          scenario: caseForm.scenario,
          steps: caseForm.stepsText.split('\n').map((s) => s.trim()).filter(Boolean),
          expected_result: caseForm.expected_result,
          automation_type: caseForm.automation_type,
          request_spec: { method: 'GET', path: caseForm.path, expected_status: Number(caseForm.expected_status) || 200 },
        }),
      });
      setCaseForm({ ...caseForm, scenario: '' });
      notify('Test case created');
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  async function executeSuite(id) {
    try {
      const res = await apiRequest(`/api/v1/qe/suites/${id}/execute`, { method: 'POST' });
      notify(`Run ${res.status}: ${res.passed_cases}/${res.total_cases} passed (${res.pass_rate}%)`);
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  async function recordManual(caseId, status) {
    const actual = manualRecord[caseId] || `Tester recorded ${status}`;
    try {
      const res = await apiRequest(`/api/v1/qe/cases/${caseId}/manual-record`, {
        method: 'POST',
        body: JSON.stringify({ status, actual_result: actual, browser: 'Chromium', viewport: '1440x900', create_defect_on_fail: true }),
      });
      notify(res.defect_code ? `Recorded FAIL & created ${res.defect_code}` : `Recorded ${status}`);
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  async function runBrowserProbe(e) {
    e.preventDefault();
    try {
      const r = await apiRequest('/api/v1/qe/browser/probe', {
        method: 'POST',
        body: JSON.stringify({ target_url: probeUrl, environment: 'staging', browser: 'Chromium', viewport: '1440x900' }),
      });
      notify(`Browser probe finished: ${r.status}`);
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  return (
    <div className="stack">
      <div className="grid2">
        <div className="card">
          <div className="sectionhead">
            <div>
              <span className="eyebrow">TEST MANAGEMENT • {subTab.toUpperCase()}</span>
              <h3>Create Test Suite</h3>
            </div>
            <FlaskConical size={18} color="#7957E8" />
          </div>
          <form className="stack" onSubmit={createSuite}>
            <div className="field"><label>Suite Name</label><input required value={suiteForm.name} onChange={(e) => setSuiteForm({ ...suiteForm, name: e.target.value })} placeholder="Core API Smoke Suite" /></div>
            <div className="grid2">
              <div className="field">
                <label>Suite Type</label>
                <select value={suiteForm.suite_type} onChange={(e) => setSuiteForm({ ...suiteForm, suite_type: e.target.value })}>
                  <option value="automated_api">Automated API</option>
                  <option value="manual">Manual QA</option>
                  <option value="automated_ui">Automated UI</option>
                  <option value="regression">Regression</option>
                </select>
              </div>
              <div className="field"><label>Module</label><input value={suiteForm.module} onChange={(e) => setSuiteForm({ ...suiteForm, module: e.target.value })} /></div>
            </div>
            <div className="field"><label>Target URL</label><input value={suiteForm.target_url} onChange={(e) => setSuiteForm({ ...suiteForm, target_url: e.target.value })} /></div>
            <button className="primary" type="submit"><Plus size={15} /> Create Suite</button>
          </form>
        </div>

        <div className="card">
          <div className="sectionhead">
            <div>
              <span className="eyebrow">MANUAL & BROWSER ENGINE</span>
              <h3>Playwright Browser Probe</h3>
            </div>
          </div>
          <form className="stack" onSubmit={runBrowserProbe}>
            <div className="field"><label>Application URL</label><input required value={probeUrl} onChange={(e) => setProbeUrl(e.target.value)} /></div>
            <button className="primary" type="submit"><Play size={15} /> Run Browser Session Probe</button>
          </form>
          <hr style={{ margin: '14px 0', borderColor: '#E8ECF4' }} />
          <h4>Suites ({suites.length})</h4>
          <div className="stack">
            {suites.map((s) => (
              <div key={s.id} className="rowbetween">
                <div><strong>{s.name}</strong> <span className="muted">({s.suite_type})</span></div>
                <button className="ghost" onClick={() => executeSuite(s.id)}><Play size={14} /> Run Suite</button>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card">
        <h3>Add Persistent Test Case</h3>
        <form className="grid3" onSubmit={createCase}>
          <div className="field">
            <label>Suite</label>
            <select value={caseForm.suite_id} onChange={(e) => setCaseForm({ ...caseForm, suite_id: e.target.value })}>
              <option value="">Select suite...</option>
              {suites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>
          <div className="field"><label>Module</label><input value={caseForm.module} onChange={(e) => setCaseForm({ ...caseForm, module: e.target.value })} /></div>
          <div className="field"><label>Scenario</label><input required value={caseForm.scenario} onChange={(e) => setCaseForm({ ...caseForm, scenario: e.target.value })} placeholder="Health endpoint returns 200" /></div>
          <div className="field"><label>Expected Result</label><input required value={caseForm.expected_result} onChange={(e) => setCaseForm({ ...caseForm, expected_result: e.target.value })} /></div>
          <div className="field"><label>HTTP Path (Automated)</label><input value={caseForm.path} onChange={(e) => setCaseForm({ ...caseForm, path: e.target.value })} /></div>
          <div className="field"><label>Expected Status</label><input type="number" value={caseForm.expected_status} onChange={(e) => setCaseForm({ ...caseForm, expected_status: e.target.value })} /></div>
          <div className="actions" style={{ gridColumn: '1 / -1' }}>
            <button className="primary" type="submit"><Plus size={15} /> Add Test Case</button>
          </div>
        </form>
      </div>

      <div className="card">
        <h3>Test Cases ({cases.length}) — Manual & Automated Execution</h3>
        <div className="tablewrap">
          <table>
            <thead>
              <tr><th>Code</th><th>Module & Scenario</th><th>Expected</th><th>Actual</th><th>Status</th><th>Manual QA Record</th></tr>
            </thead>
            <tbody>
              {cases.map((c) => (
                <tr key={c.id}>
                  <td className="mono">{c.code}</td>
                  <td><strong>{c.scenario}</strong><div className="muted">{c.module}</div></td>
                  <td>{c.expected_result}</td>
                  <td>{c.actual_result || '—'}</td>
                  <td><StatusPill value={c.status} /></td>
                  <td>
                    <div className="actions">
                      <input
                        style={{ width: 150 }}
                        placeholder="Observed result..."
                        value={manualRecord[c.id] || ''}
                        onChange={(e) => setManualRecord({ ...manualRecord, [c.id]: e.target.value })}
                      />
                      <button className="ghost" onClick={() => recordManual(c.id, 'PASS')}>Pass</button>
                      <button className="ghost" onClick={() => recordManual(c.id, 'FAIL')}>Fail</button>
                      <button className="ghost" onClick={() => recordManual(c.id, 'BLOCKED')}>Blocked</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h3>Execution History ({runs.length})</h3>
        <div className="tablewrap">
          <table>
            <thead><tr><th>Type</th><th>Status</th><th>Passed / Total</th><th>Pass Rate</th><th>Duration</th><th>Logs</th></tr></thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <td>{r.run_type}</td>
                  <td><StatusPill value={r.status} /></td>
                  <td>{r.passed_cases} / {r.total_cases}</td>
                  <td>{r.pass_rate}%</td>
                  <td>{r.duration_ms} ms</td>
                  <td className="mono" style={{ maxWidth: 360, whiteSpace: 'pre-wrap' }}>{r.execution_logs || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function BugTrackingRcaPage({ notify }) {
  const [defects, setDefects] = useState([]);
  const [proposals, setProposals] = useState([]);
  const [form, setForm] = useState({ title: '', module: 'API', severity: 'P1', environment: 'staging', error_message: '' });

  async function load() {
    try {
      const [d, p] = await Promise.all([apiRequest('/api/v1/qe/defects'), apiRequest('/api/v1/qe/fix-proposals')]);
      setDefects(d);
      setProposals(p);
    } catch (e) {
      notify(e.message);
    }
  }

  useEffect(() => { load(); }, []);

  async function createDefect(e) {
    e.preventDefault();
    try {
      await apiRequest('/api/v1/qe/defects', { method: 'POST', body: JSON.stringify(form) });
      setForm({ ...form, title: '', error_message: '' });
      notify('Defect recorded');
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  async function updateStatus(id, status) {
    try {
      await apiRequest(`/api/v1/qe/defects/${id}`, { method: 'PATCH', body: JSON.stringify({ status }) });
      notify(`Defect moved to ${status}`);
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  async function runRca(id) {
    try {
      await apiRequest(`/api/v1/qe/defects/${id}/analyze-rca`, { method: 'POST' });
      notify('AI Root-Cause Analysis completed');
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  async function proposeFix(id) {
    try {
      const p = await apiRequest(`/api/v1/qe/defects/${id}/fix-proposal`, { method: 'POST' });
      notify(`Fix proposal created on branch ${p.branch_name} (pending approval)`);
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  async function decideProposal(id, decision) {
    try {
      await apiRequest(`/api/v1/qe/fix-proposals/${id}/decision`, { method: 'POST', body: JSON.stringify({ decision }) });
      notify(`Proposal ${decision}`);
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  return (
    <div className="stack">
      <div className="card">
        <div className="sectionhead">
          <div>
            <span className="eyebrow">DEFECT MANAGEMENT & AI ROOT-CAUSE ANALYSIS</span>
            <h2>Report Defect</h2>
          </div>
          <Bug size={18} color="#EA70B5" />
        </div>
        <form className="grid3" onSubmit={createDefect}>
          <div className="field"><label>Title</label><input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="500 error on checkout submit" /></div>
          <div className="field"><label>Module</label><input value={form.module} onChange={(e) => setForm({ ...form, module: e.target.value })} /></div>
          <div className="field">
            <label>Severity</label>
            <select value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>
              <option value="P0">P0 - Critical</option>
              <option value="P1">P1 - High</option>
              <option value="P2">P2 - Medium</option>
              <option value="P3">P3 - Low</option>
            </select>
          </div>
          <div className="field" style={{ gridColumn: '1 / -1' }}><label>Error Evidence / Message</label><input value={form.error_message} onChange={(e) => setForm({ ...form, error_message: e.target.value })} placeholder="Traceback or HTTP response error..." /></div>
          <button className="primary" type="submit"><Plus size={15} /> Create Bug Record</button>
        </form>
      </div>

      <div className="card">
        <h3>Defects ({defects.length})</h3>
        <div className="stack">
          {defects.map((d) => (
            <div key={d.id} className="card" style={{ background: '#F8FAFF' }}>
              <div className="rowbetween">
                <div>
                  <span className="mono">{d.code}</span> <strong>{d.title}</strong>{' '}
                  <StatusPill value={d.severity} /> <StatusPill value={d.status} />
                </div>
                <div className="actions">
                  <select value={d.status} onChange={(e) => updateStatus(d.id, e.target.value)}>
                    {['New', 'Triaged', 'Assigned', 'In Progress', 'Fixed', 'Retesting', 'Verified', 'Closed', 'Reopened'].map((st) => (
                      <option key={st} value={st}>{st}</option>
                    ))}
                  </select>
                  <button className="ghost" onClick={() => runRca(d.id)}><Sparkles size={14} /> AI RCA</button>
                  <button className="ghost" onClick={() => proposeFix(d.id)}>Propose Fix</button>
                </div>
              </div>
              {d.error_message && <p className="muted mono" style={{ marginTop: 6 }}>{d.error_message}</p>}
              {d.root_cause_analysis?.suspected_root_cause_hypothesis && (
                <div style={{ marginTop: 8, padding: 10, background: '#fff', borderRadius: 8, border: '1px solid #E8ECF4' }}>
                  <strong>RCA ({d.root_cause_analysis.source}):</strong> {d.root_cause_analysis.suspected_root_cause_hypothesis}
                  <div className="muted" style={{ marginTop: 4 }}>Facts: {(d.root_cause_analysis.confirmed_facts || []).join(' • ')}</div>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <h3>Approval-Gated AI Fix Proposals ({proposals.length})</h3>
        <div className="stack">
          {proposals.map((p) => (
            <div key={p.id} className="rowbetween">
              <div>
                <span className="mono">{p.branch_name}</span> • <strong>{p.target_file}</strong> <StatusPill value={p.status} />
                <div className="muted">{p.summary}</div>
              </div>
              <div className="actions">
                <button className="ghost" onClick={() => decideProposal(p.id, 'approved')}>Approve</button>
                <button className="ghost" onClick={() => decideProposal(p.id, 'verified')}>Mark Verified</button>
                <button className="ghost" onClick={() => decideProposal(p.id, 'rejected')}>Reject</button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function PerfSecurityReleasePage({ notify }) {
  const [perfRuns, setPerfRuns] = useState([]);
  const [secScans, setSecScans] = useState([]);
  const [releases, setReleases] = useState([]);
  const [report, setReport] = useState(null);
  const [targetUrl, setTargetUrl] = useState(`${API_BASE}/health`);
  const [relVersion, setRelVersion] = useState('v1.4.0-rc1');

  async function load() {
    try {
      const [p, s, r, rep] = await Promise.all([
        apiRequest('/api/v1/qe/performance'),
        apiRequest('/api/v1/qe/security'),
        apiRequest('/api/v1/qe/releases'),
        apiRequest('/api/v1/qe/reports/summary'),
      ]);
      setPerfRuns(p);
      setSecScans(s);
      setReleases(r);
      setReport(rep);
    } catch (e) {
      notify(e.message);
    }
  }

  useEffect(() => { load(); }, []);

  async function runPerf() {
    try {
      const r = await apiRequest('/api/v1/qe/performance/run', {
        method: 'POST',
        body: JSON.stringify({ target_url: targetUrl, test_type: 'load', environment: 'staging', virtual_users: 5, duration_seconds: 3 }),
      });
      notify(`Load test: ${r.rps} req/s, P95 ${r.p95_ms} ms`);
      load();
    } catch (e) {
      notify(e.message);
    }
  }

  async function runSecurity() {
    try {
      const r = await apiRequest('/api/v1/qe/security/scan', {
        method: 'POST',
        body: JSON.stringify({ target_url: targetUrl, environment: 'staging' }),
      });
      notify(`Security scan found ${r.total_findings} issue(s)`);
      load();
    } catch (e) {
      notify(e.message);
    }
  }

  async function createRelease(e) {
    e.preventDefault();
    try {
      const r = await apiRequest('/api/v1/qe/releases', {
        method: 'POST',
        body: JSON.stringify({ version: relVersion, stage: 'Staging Verification', min_pass_rate: 80 }),
      });
      notify(`Release ${r.version}: gate_ready=${r.gate_ready}`);
      load();
    } catch (e) {
      notify(e.message);
    }
  }

  return (
    <div className="stack">
      <div className="card">
        <div className="sectionhead">
          <div>
            <span className="eyebrow">PERFORMANCE, SECURITY & RELEASE GATES</span>
            <h2>Authorized Target Runner</h2>
          </div>
          <a className="ghost" href={`${API_BASE}/api/v1/qe/reports/export.csv`} target="_blank" rel="noreferrer">
            <Download size={14} /> Export Defects CSV
          </a>
        </div>
        <div className="grid2">
          <div className="field"><label>Authorized Staging/Dev URL</label><input value={targetUrl} onChange={(e) => setTargetUrl(e.target.value)} /></div>
          <div className="actions" style={{ alignItems: 'flex-end' }}>
            <button className="primary" onClick={runPerf}><Activity size={15} /> Run Load Test (5 VUs)</button>
            <button className="primary" onClick={runSecurity}><Shield size={15} /> Run Security Scan</button>
          </div>
        </div>
      </div>

      {report && (
        <div className="grid3">
          <div className="card"><div className="muted">Test Pass Rate</div><h2>{report.test_execution.pass_percentage}%</h2><div className="muted">{report.test_execution.passed}/{report.test_execution.total_cases} passed</div></div>
          <div className="card"><div className="muted">Open Defects</div><h2>{report.defects.open}</h2><div className="muted">P0: {report.defects.critical_p0} • P1: {report.defects.high_p1}</div></div>
          <div className="card"><div className="muted">Latest Throughput</div><h2>{report.latest_performance.rps} rps</h2><div className="muted">P95: {report.latest_performance.p95_ms} ms</div></div>
        </div>
      )}

      <div className="grid2">
        <div className="card">
          <h3>Performance Runs ({perfRuns.length})</h3>
          {perfRuns.map((r) => (
            <div key={r.id} className="rowbetween" style={{ padding: '6px 0' }}>
              <span>{r.test_type} ({r.virtual_users} VUs)</span>
              <strong>{r.rps} rps • P95 {r.p95_ms} ms • Fail {r.failed_requests}</strong>
            </div>
          ))}
        </div>
        <div className="card">
          <h3>Security Scans ({secScans.length})</h3>
          {secScans.map((s) => (
            <div key={s.id} style={{ padding: '6px 0' }}>
              <div className="rowbetween"><strong>{s.target_url}</strong><span>Findings: {s.total_findings}</span></div>
              {(s.findings || []).map((f) => <div key={f.id} className="muted">[{f.severity}] {f.title}</div>)}
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <h3>Release Readiness Gates</h3>
        <form className="actions" onSubmit={createRelease} style={{ marginBottom: 12 }}>
          <input value={relVersion} onChange={(e) => setRelVersion(e.target.value)} placeholder="v1.4.0" />
          <button className="primary" type="submit"><Rocket size={15} /> Evaluate Release</button>
        </form>
        {releases.map((r) => (
          <div key={r.id} className="rowbetween" style={{ padding: '8px 0' }}>
            <div><strong>{r.version}</strong> ({r.stage})<div className="muted">{(r.gate_reasons || []).join(' ')}</div></div>
            <StatusPill value={r.gate_ready ? 'READY' : 'BLOCKED'} />
          </div>
        ))}
      </div>
    </div>
  );
}

export function AppMonitoringPage({ notify }) {
  const [frontend, setFrontend] = useState(null);
  const [backend, setBackend] = useState(null);
  const [infra, setInfra] = useState(null);
  const [slos, setSlos] = useState([]);
  const [sloName, setSloName] = useState('Core API Availability');

  async function load() {
    try {
      const [fe, be, inf, sl] = await Promise.all([
        apiRequest('/api/v1/monitoring/frontend'),
        apiRequest('/api/v1/monitoring/backend'),
        apiRequest('/api/v1/monitoring/infrastructure'),
        apiRequest('/api/v1/monitoring/slos'),
      ]);
      setFrontend(fe);
      setBackend(be);
      setInfra(inf);
      setSlos(sl);
    } catch (e) {
      notify(e.message);
    }
  }

  useEffect(() => { load(); }, []);

  async function createSlo(e) {
    e.preventDefault();
    try {
      await apiRequest('/api/v1/monitoring/slos', {
        method: 'POST',
        body: JSON.stringify({ name: sloName, availability_target: 99.5, success_rate_target: 98.0, p95_latency_target_ms: 1500 }),
      });
      notify('SLO target added');
      load();
    } catch (err) {
      notify(err.message);
    }
  }

  return (
    <div className="stack">
      <div className="grid3">
        <div className="card">
          <div className="muted">Frontend RUM</div>
          <h2>{frontend ? frontend.total_events : '—'} events</h2>
          <div className="muted">JS Errors: {frontend?.js_errors ?? 0} • Avg Load: {frontend?.avg_load_ms ?? 'n/a'} ms</div>
        </div>
        <div className="card">
          <div className="muted">Backend Requests</div>
          <h2>{backend ? backend.total_requests : '—'}</h2>
          <div className="muted">Error Rate: {backend?.error_rate_pct ?? 0}% • P95: {backend?.p95_latency_ms ?? 0} ms</div>
        </div>
        <div className="card">
          <div className="muted">Database & Infra</div>
          <h2><StatusPill value={infra?.database_status || 'unknown'} /></h2>
          <div className="muted">DB Ping: {infra?.database_ping_ms ?? 'n/a'} ms • Disk Used: {infra?.disk_used_percent ?? 'n/a'}%</div>
        </div>
      </div>

      <div className="card">
        <div className="sectionhead">
          <h3>Infrastructure Telemetry (Real Host & Dependency Checks)</h3>
          <button className="ghost" onClick={load}><RefreshCw size={14} /> Refresh</button>
        </div>
        {infra && (
          <div className="grid3">
            <div><div className="muted">CPU</div><strong>{String(infra.cpu_percent)}</strong></div>
            <div><div className="muted">Memory</div><strong>{String(infra.memory_percent)}</strong></div>
            <div><div className="muted">Redis</div><strong>{infra.redis_status}</strong></div>
          </div>
        )}
      </div>

      <div className="card">
        <h3>Configurable SLI / SLO Targets ({slos.length})</h3>
        <form className="actions" onSubmit={createSlo} style={{ marginBottom: 12 }}>
          <input value={sloName} onChange={(e) => setSloName(e.target.value)} placeholder="SLO Name" />
          <button className="primary" type="submit"><CheckCircle2 size={15} /> Add SLO Target</button>
        </form>
        {slos.map((s) => (
          <div key={s.id} className="rowbetween" style={{ padding: '6px 0' }}>
            <strong>{s.name}</strong>
            <span className="muted">Availability ≥ {s.availability_target}% • Success ≥ {s.success_rate_target}% • P95 ≤ {s.p95_latency_target_ms} ms</span>
          </div>
        ))}
      </div>
    </div>
  );
}
