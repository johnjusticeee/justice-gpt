import { useState } from 'react'
import { AlertCircle, ArrowRight, LoaderCircle, LockKeyhole, Shield } from 'lucide-react'

function AuthScreen({
  accessError,
  accessStatus,
  authConfigured,
  authError,
  authLoading,
  authNotice,
  email,
  onEmailChange,
  onRetryAccess,
  onSignIn,
  onSignOut,
  onSignUp,
  password,
  onPasswordChange,
}) {
  const [mode, setMode] = useState('sign-in')

  if (accessStatus === 'checking') {
    return (
      <main className="auth-shell" aria-live="polite">
        <section className="auth-card auth-status-card">
          <div className="auth-brand"><Shield size={22} /> JUSTICE<span>GPT</span></div>
          <LoaderCircle className="auth-status-icon spinning" size={25} />
          <h1>Checking workspace access</h1>
          <p>Verifying your account with the secure API.</p>
        </section>
      </main>
    )
  }

  if (accessStatus === 'pending' || accessStatus === 'error') {
    const pending = accessStatus === 'pending'

    return (
      <main className="auth-shell">
        <section className="auth-card auth-status-card">
          <div className="auth-brand"><Shield size={22} /> JUSTICE<span>GPT</span></div>
          <div className={`auth-status-icon ${pending ? 'pending' : 'failed'}`}>
            {pending ? <LockKeyhole size={23} /> : <AlertCircle size={23} />}
          </div>
          <h1>{pending ? 'Access approval required' : 'Workspace unavailable'}</h1>
          <p>
            {pending
              ? `You’re signed in as ${email || 'your account'}, but this account is not approved to use the workspace yet. Ask an administrator to approve it.`
              : accessError || 'The workspace could not verify your account.'}
          </p>
          {authError && <div className="auth-message error" role="alert">{authError}</div>}
          <div className="auth-status-actions">
            {!pending && (
              <button className="auth-submit" type="button" onClick={onRetryAccess}>
                Try again <ArrowRight size={16} />
              </button>
            )}
            <button className="auth-secondary" type="button" onClick={onSignOut}>
              Sign out
            </button>
          </div>
        </section>
      </main>
    )
  }

  const handleSubmit = event => {
    event.preventDefault()
    if (mode === 'sign-in') onSignIn()
    else onSignUp()
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <div className="auth-brand"><Shield size={22} /> JUSTICE<span>GPT</span></div>
        <div className="auth-heading">
          <h1>{mode === 'sign-in' ? 'Welcome back.' : 'Create your account.'}</h1>
          <p>
            {mode === 'sign-in'
              ? 'Sign in to continue to your assistant and workspace.'
              : 'Create an account. Workspace access is granted after an administrator approves it.'}
          </p>
        </div>

        {!authConfigured && (
          <div className="auth-message" role="status">
            <AlertCircle size={17} />
            Sign-in is not configured yet. Add the Supabase URL and public anon key to the deployment environment.
          </div>
        )}

        {authError && <div className="auth-message error" role="alert"><AlertCircle size={17} />{authError}</div>}
        {authNotice && <div className="auth-message success" role="status">{authNotice}</div>}

        <form className="auth-form" onSubmit={handleSubmit}>
          <label>
            Email address
            <input
              autoComplete="email"
              type="email"
              value={email}
              onChange={event => onEmailChange(event.target.value)}
              placeholder="you@example.com"
              required
              disabled={!authConfigured || authLoading}
            />
          </label>
          <label>
            Password
            <input
              autoComplete={mode === 'sign-in' ? 'current-password' : 'new-password'}
              type="password"
              value={password}
              onChange={event => onPasswordChange(event.target.value)}
              placeholder={mode === 'sign-in' ? 'Your password' : 'At least 8 characters'}
              minLength={8}
              required
              disabled={!authConfigured || authLoading}
            />
          </label>
          <button className="auth-submit" type="submit" disabled={!authConfigured || authLoading}>
            {authLoading
              ? <><LoaderCircle className="spinning" size={16} /> Working…</>
              : <>{mode === 'sign-in' ? 'Sign in' : 'Create account'} <ArrowRight size={16} /></>}
          </button>
        </form>

        <button
          className="auth-mode-toggle"
          type="button"
          onClick={() => setMode(mode === 'sign-in' ? 'sign-up' : 'sign-in')}
          disabled={!authConfigured || authLoading}
        >
          {mode === 'sign-in'
            ? 'New here? Create an account'
            : 'Already registered? Sign in'}
        </button>

        <div className="auth-security-note">
          <LockKeyhole size={14} />
          Your password is handled by Supabase Auth. No API token is needed in the browser.
        </div>
      </section>
    </main>
  )
}

export default AuthScreen
