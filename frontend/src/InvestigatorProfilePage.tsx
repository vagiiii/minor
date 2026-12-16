import { motion, useReducedMotion } from "motion/react";
import { ArrowLeft, BadgeCheck, Fingerprint, LogOut, Shield } from "lucide-react";
import type { InvestigatorSession } from "./sessionStore";

export function InvestigatorProfilePage({ session, onSignOut, onBack }: {
  session: InvestigatorSession;
  onSignOut: () => void;
  onBack: () => void;
}) {
  const systemReducedMotion = useReducedMotion();
  const reducedMotion = Boolean(systemReducedMotion);
  const profile = session.profile;
  return <motion.div className="investigator-profile-page"
    initial={reducedMotion ? false : { opacity: 0, y: 16 }}
    animate={{ opacity: 1, y: 0 }}
    transition={reducedMotion ? { duration: 0 } : { duration: .42, ease: [0.2,.8,.2,1] }}>
    <button className="profile-back-link" onClick={onBack}><ArrowLeft size={14}/> Back to workspace</button>
    <div className="eyebrow"><span className="eyebrow-line"/> INVESTIGATOR ACCOUNT / PROFILE</div>
    <div className="investigator-profile-hero">
      <div className="investigator-profile-avatar">{profile.initials}<i/></div>
      <div className="investigator-profile-identity"><span className="module-kicker">{profile.roleLabel.toUpperCase()} PROFILE</span><h1>{profile.displayName}<span>.</span></h1><p>{profile.department}</p></div>
      <span className={"profile-connection-state "+(session.mode==="api"?"profile-connected":"profile-demo")}><i/>{session.mode==="api"?"API CONNECTED":"DEMO SESSION"}</span>
    </div>
    <div className="investigator-profile-grid">
      <section className="panel investigator-profile-panel"><span className="module-kicker">IDENTITY AND ACCESS</span><h2>Investigator details</h2>
        <dl className="detail-grid-list"><div><dt>{session.mode==="api"?"Verified account username":"Display name"}</dt><dd>{profile.displayName}</dd></div><div><dt>{session.mode==="api"?"Verified API role":"Role label"}</dt><dd>{profile.roleLabel}</dd></div><div><dt>Workspace</dt><dd>TRACE-DF / Investigation unit</dd></div><div><dt>Session type</dt><dd>{session.mode==="api"?"Token-authenticated API":"Local demonstration"}</dd></div><div><dt>Session started</dt><dd>{new Date(session.connectedAt).toLocaleString("en-GB")}</dd></div></dl>
        <p className="investigator-profile-disclaimer">{session.mode==="api"?"The username and role on this connected profile are verified by the Flask API through /api/me. Case access is enforced separately by the backend membership and permission checks.":"This is a selectable sample profile. It is not an authenticated department account."}</p>
      </section>
      <section className="panel investigator-profile-panel"><span className="module-kicker">SESSION CONTROL</span><h2>Access session</h2>
        <div className="profile-session-item"><span><Shield size={16}/></span><div><strong>{session.mode==="api"?"Backend token validated":"Demo workspace selected"}</strong><small>{session.mode==="api"?"Token remains in application memory only.":"No backend credential or account data is stored."}</small></div><BadgeCheck size={16}/></div>
        <div className="profile-session-item"><span><Fingerprint size={16}/></span><div><strong>Evidence data boundary</strong><small>Only the connected API can provide authoritative case and evidence records.</small></div></div>
        <button className="profile-signout-button" onClick={onSignOut}><LogOut size={15}/> Sign out of TRACE-DF</button>
      </section>
    </div>
  </motion.div>;
}
