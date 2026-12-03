import React, { useEffect, useState } from 'react';
import { Key, Plus, RefreshCw, Trash2, Copy, Shield, Bell, Users, Server, CheckCircle2 } from 'lucide-react';
import { apiRequest } from '../api';

export function IntegrationsPage({ workspaceId, notify }) {
  const [keys, setKeys] = useState([]);
  const [name, setName] = useState('');
  const [env, setEnv] = useState('production');
  const [createdKey, setCreatedKey] = useState('');
  const [sdkTab, setSdkTab] = useState('python');

  async function loadKeys() {
    if (!workspaceId) return;
    try {
      setKeys(await apiRequest(`/api/v1/workspaces/${workspaceId}/api-keys`));
    } catch {
      setKeys([]);
    }
  }

  useEffect(() => {
    loadKeys();
  }, [workspaceId]);

  async function createKey(e) {
    e.preventDefault();
    if (!workspaceId) return notify('Sign in and select a workspace first');
    try {
      const res = await apiRequest(`/api/v1/workspaces/${workspaceId}/api-keys`, {
        method: 'POST',
        body: JSON.stringify({ name: name || 'default-key', environment: env }),
      });
      setCreatedKey(res.key);
      setName('');
      loadKeys();
      notify('API key created — copy it now');
    } catch (err) {
      notify(err.message);
    }
  }

  async function rotateKey(id) {
    try {
      const res = await apiRequest(`/api/v1/workspaces/${workspaceId}/api-keys/${id}/rotate`, { method: 'POST' });
      setCreatedKey(res.key);
      loadKeys();
      notify('API key rotated');
    } catch (err) {
      notify(err.message);
    }
  }

  async function revokeKey(id) {
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/api-keys/${id}`, { method: 'DELETE' });
      loadKeys();
      notify('API key revoked');
    } catch (err) {
      notify(err.message);
    }
  }

  const snippet =
    sdkTab === 'python'
      ? `from aetherops_sdk import AetherOpsClient\n\nclient = AetherOpsClient(\n    api_key="${createdKey || 'aeth_your_workspace_key'}",\n    endpoint="http://localhost:8000",\n    service="support-copilot",\n    use_gateway=False,\n)\n\nwith client.span("answer_customer", model="gpt-4o-mini", provider="openai", prompt="Hi") as sp:\n    sp["completion"] = "Hello!"\n    sp["input_tokens"] = 45\n    sp["output_tokens"] = 18`
      : `import { AetherOpsClient } from "./aetherops.mjs";\n\nconst aether = new AetherOpsClient({\n  apiKey: "${createdKey || 'aeth_your_workspace_key'}",\n  endpoint: "http://localhost:8000",\n  service: "support-copilot",\n  useGateway: false,\n});\n\nawait aether.track({ name: "answer_customer", model: "claude-3.5-sonnet", provider: "anthropic", latency_ms: 420 });`;

  return (
    <>
      <div className="grid-2">
        <section className="card tablecard">
          <div className="sectionhead">
            <div>
              <h3>Workspace API Keys</h3>
              <p>Create, rotate, and revoke ingestion keys</p>
            </div>
            <Key size={18} color="#5eead4" />
          </div>

          {!workspaceId ? (
            <p style={{ color: '#94a3b8', fontSize: 12, marginTop: 14 }}>
              Sign in via the sidebar to create workspace-scoped API keys.
            </p>
          ) : (
            <>
              <form className="filters" onSubmit={createKey}>
                <input
                  className="select-pill"
                  style={{ flex: 1 }}
                  placeholder="Key name (e.g. prod-rag)"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
                <select value={env} onChange={(e) => setEnv(e.target.value)}>
                  <option value="production">production</option>
                  <option value="staging">staging</option>
                  <option value="development">development</option>
                </select>
                <button className="btn primary small" type="submit">
                  <Plus size={14} /> Create key
                </button>
              </form>

              {createdKey && (
                <div style={{ marginTop: 12, padding: 10, borderRadius: 8, background: 'rgba(16,185,129,0.14)', border: '1px solid rgba(52,211,153,0.4)', fontSize: 11 }}>
                  <b>New Key (shown once):</b> <code>{createdKey}</code>{' '}
                  <button
                    className="btn secondary small"
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(createdKey);
                      notify('Copied API key');
                    }}
                  >
                    <Copy size={12} /> Copy
                  </button>
                </div>
              )}

              <div className="tablewrap">
                <table>
                  <thead>
                    <tr>
                      <th>NAME</th>
                      <th>PREFIX</th>
                      <th>ENV</th>
                      <th>STATUS</th>
                      <th>ACTIONS</th>
                    </tr>
                  </thead>
                  <tbody>
                    {keys.map((k) => (
                      <tr key={k.id}>
                        <td><b>{k.name}</b></td>
                        <td><code>{k.key_prefix}...</code></td>
                        <td>{k.environment}</td>
                        <td>
                          <span className={`trace-status ${k.revoked_at ? 'failed' : 'success'}`}>
                            {k.revoked_at ? 'revoked' : 'active'}
                          </span>
                        </td>
                        <td>
                          {!k.revoked_at && (
                            <div className="actions">
                              <button className="btn secondary small" onClick={() => rotateKey(k.id)} title="Rotate">
                                <RefreshCw size={12} />
                              </button>
                              <button className="btn danger small" onClick={() => revokeKey(k.id)} title="Revoke">
                                <Trash2 size={12} />
                              </button>
                            </div>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>

        <section className="card tablecard">
          <div className="sectionhead">
            <div>
              <h3>Telemetry Onboarding Wizard</h3>
              <p>Connect OpenAI, Anthropic, Gemini, or custom agents</p>
            </div>
            <div className="actions">
              <button className={`btn small ${sdkTab === 'python' ? 'primary' : 'secondary'}`} onClick={() => setSdkTab('python')}>Python</button>
              <button className={`btn small ${sdkTab === 'js' ? 'primary' : 'secondary'}`} onClick={() => setSdkTab('js')}>JavaScript</button>
            </div>
          </div>
          <pre className="codebox" style={{ marginTop: 14 }}>{snippet}</pre>
          <button
            className="btn secondary small"
            onClick={() => {
              navigator.clipboard?.writeText(snippet);
              notify('SDK snippet copied');
            }}
          >
            <Copy size={13} /> Copy integration code
          </button>
        </section>
      </div>
    </>
  );
}

export function SettingsPage({ user, orgId, workspaceId, onRefreshUser, notify }) {
  const [tab, setTab] = useState('profile');
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [channels, setChannels] = useState([]);
  const [chName, setChName] = useState('');
  const [chType, setChType] = useState('email');
  const [chTarget, setChTarget] = useState('');
  const [members, setMembers] = useState([]);
  const [invEmail, setInvEmail] = useState('');
  const [invRole, setInvRole] = useState('developer');
  const [sessions, setSessions] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);

  useEffect(() => {
    setFullName(user?.full_name || '');
  }, [user]);

  async function loadExtras() {
    if (!user) return;
    try {
      const [chs, sess] = await Promise.all([
        apiRequest('/api/v1/notifications/channels'),
        apiRequest('/api/v1/auth/sessions'),
      ]);
      setChannels(chs);
      setSessions(sess);
      if (orgId) {
        const [mems, logs] = await Promise.all([
          apiRequest(`/api/v1/orgs/${orgId}/members`),
          apiRequest(`/api/v1/orgs/${orgId}/audit-logs`).catch(() => []),
        ]);
        setMembers(mems);
        setAuditLogs(logs);
      }
    } catch {
      // ignore if unauthenticated
    }
  }

  useEffect(() => {
    loadExtras();
  }, [user, orgId, workspaceId]);

  async function saveProfile(e) {
    e.preventDefault();
    try {
      await apiRequest('/api/v1/profile', {
        method: 'PUT',
        body: JSON.stringify({
          full_name: fullName,
          current_password: curPw || undefined,
          new_password: newPw || undefined,
        }),
      });
      setCurPw('');
      setNewPw('');
      onRefreshUser();
      notify('Profile updated');
    } catch (err) {
      notify(err.message);
    }
  }

  async function addChannel(e) {
    e.preventDefault();
    try {
      await apiRequest('/api/v1/notifications/channels', {
        method: 'POST',
        body: JSON.stringify({ name: chName, channel_type: chType, target: chTarget }),
      });
      setChName('');
      setChTarget('');
      loadExtras();
      notify('Notification channel added');
    } catch (err) {
      notify(err.message);
    }
  }

  async function inviteMember(e) {
    e.preventDefault();
    if (!orgId) return;
    try {
      await apiRequest(`/api/v1/orgs/${orgId}/members`, {
        method: 'POST',
        body: JSON.stringify({ email: invEmail, role: invRole }),
      });
      setInvEmail('');
      loadExtras();
      notify('Member invited');
    } catch (err) {
      notify(err.message);
    }
  }

  if (!user) {
    return (
      <section className="card tablecard">
        <h3>Authentication Required</h3>
        <p style={{ color: '#64748b', fontSize: 15, marginTop: 8 }}>
          Sign in from the topbar or sidebar to manage your profile, organization members, notification channels, and security sessions.
        </p>
      </section>
    );
  }

  return (
    <section className="card tablecard">
      <div className="actions" style={{ marginBottom: 18 }}>
        <button className={`btn small ${tab === 'profile' ? 'primary' : 'secondary'}`} onClick={() => setTab('profile')}>Profile</button>
        <button className={`btn small ${tab === 'org' ? 'primary' : 'secondary'}`} onClick={() => setTab('org')}><Users size={13} /> Organization</button>
        <button className={`btn small ${tab === 'notifications' ? 'primary' : 'secondary'}`} onClick={() => setTab('notifications')}><Bell size={13} /> Notifications</button>
        <button className={`btn small ${tab === 'security' ? 'primary' : 'secondary'}`} onClick={() => setTab('security')}><Shield size={13} /> Security & Audit</button>
      </div>

      {tab === 'profile' && (
        <form onSubmit={saveProfile} style={{ maxWidth: 460 }}>
          <div className="field">
            <label htmlFor="prof-name">Full name</label>
            <input id="prof-name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="prof-cur-pw">Current password (only to change password)</label>
            <input id="prof-cur-pw" type="password" value={curPw} onChange={(e) => setCurPw(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="prof-new-pw">New password</label>
            <input id="prof-new-pw" type="password" value={newPw} onChange={(e) => setNewPw(e.target.value)} />
          </div>
          <button className="btn primary" type="submit"><CheckCircle2 size={14} /> Save profile</button>
        </form>
      )}

      {tab === 'org' && (
        <>
          <form className="filters" onSubmit={inviteMember}>
            <input className="select-pill" placeholder="Member email" value={invEmail} onChange={(e) => setInvEmail(e.target.value)} required />
            <select value={invRole} onChange={(e) => setInvRole(e.target.value)}>
              <option value="viewer">viewer</option>
              <option value="developer">developer</option>
              <option value="ai_engineer">ai_engineer</option>
              <option value="workspace_admin">workspace_admin</option>
              <option value="org_owner">org_owner</option>
            </select>
            <button className="btn primary small" type="submit"><Plus size={13} /> Add member</button>
          </form>
          <div className="tablewrap">
            <table>
              <thead><tr><th>USER</th><th>EMAIL</th><th>ROLE</th></tr></thead>
              <tbody>
                {members.map((m) => (
                  <tr key={m.id}><td><b>{m.full_name}</b></td><td>{m.email}</td><td><span className="status-pill">{m.role}</span></td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === 'notifications' && (
        <>
          <form className="filters" onSubmit={addChannel}>
            <input className="select-pill" placeholder="Channel name" value={chName} onChange={(e) => setChName(e.target.value)} required />
            <select value={chType} onChange={(e) => setChType(e.target.value)}>
              <option value="email">email</option>
              <option value="slack">slack</option>
              <option value="webhook">webhook</option>
              <option value="pagerduty">pagerduty</option>
            </select>
            <input className="select-pill" style={{ flex: 1 }} placeholder="https://... or email" value={chTarget} onChange={(e) => setChTarget(e.target.value)} required />
            <button className="btn primary small" type="submit"><Plus size={13} /> Add channel</button>
          </form>
          <div className="tablewrap">
            <table>
              <thead><tr><th>NAME</th><th>TYPE</th><th>TARGET</th><th>ACTION</th></tr></thead>
              <tbody>
                {channels.map((c) => (
                  <tr key={c.id}>
                    <td><b>{c.name}</b></td>
                    <td>{c.channel_type}</td>
                    <td>{c.target}</td>
                    <td>
                      <button
                        className="btn danger small"
                        aria-label={`Delete ${c.name}`}
                        onClick={async () => {
                          await apiRequest(`/api/v1/notifications/channels/${c.id}`, { method: 'DELETE' });
                          loadExtras();
                          notify('Channel deleted');
                        }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === 'security' && (
        <div className="grid-2">
          <div>
            <h4>Active Sessions ({sessions.length})</h4>
            {sessions.map((s) => (
              <div key={s.id} className="healthrow" style={{ gap: 10 }}>
                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: 260 }} title={s.user_agent || 'Browser session'}>
                  {s.user_agent || 'Browser session'}
                </span>
                <button
                  className="btn danger small"
                  onClick={async () => {
                    await apiRequest(`/api/v1/auth/sessions/${s.id}`, { method: 'DELETE' });
                    loadExtras();
                    notify('Session revoked');
                  }}
                >
                  Revoke
                </button>
              </div>
            ))}
          </div>
          <div>
            <h4>Recent Audit Logs ({auditLogs.length})</h4>
            {auditLogs.slice(0, 8).map((a) => (
              <div key={a.id} className="healthrow">
                <span>{a.action}</span>
                <small>{new Date(a.created_at).toLocaleString()}</small>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

export function AdminPage({ adminHealth, onRefresh }) {
  return (
    <section className="card tablecard">
      <div className="sectionhead">
        <div>
          <h3>Platform Administration & Infrastructure Health</h3>
          <p>Live database, Redis queue, DLQ, and incident posture</p>
        </div>
        <button className="btn secondary small" onClick={onRefresh}><RefreshCw size={13} /> Refresh</button>
      </div>
      <div className="metricgrid" style={{ marginTop: 18 }}>
        {[
          ['Database', adminHealth?.database || 'unknown'],
          ['Redis Queue', adminHealth?.redis || 'unknown'],
          ['Queue Depth', String(adminHealth?.queue_depth ?? 0)],
          ['DLQ Depth', String(adminHealth?.dlq_depth ?? 0)],
          ['Total Events', String(adminHealth?.total_events ?? 0)],
        ].map(([k, v]) => (
          <div className="metric card" key={k}>
            <div className="metric-top"><span>{k}</span><Server size={15} /></div>
            <strong>{v}</strong>
          </div>
        ))}
      </div>
    </section>
  );
}
