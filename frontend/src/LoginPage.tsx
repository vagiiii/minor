import { useState, type FormEvent } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Activity, ArrowUpRight, Fingerprint, LockKeyhole, Radio, ShieldCheck } from "lucide-react";
import { signInWithApi } from "./sessionStore";
import { configuredApiBaseUrl, loginWithPassword } from "./apiClient";

export function LoginPage({ onAuthenticated }: { onAuthenticated: () => void }) {
  const systemReducedMotion = useReducedMotion();
  const reducedMotion = Boolean(systemReducedMotion);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const connectApi = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    if (!username.trim() || !password) {
      setError("Enter your investigator ID and password.");
      return;
    }
    setBusy(true);
    try {
      const api = await loginWithPassword(configuredApiBaseUrl(), username.trim(), password);
      await signInWithApi(api);
      setPassword("");
      onAuthenticated();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  };

  const transition = reducedMotion ? { duration: 0 } : { duration: .55, ease: [0.22, 1, .36, 1] as const };
  const appear = reducedMotion ? {} : { initial: { opacity: 0, y: 16 }, animate: { opacity: 1, y: 0 }, transition };

  return (
    <main className="login-shell">
      <div className="login-atmosphere login-atmosphere-one"/>
      <div className="login-atmosphere login-atmosphere-two"/>
      <div className="login-grain" aria-hidden="true"/>
      <header className="login-topline">
        <div className="login-brand">
          <span className="login-brand-mark"><Fingerprint size={22}/><i/></span>
          <span><strong>TRACE<span>-DF</span></strong><small>FORENSIC INTELLIGENCE</small></span>
        </div>
        <span className="login-build-label"><i/> INVESTIGATOR ACCESS / 01</span>
      </header>

      <section className="login-main">
        <motion.div className="login-intro" {...appear}>
          <div className="eyebrow"><span className="eyebrow-line"/> SECURE INVESTIGATOR WORKSPACE</div>
          <h1>Every trace has<br/><em>a point of origin.</em></h1>
          <p>Sign in to your investigator workspace. Cases, evidence and review activity remain organised around the people responsible for examining them.</p>
          <div className="login-principles">
            <div><ShieldCheck size={16}/><span><strong>Evidence first</strong><small>Source-linked investigation workflow</small></span></div>
            <div><LockKeyhole size={16}/><span><strong>Investigator-led</strong><small>Account access and review boundaries</small></span></div>
            <div><Activity size={16}/><span><strong>Traceable activity</strong><small>Designed for auditable case work</small></span></div>
          </div>
          <div className="login-signal-field" aria-hidden="true">
            <div className="login-signal-ring ring-one"/><div className="login-signal-ring ring-two"/><div className="login-signal-ring ring-three"/>
            <div className="login-signal-cross cross-x"/><div className="login-signal-cross cross-y"/>
            <div className="login-signal-core"><Fingerprint size={28}/></div>
            <span className="signal-coordinate coordinate-one">TRACE / 07.14</span><span className="signal-coordinate coordinate-two">SOURCE LINK / READY</span>
            <motion.i className="login-signal-sweep" animate={reducedMotion ? undefined : { rotate: 360 }} transition={reducedMotion ? undefined : { duration: 28, repeat: Infinity, ease: "linear" }}/>
          </div>
          <div className="login-intro-foot"><span>TRACE-DF / FIELD CONSOLE</span><span>BEYOND EVIDENCE. TOWARDS INTELLIGENCE.</span></div>
        </motion.div>

        <motion.section className="login-card" {...(reducedMotion ? {} : { initial: { opacity: 0, y: 24, scale: .985 }, animate: { opacity: 1, y: 0, scale: 1 }, transition: { ...transition, delay: .12 } })}>
          <div className="login-card-heading">
            <span className="login-card-index">INVESTIGATOR PORTAL <b>/ AUTH 01</b></span>
            <h2>Welcome back.</h2>
            <p>Sign in with your assigned investigator credentials to access your investigation workspace.</p>
          </div>
          <form className="login-mode-content login-connected-form" onSubmit={connectApi}>
            <label>Investigator ID<input value={username} onChange={(event)=>setUsername(event.target.value)} maxLength={100} autoComplete="username" placeholder="Enter your investigator ID" required/></label>
            <label>Password<input type="password" value={password} onChange={(event)=>setPassword(event.target.value)} autoComplete="current-password" placeholder="Enter your password" required/></label>
            <div className="login-security-note"><LockKeyhole size={14}/><span>Your password is sent only to the configured TRACE-DF API. Session tokens remain in memory and are cleared on logout or reload.</span></div>
            <button type="submit" className="login-submit" disabled={busy || !username.trim() || !password}>{busy?<><span className="login-spinner"/> Verifying credentials…</>:<>Sign in securely <ArrowUpRight size={16}/></>}</button>
          </form>
          {error && <p className="login-error" role="alert">{error}</p>}
          <div className="login-card-footer"><span><Radio size={12}/> SECURE INVESTIGATOR ACCESS</span><span>SESSION ACCESS</span></div>
        </motion.section>
      </section>
      <footer className="login-footer"><span>© TRACE-DF · ACADEMIC PROJECT / 2026–2027</span><span>SECURITY CONTROLS DEPEND ON THE CONNECTED BACKEND</span></footer>
    </main>
  );
}
