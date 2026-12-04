import React, { useState } from 'react';
import { Lock, Mail, User, Building2, X, ShieldCheck, Eye, EyeOff } from 'lucide-react';
import { apiRequest, clearAuthState, setAuthState } from '../api';

export default function AuthModal({ onClose, onSuccess, notify }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fullName, setFullName] = useState('');
  const [orgName, setOrgName] = useState('');
  const [mfaCode, setMfaCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    setError('');
    const cleanEmail = email.trim().toLowerCase();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(cleanEmail)) {
      setError('Please enter a valid email address.');
      return;
    }
    if (password.length < 8 && mode === 'register') {
      setError('Password must be at least 8 characters long.');
      return;
    }
    if (mode === 'register' && !fullName.trim()) {
      setError('Full name is required.');
      return;
    }
    setBusy(true);
    try {
      clearAuthState();
      if (mode === 'register') {
        const res = await apiRequest('/api/v1/auth/register', {
          method: 'POST',
          body: JSON.stringify({
            email: cleanEmail,
            password,
            full_name: fullName.trim(),
            organization_name: orgName.trim() || undefined,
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
      setError(err.message);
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
            <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
              <input
                required
                type={showPassword ? 'text' : 'password'}
                minLength={mode === 'register' ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                style={{ width: '100%', paddingRight: 38 }}
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                style={{ position: 'absolute', right: 8, background: 'transparent', border: 'none', cursor: 'pointer', color: '#64748b', display: 'flex' }}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>
          {mode === 'login' && (
            <div className="field">
              <label><ShieldCheck size={12} /> MFA code (if enabled)</label>
              <input value={mfaCode} onChange={(e) => setMfaCode(e.target.value)} placeholder="Optional 6-digit TOTP" />
            </div>
          )}
          {error && (
            <div style={{ marginTop: 10, padding: '8px 12px', borderRadius: 8, background: '#FEF2F2', color: '#B91C1C', fontSize: 13, border: '1px solid #FECACA' }}>
              {error}
            </div>
          )}
          <div className="actions" style={{ marginTop: 14 }}>
            <button className="btn primary" type="submit" disabled={busy} style={{ flex: 1, justifyContent: 'center' }}>
              {busy ? 'Please wait...' : mode === 'login' ? 'Sign in' : 'Create account'}
            </button>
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
