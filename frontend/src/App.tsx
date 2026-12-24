import { useEffect, useRef, useState } from "react";
import {
  Bell, Bot, ChevronDown, ChevronRight, CircleHelp, Clock3,
  FileChartColumn, FileCheck2, FileClock, FolderKanban, Fingerprint,
  Grid2X2, Hexagon, Layers3, LogOut, Menu, Network, Settings2, UserRound, X,
} from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { WorkspacePage, type WorkspacePageName } from "./WorkspacePages";
import { InvestigatorDashboard } from "./InvestigatorDashboard";
import { CaseWorkspace, type CaseSection } from "./CaseWorkspace";
import { CasesLog } from "./CasesLog";
import { LoginPage } from "./LoginPage";
import { InvestigatorProfilePage } from "./InvestigatorProfilePage";
import { signOut, useInvestigatorSession } from "./sessionStore";

type RouteState =
  | { kind: "login" }
  | { kind: "dashboard" }
  | { kind: "cases" }
  | { kind: "case"; caseId: string; section: CaseSection }
  | { kind: "module"; page: WorkspacePageName }
  | { kind: "profile" }
  | { kind: "notFound"; path: string };

const globalRoutes: Record<string, WorkspacePageName> = {
  evidence: "Evidence lab",
  graph: "Intelligence graph",
  timeline: "Timeline",
  agents: "AI agents",
  findings: "Findings",
  reports: "Reports",
  audit: "Audit trail",
  settings: "Settings",
  help: "Help",
};
const sectionNames: CaseSection[] = ["overview","evidence","analysis","graph","timeline","agents","findings","reports","custody","audit"];

function parseRoute(pathname: string): RouteState {
  const parts = pathname.split("/").filter(Boolean);
  if (!parts.length || parts[0] === "dashboard") return { kind: "dashboard" };
  if (parts[0] === "login") return { kind: "login" };
  if (parts[0] === "profile") return { kind: "profile" };
  if (parts[0] === "cases" && parts.length === 1) return { kind: "cases" };
  if (parts[0] === "cases" && parts.length >= 2) {
    let caseId = parts[1];
    try { caseId = decodeURIComponent(caseId); } catch { /* Keep the literal segment if malformed. */ }
    const section = sectionNames.includes(parts[2] as CaseSection) ? parts[2] as CaseSection : "overview";
    return { kind: "case", caseId, section };
  }
  const page = globalRoutes[parts[0]];
  return page ? { kind: "module", page } : { kind: "notFound", path: pathname };
}

function routePath(route: RouteState): string {
  if (route.kind === "login") return "/login";
  if (route.kind === "dashboard") return "/dashboard";
  if (route.kind === "cases") return "/cases";
  if (route.kind === "case") return "/cases/" + encodeURIComponent(route.caseId) + "/" + route.section;
  if (route.kind === "profile") return "/profile";
  if (route.kind === "notFound") return route.path;
  const map: Record<WorkspacePageName, string> = {
    Investigations: "cases", "Evidence lab": "evidence", "Intelligence graph": "graph",
    Timeline: "timeline", "AI agents": "agents", Findings: "findings", Reports: "reports",
    "Audit trail": "audit", Settings: "settings", Help: "help",
  };
  return "/" + map[route.page];
}

const navItems = [
  { label: "Investigator dashboard", path: "/dashboard", icon: Grid2X2, group: "PRIMARY" },
  { label: "Cases log", path: "/cases", icon: FolderKanban, group: "PRIMARY" },
  { label: "Evidence register", path: "/evidence", icon: Fingerprint, group: "INVESTIGATION TOOLS" },
  { label: "Intelligence graph", path: "/graph", icon: Network, group: "INVESTIGATION TOOLS" },
  { label: "Global timeline", path: "/timeline", icon: Clock3, group: "INVESTIGATION TOOLS" },
  { label: "AI operations", path: "/agents", icon: Bot, group: "INVESTIGATION TOOLS" },
  { label: "Findings", path: "/findings", icon: FileCheck2, group: "INVESTIGATION TOOLS" },
  { label: "Reports", path: "/reports", icon: FileChartColumn, group: "INVESTIGATION TOOLS" },
  { label: "Audit trail", path: "/audit", icon: FileClock, group: "INVESTIGATION TOOLS" },
  { label: "Settings", path: "/settings", icon: Settings2, group: "ADMINISTRATION" },
  { label: "Help & documentation", path: "/help", icon: CircleHelp, group: "ADMINISTRATION" },
];

