import React, { useState } from 'react';
import { Lock, Mail, User, Building2, X, ShieldCheck } from 'lucide-react';
import { apiRequest, setAuthState } from '../api';

export default function AuthModal({ onClose, onSuccess, notify }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [orgName, setOrgName] = useState('');
  const [mfaCode, setMfaCode] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      if (mode === 'register') {
        const res = await apiRequest('/api/v1/auth/register', {
          method: 'POST',
          body: JSON.stringify({
            email,
            password,
            full_name: fullName,
            organization_name: orgName || undefined,
          }),
        });
        setAuthState({
          accessToken: res.access_token,
          refreshToken: res.refresh_token,
          workspaceId: res.workspace?.id || '',
        });
        notify('Account & workspace created!');
        onSuccess();
        onClose();
      } else {
        const res = await apiRequest('/api/v1/auth/login', {
          method: 'POST',
          body: JSON.stringify({
            email,
            password,
            mfa_code: mfaCode || undefined,
          }),
        });
        setAuthState({
          accessToken: res.access_token,
          refreshToken: res.refresh_token,
          workspaceId: res.workspace?.id || '',
        });
        notify('Signed in successfully');
        onSuccess();
        onClose();
      }
    } catch (err) {
      notify(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modalback" onClick={onClose}>
      <div className="modal" style={{ width: 'min(440px, 100%)' }} onClick={(e) => e.stopPropagation()}>
        <div className="sectionhead" style={{ marginBottom: 16 }}>
          <div>
            <span className="eyebrow">ENTERPRISE ACCESS</span>
            <h2>{mode === 'login' ? 'Sign in to AetherOps' : 'Create organization account'}</h2>
          </div>
          <button className="iconbtn" onClick={onClose} aria-label="Close">
            <X size={17} />
          </button>
        </div>

        <form onSubmit={submit}>
          {mode === 'register' && (
            <>
              <div className="field">
                <label><User size={12} /> Full name</label>
                <input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Alex Rivera" />
              </div>
              <div className="field">
                <label><Building2 size={12} /> Organization name</label>
                <input value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="Acme AI Corp" />
              </div>
            </>
          )}
          <div className="field">
            <label><Mail size={12} /> Work email</label>
            <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="alex@acme.ai" />
          </div>
          <div className="field">
            <label><Lock size={12} /> Password</label>
            <input required type="password" minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" />
          </div>
          {mode === 'login' && (
            <>
              <div className="field">
                <label><ShieldCheck size={12} /> MFA code (if enabled)</label>
                <input value={mfaCode} onChange={(e) => setMfaCode(e.target.value)} placeholder="Optional 6-digit TOTP" />
              </div>
              <div className="muted" style={{ fontSize: 12, padding: '8px 10px', borderRadius: 8, background: 'rgba(118,85,232,0.07)', border: '1px solid rgba(118,85,232,0.18)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <span>Demo Admin: <code>admin@aetherops.ai</code> / <code>AetherOps@2026!</code></span>
                <button
                  type="button"
                  className="ghost"
                  style={{ padding: '4px 8px', fontSize: 11 }}
                  onClick={() => {
                    setEmail('admin@aetherops.ai');
                    setPassword('AetherOps@2026!');
                  }}
                >
                  Fill
                </button>
              </div>
            </>
          )}
          <div className="actions" style={{ marginTop: 14 }}>
            <button className="btn primary" type="submit" disabled={busy} style={{ flex: 1, justifyContent: 'center' }}>
              {busy ? 'Please wait...' : mode === 'login' ? 'Sign in' : 'Create account'}
            </button>
            {mode === 'login' && (
              <button
                className="btn secondary"
                type="button"
                onClick={() => {
                  setEmail('admin@aetherops.ai');
                  setPassword('AetherOps@2026!');
                }}
              >
                Use Demo Admin
              </button>
            )}
          </div>
        </form>

        <div style={{ marginTop: 14, textAlign: 'center', fontSize: 12, color: '#94a3b8' }}>
          {mode === 'login' ? (
            <>
              New to AetherOps?{' '}
              <button className="btn secondary small" type="button" onClick={() => setMode('register')}>
                Register
              </button>
            </>
          ) : (
            <>
              Already have an account?{' '}
              <button className="btn secondary small" type="button" onClick={() => setMode('login')}>
                Sign in
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
