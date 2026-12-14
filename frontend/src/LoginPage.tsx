import { useState, type FormEvent } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Activity, ArrowUpRight, Eye, EyeOff, Fingerprint, LockKeyhole, Radio, ShieldCheck, Sparkles, UserRound, Wifi } from "lucide-react";
import { signInDemo, signInWithApi } from "./sessionStore";
import { configuredApiBaseUrl, TraceDfApi } from "./apiClient";
import { investigatorProfiles } from "./demoData";

type LoginMode = "demo" | "connected";

export function LoginPage({ onAuthenticated }: { onAuthenticated: () => void }) {
  const systemReducedMotion = useReducedMotion();
  const reducedMotion = Boolean(systemReducedMotion);
  const [mode, setMode] = useState<LoginMode>("demo");
  const [profileId, setProfileId] = useState(investigatorProfiles[0].id);
  const [apiUrl, setApiUrl] = useState(configuredApiBaseUrl());
  const [displayName, setDisplayName] = useState("");
  const [token, setToken] = useState("");
  const [revealToken, setRevealToken] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [hint, setHint] = useState("");

  const enterDemo = () => {
    try {
      signInDemo(profileId);
      onAuthenticated();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not open the demo profile.");
    }
  };

  const connectApi = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setHint("");
    if (!token.trim()) {
      setError("Enter the bearer token created by the Flask administrator.");
      return;
    }
    setBusy(true);
    try {
      const api = new TraceDfApi({ baseUrl: apiUrl, token: token.trim() });
      await api.health();
      await signInWithApi(api, displayName);
      setToken("");
      onAuthenticated();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Connected sign-in failed.");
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
            <p>Choose how you want to enter the workspace.</p>
          </div>
          <div className="login-mode-switch" role="tablist" aria-label="Sign-in mode">
            <button type="button" role="tab" aria-selected={mode === "demo"} className={mode === "demo" ? "login-mode-active" : ""} onClick={() => {setMode("demo");setError("");setHint("");}}><UserRound size={14}/> Demo workspace</button>
            <button type="button" role="tab" aria-selected={mode === "connected"} className={mode === "connected" ? "login-mode-active" : ""} onClick={() => {setMode("connected");setError("");setHint("Connected access uses the current Flask bearer-token API. It does not use a username/password account flow.");}}><Wifi size={14}/> Connect to API</button>
          </div>

          <AnimatePresence mode="wait" initial={false}>
            {mode === "demo" ? (
              <motion.div key="demo" className="login-mode-content" initial={reducedMotion ? false : { opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={reducedMotion ? undefined : { opacity: 0, x: 10 }} transition={transition}>
                <div className="login-field-heading"><span>SELECT INVESTIGATOR PROFILE</span><small>Demo data only</small></div>
                <div className="login-profile-options">
                  {investigatorProfiles.map((profile,index)=>(
                    <button type="button" key={profile.id} className={"login-profile-option "+(profile.id===profileId?"login-profile-selected":"")} aria-pressed={profile.id===profileId} onClick={()=>setProfileId(profile.id)}>
                      <span className={"login-profile-avatar avatar-tone-"+index}>{profile.initials}</span>
                      <span className="login-profile-copy"><strong>{profile.displayName}</strong><small>{profile.roleLabel} · {profile.department}</small></span>
                      <span className="login-profile-radio"><i/></span>
                    </button>
                  ))}
                </div>
                <button type="button" className="login-submit" onClick={enterDemo}>Enter demo workspace <ArrowUpRight size={16}/></button>
                <div className="login-demo-note"><Sparkles size={14}/><span><strong>Demonstration session</strong><small>No account is created and no backend authentication is performed.</small></span></div>
              </motion.div>
            ) : (
              <motion.form key="connected" className="login-mode-content login-connected-form" onSubmit={connectApi} initial={reducedMotion ? false : { opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} exit={reducedMotion ? undefined : { opacity: 0, x: -10 }} transition={transition}>
                <label>Flask API base URL<input value={apiUrl} onChange={(event)=>setApiUrl(event.target.value)} placeholder="http://localhost:5000" autoComplete="url"/></label>
                <label>Display name<input value={displayName} onChange={(event)=>setDisplayName(event.target.value)} maxLength={100} placeholder="Investigator name" autoComplete="name"/></label>
                <label>Bearer token<span className="login-secret-field"><input type={revealToken?"text":"password"} value={token} onChange={(event)=>setToken(event.target.value)} autoComplete="off" spellCheck={false} placeholder="Paste the token provided by the backend administrator"/><button type="button" onClick={()=>setRevealToken((value)=>!value)} aria-label={revealToken?"Hide bearer token":"Show bearer token"}>{revealToken?<EyeOff size={15}/>:<Eye size={15}/>}</button></span></label>
                <div className="login-security-note"><LockKeyhole size={14}/><span>Token stays in memory for this tab and is cleared on logout or reload. Never paste a real production token into a shared demonstration machine.</span></div>
                {hint && <p className="login-hint" role="note">{hint}</p>}
                <button type="submit" className="login-submit" disabled={busy || !token.trim()}>{busy?<><span className="login-spinner"/> Checking access…</>:<>Validate token and enter <ArrowUpRight size={16}/></>}</button>
              </motion.form>
            )}
          </AnimatePresence>
          {error && <p className="login-error" role="alert">{error}</p>}
          <div className="login-card-footer"><span><Radio size={12}/> LOCAL / CONNECTED BY CHOICE</span><span>SESSION ACCESS</span></div>
        </motion.section>
      </section>
      <footer className="login-footer"><span>© TRACE-DF · ACADEMIC PROJECT / 2026–2027</span><span>SECURITY CONTROLS DEPEND ON THE CONNECTED BACKEND</span></footer>
    </main>
  );
}