function App() {
  const session = useInvestigatorSession();
  const [route, setRoute] = useState<RouteState>(() => parseRoute(window.location.pathname));
  const [requestedPath, setRequestedPath] = useState(() => {
    const path = window.location.pathname + window.location.search;
    return path !== "/" && path !== "/login" ? path : "/dashboard";
  });
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const mobileMenuButtonRef = useRef<HTMLButtonElement>(null);
  const mobileCloseButtonRef = useRef<HTMLButtonElement>(null);
  const hadMobileNavOpen = useRef(false);
  const [motionEnabled, setMotionEnabled] = useState(true);
  const [density, setDensity] = useState<"Comfortable" | "Compact">("Comfortable");
  const systemPrefersReducedMotion = useReducedMotion();
  const reducedMotion = Boolean(systemPrefersReducedMotion) || !motionEnabled;

  const navigate = (path: string) => {
    const nextPath = path.startsWith("/") ? path : "/" + path;
    if (!session && nextPath !== "/login") {
      setRequestedPath(nextPath);
      window.history.replaceState({}, "", "/login");
      setRoute({ kind: "login" });
      return;
    }
    window.history.pushState({}, "", nextPath);
    setRoute(parseRoute(window.location.pathname));
    setMobileNavOpen(false);
    window.scrollTo({ top: 0, behavior: reducedMotion ? "auto" : "smooth" });
  };

  const completeSignIn = () => {
    const destination = requestedPath.startsWith("/login") ? "/dashboard" : requestedPath;
    window.history.replaceState({}, "", destination);
    setRoute(parseRoute(new URL(destination, window.location.origin).pathname));
  };

  const handleSignOut = () => {
    signOut();
    setMobileNavOpen(false);
    setRequestedPath("/dashboard");
    window.history.replaceState({}, "", "/login");
    setRoute({ kind: "login" });
  };

  useEffect(() => {
    const onPopState = () => {
      const next = parseRoute(window.location.pathname);
      if (!session && next.kind !== "login") {
        setRequestedPath(window.location.pathname + window.location.search);
        window.history.replaceState({}, "", "/login");
        setRoute({ kind: "login" });
        return;
      }
      if (session && next.kind === "login") {
        window.history.replaceState({}, "", "/dashboard");
        setRoute({ kind: "dashboard" });
        return;
      }
      setRoute(next);
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [session]);

  useEffect(() => {
    if (!session && route.kind !== "login") {
      const currentPath = window.location.pathname + window.location.search;
      // React StrictMode replays mount effects in development. The first pass
      // preserves the deep link and replaces the URL with /login; a replay
      // must not overwrite that saved destination with /login itself.
      if (window.location.pathname !== "/login") {
        setRequestedPath(currentPath);
      }
      window.history.replaceState({}, "", "/login");
      setRoute({ kind: "login" });
    } else if (session && route.kind === "login") {
      const destination = requestedPath.startsWith("/login") ? "/dashboard" : requestedPath;
      window.history.replaceState({}, "", destination);
      setRoute(parseRoute(new URL(destination, window.location.origin).pathname));
    }
  }, [session, route.kind, requestedPath]);

  useEffect(() => {
    if (!mobileNavOpen) {
      if (hadMobileNavOpen.current) mobileMenuButtonRef.current?.focus();
      hadMobileNavOpen.current = false;
      return;
    }
    hadMobileNavOpen.current = true;
    mobileCloseButtonRef.current?.focus();
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileNavOpen(false);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [mobileNavOpen]);

  const activePath = routePath(route);
  const title = route.kind === "dashboard" ? "Investigator dashboard"
    : route.kind === "cases" ? "Cases log"
    : route.kind === "case" ? "Case workspace"
    : route.kind === "profile" ? "Investigator profile"
    : route.kind === "login" ? "Investigator access"
    : route.kind === "notFound" ? "Page not found" : route.page;

  if (!session) return <LoginPage onAuthenticated={completeSignIn} />;
  const transition = reducedMotion ? { duration: 0 } : { duration: 0.38, ease: [0.2, 0.8, 0.2, 1] as const };

  const renderContent = () => {
    if (route.kind === "dashboard") return <InvestigatorDashboard onNavigate={navigate} reducedMotion={reducedMotion} investigatorName={session.profile.displayName}/>;
    if (route.kind === "cases") return <CasesLog onNavigate={navigate} reducedMotion={reducedMotion}/>;
    if (route.kind === "case") return <CaseWorkspace caseId={route.caseId} section={route.section} onNavigate={navigate} reducedMotion={reducedMotion}/>;
    if (route.kind === "profile") return <InvestigatorProfilePage session={session} onSignOut={handleSignOut} onBack={() => navigate("/dashboard")}/>;
    if (route.kind === "notFound") return <div className="case-not-found"><span className="module-kicker">ROUTE NOT FOUND · 404</span><h1>This workspace route does not exist.</h1><p>The address <code>{route.path}</code> does not match a TRACE-DF module.</p><button className="button-primary" onClick={() => navigate("/dashboard")}>Return to investigator dashboard <ChevronRight size={15}/></button></div>;
    return route.kind === "module" ? <WorkspacePage page={route.page} onNavigate={navigate} reducedMotion={reducedMotion} motionEnabled={motionEnabled} onMotionEnabledChange={setMotionEnabled} density={density} onDensityChange={setDensity}/> : <div className="case-not-found"><h1>Preparing investigator workspace…</h1></div>;
  };

  return (
    <div className={"app-shell " + (density === "Compact" ? "density-compact " : "") + (!motionEnabled ? "motion-disabled" : "")}>
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <div className="ambient ambient-one" aria-hidden="true"/><div className="ambient ambient-two" aria-hidden="true"/>
      <aside id="main-sidebar" aria-label="Investigator workspace navigation" className={"sidebar " + (mobileNavOpen ? "sidebar-open" : "")}>
        <div className="brand-row">
          <div className="brand-mark"><Hexagon size={22} strokeWidth={1.7}/><span/></div>
          <div><div className="brand-name">TRACE<span>-DF</span></div><div className="brand-caption">FORENSIC INTELLIGENCE</div></div>
          <button ref={mobileCloseButtonRef} className="icon-button mobile-close" aria-label="Close navigation" onClick={()=>setMobileNavOpen(false)}><X size={18}/></button>
        </div>
        <div className="workspace-switcher"><div className="workspace-avatar">TF</div><div className="workspace-copy"><strong>Investigation unit</strong><span>{session.mode === "api" ? "Connected API workspace" : "Academic demo workspace"}</span></div><ChevronDown size={15}/></div>
        <nav className="main-nav" aria-label="Main navigation" hidden={!mobileNavOpen && window.matchMedia("(max-width: 900px)").matches} aria-hidden={!mobileNavOpen && window.matchMedia("(max-width: 900px)").matches}>
          {(["PRIMARY","INVESTIGATION TOOLS","ADMINISTRATION"] as const).map(group=>(
            <div className="nav-group" key={group}>
              <div className="nav-heading">{group}</div>
              {navItems.filter(item=>item.group===group).map(item=>{
                const Icon=item.icon;
                const selected=activePath===item.path || (route.kind==="case" && item.path==="/cases") || (route.kind==="module" && item.path===routePath(route));
                return <button key={item.path} className={"nav-item "+(selected?"nav-item-active":"")} onClick={()=>navigate(item.path)} aria-current={selected?"page":undefined}><Icon size={17} strokeWidth={1.8}/><span>{item.label}</span>{selected&&<motion.span className="nav-active-rail" layoutId="nav-rail" transition={transition}/>}</button>;
              })}
            </div>
          ))}
        </nav>
        <div className="sidebar-spacer"/>
        <div className="storage-card"><div className="storage-top"><Layers3 size={15}/><span>WORKSPACE SOURCE</span></div><div className="storage-value">{session.mode === "api" ? "API" : "DEMO"} <small>MODE</small></div><div className="storage-track"><span/></div><div className="storage-note">{session.mode === "api" ? "Token-authenticated read access" : "Browser-session sample records"}</div></div>
        <button className="profile-row profile-row-button" onClick={() => navigate("/profile")} aria-label={"Open investigator profile for " + session.profile.displayName}>
          <span className="profile-avatar">{session.profile.initials}</span><span className="profile-copy"><strong>{session.profile.displayName}</strong><small>{session.profile.roleLabel} · View profile</small></span><UserRound size={15}/>
        </button>
      </aside>
      {mobileNavOpen&&<button className="mobile-backdrop" aria-label="Close navigation" onClick={()=>setMobileNavOpen(false)}/>}
      <main id="main-content" className="main-area" tabIndex={-1}>
        <header className="topbar">
          <div className="breadcrumbs"><button ref={mobileMenuButtonRef} className="mobile-menu icon-button" aria-label="Open navigation" aria-controls="main-sidebar" aria-expanded={mobileNavOpen} onClick={()=>setMobileNavOpen(true)}><Menu size={19}/></button><span>TRACE-DF</span><ChevronRight size={14}/><strong>{title}</strong><span className="topbar-separator">/</span><span className="environment-label">{session.mode === "api" ? "CONNECTED API" : "DEMO SESSION"}</span></div>
          <div className="topbar-actions"><span className="topbar-scope-label">{route.kind==="case" ? route.caseId : session.profile.displayName}</span><button className="icon-button notification-button" aria-label="Notifications unavailable in this build" title="Notifications require a backend event service" disabled><Bell size={17}/></button><button type="button" className="topbar-avatar topbar-profile-button" onClick={()=>navigate("/profile")} aria-label="Open investigator profile">{session.profile.initials}</button><button type="button" className="icon-button topbar-signout" onClick={handleSignOut} title="Sign out"><LogOut size={16}/></button></div>
        </header>
        <div className="page-content">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div key={route.kind === "case" ? "case:" + route.caseId : activePath} className="route-frame" initial={reducedMotion?false:{opacity:0,y:12,filter:"blur(5px)"}} animate={{opacity:1,y:0,filter:"blur(0px)"}} exit={reducedMotion?undefined:{opacity:0,y:-8,filter:"blur(4px)"}} transition={transition}>
              {renderContent()}
            </motion.div>
          </AnimatePresence>
        </div>
      </main>
    </div>
  );
}

export default App;
