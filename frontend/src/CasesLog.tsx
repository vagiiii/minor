import { useEffect, useMemo, useState, type FormEvent } from "react";
import { motion } from "motion/react";
import { ArrowUpRight, ChevronDown, ChevronRight, Filter, FolderKanban, Pencil, Plus, Search, X } from "lucide-react";
import { useCaseRecords, nextDemoCaseId, saveCases, type CaseRecord, type CaseStatus } from "./caseStore";
import { useInvestigatorSession, refreshSessionData } from "./sessionStore";

function nextApiCaseStatus(status: CaseStatus): { value: "in_progress" | "under_review" | "closed"; label: string } | null {
  if (status === "Active") return { value: "in_progress", label: "In progress" };
  if (status === "Processing") return { value: "under_review", label: "Under review" };
  // Closure is only available inside the readiness-gated case workspace.
  if (status === "Review") return null;
  return null;
}

const statusOptions: Array<"All" | CaseStatus> = ["All", "Active", "Processing", "Review", "Closed"];

export function CasesLog({ onNavigate, reducedMotion }: {
  onNavigate: (path: string) => void;
  reducedMotion: boolean;
}) {
  const cases = useCaseRecords();
  const session = useInvestigatorSession();
  const sourceIsApi = session?.mode === "api";
  const investigatorName = session?.profile.displayName ?? "Demo investigator";
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<"All" | CaseStatus>("All");
  const [sort, setSort] = useState<"updated" | "name" | "evidence">("updated");
  const [creating, setCreating] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("Digital evidence review");
  const [owner, setOwner] = useState(investigatorName);
  const [formStatus, setFormStatus] = useState<CaseStatus>("Active");
  const [confirmClose, setConfirmClose] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [actionError, setActionError] = useState("");
  const [transitioningId, setTransitioningId] = useState<string | null>(null);
  const [deletingCaseId, setDeletingCaseId] = useState<string | null>(null);
  const [assigningCaseId, setAssigningCaseId] = useState<string | null>(null);
  const [assignedUsername, setAssignedUsername] = useState("");
  const [assignmentBusy, setAssignmentBusy] = useState(false);
  const [assignmentError, setAssignmentError] = useState("");
  const [caseMembers, setCaseMembers] = useState<Array<{username:string;assigned_by:string;assigned_at:string}>>([]);
  const [membersLoading, setMembersLoading] = useState(false);
  const [apiPageCases, setApiPageCases] = useState<CaseRecord[]>([]);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(25);
  const [pageTotal, setPageTotal] = useState(0);
  const [pageCount, setPageCount] = useState(0);
  const [pageLoading, setPageLoading] = useState(false);
  const [pageError, setPageError] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("create") === "1" && !sourceIsApi) {
      setCreating(true);
      window.history.replaceState({}, "", "/cases");
      return;
    }
    const editId = params.get("edit");
    if (editId) {
      const record = cases.find((item) => item.id === editId);
      if (record && !sourceIsApi) openEdit(record);
      window.history.replaceState({}, "", "/cases");
    }
  }, []);

  const openCreate = () => {
    setEditingId(null);
    setConfirmClose(false);
    setName("");
    setCategory("Digital evidence review");
    setOwner(investigatorName);
    setFormStatus("Active");
    setConfirmClose(false);
    setCreating(true);
  };

  const openEdit = (record: CaseRecord) => {
    setEditingId(record.id);
    setName(record.name);
    setCategory(record.category);
    setOwner(record.owner);
    setFormStatus(record.status);
    setConfirmClose(false);
    setCreating(true);
  };

  const filtered = useMemo(() => {
    if (sourceIsApi) return apiPageCases;
    const needle = query.trim().toLowerCase();
    return cases.filter((item) =>
      (status === "All" || item.status === status) &&
      (!needle || [item.id, item.name, item.category, item.owner].some((value) => value.toLowerCase().includes(needle))),
    ).sort((a, b) => sort === "name" ? a.name.localeCompare(b.name) : sort === "evidence" ? b.evidence - a.evidence : Date.parse(b.updatedAt) - Date.parse(a.updatedAt));
  }, [sourceIsApi, apiPageCases, cases, query, status, sort]);

  useEffect(() => {
    if (!sourceIsApi || !session?.api) return;
    let active = true;
    setPageLoading(true);
    setPageError("");
    const timer = window.setTimeout(() => {
      const apiStatus: Record<string, string> = { Active: "open", Processing: "in_progress", Review: "under_review", Closed: "closed" };
      session.api!.listCasesPage({
        page, perPage: pageSize, query, status: status === "All" ? "" : apiStatus[status],
        sort: sort === "name" ? "name" : sort === "evidence" ? "evidence" : "updated",
      }).then((result) => {
        if (!active) return;
        setApiPageCases(result.items);
        setPageTotal(result.pagination.total);
        setPageCount(result.pagination.pages);
      }).catch((error: unknown) => {
        if (!active) return;
        setPageError(error instanceof Error ? error.message : "Unable to load this case page.");
        setApiPageCases([]);
      }).finally(() => {
        if (active) setPageLoading(false);
      });
    }, 180);
    return () => { active = false; window.clearTimeout(timer); };
  }, [sourceIsApi, session?.api, page, pageSize, query, status, sort]);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleanName = name.trim();
    if (!cleanName) return;
    setFormError("");
    if (sourceIsApi) {
      if (!session?.api) return;
      setSaving(true);
      try {
        if (editingId) {
          await session.api.updateCase(editingId, { title: cleanName, description: category });
          await refreshSessionData();
          setCreating(false);
          setEditingId(null);
        } else {
          const created = await session.api.createCase(cleanName, category);
          await refreshSessionData();
          setCreating(false);
          setName("");
          onNavigate("/cases/" + encodeURIComponent(created.id) + "/overview");
        }
      } catch (error) {
        setFormError(error instanceof Error ? error.message : "The Flask API could not save this case.");
      } finally {
        setSaving(false);
      }
      return;
    }
    const currentRecord = editingId ? cases.find((item) => item.id === editingId) : undefined;
    if (editingId && currentRecord && currentRecord.status !== "Closed" && formStatus === "Closed" && !confirmClose) {
      setConfirmClose(true);
      return;
    }
    const updatedAt = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric" }).format(new Date());
    let updated: CaseRecord[];
    let savedId: string;
    if (editingId) {
      savedId = editingId;
      updated = cases.map((item) => item.id === editingId
        ? { ...item, name: cleanName, category, owner, status: formStatus, updatedAt }
        : item);
    } else {
      savedId = nextDemoCaseId(cases);
      const next: CaseRecord = { id: savedId, name: cleanName, category, owner, evidence: 0, status: formStatus, updatedAt, source: "demo" };
      updated = [next, ...cases];
    }
    saveCases(updated);
    setCreating(false);
    setEditingId(null);
    setName("");
    onNavigate("/cases/" + encodeURIComponent(savedId) + "/overview");
  };


  const transitionCase = async (record: CaseRecord) => {
    const next = nextApiCaseStatus(record.status);
    if (!session?.api || !next || transitioningId) return;
    setTransitioningId(record.id);
    setActionError("");
    try {
      await session.api.changeCaseStatus(record.id, next.value);
      await refreshSessionData();
      const refreshed = await session.api.listCasesPage({
        page, perPage: pageSize, query,
        status: status === "All" ? "" : ({ Active: "open", Processing: "in_progress", Review: "under_review", Closed: "closed" } as Record<string, string>)[status],
        sort,
      });
      setApiPageCases(refreshed.items);
      setPageTotal(refreshed.pagination.total);
      setPageCount(refreshed.pagination.pages);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "The case status could not be updated.");
    } finally {
      setTransitioningId(null);
    }
  };

  const deleteCase = async (record: CaseRecord) => {
    if (!session?.api || session.profile.role !== "admin" || deletingCaseId) return;
    if (!window.confirm("Withdraw case " + record.id + " from active use? Evidence, reports and custody history will be retained for audit.")) return;
    setDeletingCaseId(record.id); setActionError("");
    try {
      await session.api.deleteCase(record.id);
      await refreshSessionData();
      const refreshed = await session.api.listCasesPage({ page, perPage: pageSize, query, status: status === "All" ? "" : ({ Active: "open", Processing: "in_progress", Review: "under_review", Closed: "closed" } as Record<string, string>)[status], sort });
      setApiPageCases(refreshed.items); setPageTotal(refreshed.pagination.total); setPageCount(refreshed.pagination.pages);
      if (!refreshed.items.length && page > 1) setPage((value) => Math.max(1, value - 1));
    } catch (error) { setActionError(error instanceof Error ? error.message : "The case could not be withdrawn."); }
    finally { setDeletingCaseId(null); }
  };

  const openAssignment = async (caseId: string) => {
    if (!session?.api || session.profile.role !== "admin") return;
    if (assigningCaseId === caseId) {
      setAssigningCaseId(null);
      return;
    }
    setAssigningCaseId(caseId);
    setAssignedUsername("");
    setAssignmentError("");
    setMembersLoading(true);
    try {
      const result = await session.api.listCaseMembers(caseId);
      setCaseMembers(result.items);
    } catch (error) {
      setAssignmentError(error instanceof Error ? error.message : "Unable to load assigned investigators.");
      setCaseMembers([]);
    } finally {
      setMembersLoading(false);
    }
  };

  const removeMember = async (caseId: string, username: string) => {
    if (!session?.api || session.profile.role !== "admin" || assignmentBusy) return;
    setAssignmentBusy(true);
    setAssignmentError("");
    try {
      await session.api.removeCaseMember(caseId, username);
      const result = await session.api.listCaseMembers(caseId);
      setCaseMembers(result.items);
    } catch (error) {
      setAssignmentError(error instanceof Error ? error.message : "The investigator could not be removed.");
    } finally {
      setAssignmentBusy(false);
    }
  };

  const assignCase = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const username = assignedUsername.trim();
    if (!session?.api || session.profile.role !== "admin" || !assigningCaseId || !username || assignmentBusy) return;
    setAssignmentBusy(true);
    setAssignmentError("");
    try {
      await session.api.assignCaseMember(assigningCaseId, username);
      const members = await session.api.listCaseMembers(assigningCaseId);
      setCaseMembers(members.items);
      setAssignedUsername("");
    } catch (error) {
      setAssignmentError(error instanceof Error ? error.message : "The investigator could not be assigned.");
    } finally {
      setAssignmentBusy(false);
    }
  };

  useEffect(() => { setPage(1); }, [query, status, sort]);

  const statusClass = (value: CaseStatus) => "case-status-chip case-status-" + value.toLowerCase();

  return (
    <motion.div className="cases-log-page" initial={reducedMotion ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={reducedMotion ? { duration: 0 } : { duration: .42, ease: [0.2, .8, .2, 1] }}>
      <header className="page-heading">
        <div><div className="eyebrow"><span className="eyebrow-line" /> INVESTIGATION REGISTER <span className="eyebrow-index">/ 002</span></div><h1>Cases <span>log.</span></h1><p className="page-subtitle">Every investigation, one controlled register. Open a case to enter its own workspace.</p></div>
        <div className="heading-actions"><span className="sync-label"><span className="sync-dot" /> {sourceIsApi ? "CONNECTED API · SERVER RECORDS" : "LOCAL DEMO DATA"}</span><button className="button-primary" onClick={openCreate}><Plus size={16} /> New case <span className="button-shortcut">↗</span></button></div>
      </header>

      <div className="investigator-banner cases-log-banner"><div className="investigator-banner-mark"><FolderKanban size={18} /></div><div><strong>Multi-case register</strong><span>{sourceIsApi ? "Cases are loaded from the authenticated Flask API. Create, edit metadata, permitted lifecycle transitions and administrator-controlled investigator assignment are server-backed." : "Case records are shared across the demo dashboard, case log and workspaces in this browser session."}</span></div><span className="investigator-banner-code">REGISTER / ALL</span></div>

      <section className="investigator-metrics cases-summary" aria-label="Case register summary">
        <article className="investigator-metric metric-cyan"><div><span>TOTAL CASES</span><FolderKanban size={16}/></div><strong>{String(cases.length).padStart(2,"0")}</strong><small>{sourceIsApi ? "Server records" : "Local demo records"}</small></article>
        <article className="investigator-metric"><div><span>ACTIVE</span><ArrowUpRight size={16}/></div><strong>{String(cases.filter(x=>x.status==="Active").length).padStart(2,"0")}</strong><small>Open investigations</small></article>
        <article className="investigator-metric metric-amber"><div><span>IN REVIEW</span><Filter size={16}/></div><strong>{String(cases.filter(x=>x.status==="Review").length).padStart(2,"0")}</strong><small>Need investigator attention</small></article>
        <article className="investigator-metric"><div><span>REGISTERED EVIDENCE</span><FolderKanban size={16}/></div><strong>{String(cases.reduce((sum,x)=>sum+x.evidence,0)).padStart(2,"0")}</strong><small>{sourceIsApi ? "Server evidence register" : "Sample counts only"}</small></article>
      </section>

      {actionError && <p className="login-error" role="alert">{actionError}</p>}
      <section className="panel cases-register-panel">
        <div className="panel-header"><div><div className="panel-kicker">CASE DIRECTORY <span>02.01</span></div><h2>All investigations</h2></div><span className="module-record-count">{filtered.length} / {cases.length} RECORDS</span></div>
        <div className="cases-register-toolbar">
          <label className="module-search"><Search size={15}/><input aria-label="Search cases" placeholder="Search case ID, title, category or owner" value={query} onChange={e=>setQuery(e.target.value)}/></label>
          <label className="module-select"><Filter size={14}/><select aria-label="Filter cases by status" value={status} onChange={e=>setStatus(e.target.value as "All"|CaseStatus)}>{statusOptions.map(x=><option key={x}>{x}</option>)}</select><ChevronDown size={13}/></label>
          <label className="module-select"><span className="module-kicker">SORT</span><select aria-label="Sort cases" value={sort} onChange={e=>setSort(e.target.value as typeof sort)}><option value="updated">Recently updated</option><option value="name">Case name</option><option value="evidence">Evidence count</option></select><ChevronDown size={13}/></label>
        </div>
        {pageError && <p className="login-error" role="alert">{pageError}</p>}\n        <div className="cases-card-list" aria-busy={pageLoading}>
          {filtered.map((item,index)=>(
            <motion.article key={item.id} className="cases-directory-row" initial={reducedMotion?false:{opacity:0,y:10}} animate={{opacity:1,y:0}} transition={{delay:reducedMotion?0:index*.035}}>
              <button className="cases-directory-open" onClick={()=>onNavigate("/cases/"+encodeURIComponent(item.id)+"/overview")} aria-label={`Open ${item.name}, case ${item.id}`}>
                <span className="cases-directory-symbol"><FolderKanban size={17}/></span>
                <span className="cases-directory-main"><strong>{item.name}</strong><small>{item.id} <i/> {item.category}</small></span>
                <span className="cases-directory-owner"><small>INVESTIGATOR</small><strong>{item.owner}</strong></span>
                <span className="cases-directory-evidence"><strong>{String(item.evidence).padStart(2,"0")}</strong><small>EVIDENCE</small></span>
                <span className={statusClass(item.status)}>{item.status}</span>
                <ChevronRight size={16}/>
              </button>
              <div className="cases-directory-actions">
                {sourceIsApi ? <>
                  <button className="cases-directory-edit" onClick={()=>openEdit(item)} aria-label={`Edit ${item.name}`} title="Edit case metadata"><Pencil size={14}/></button>
                  {(() => { const next = nextApiCaseStatus(item.status); return next ? <button className="cases-directory-edit" disabled={transitioningId !== null} onClick={() => void transitionCase(item)} aria-label={"Move " + item.name + " to " + next.label} title={"Move to " + next.label}>{transitioningId === item.id ? "…" : <ArrowUpRight size={14}/>}</button> : null; })()}
                  {session?.profile.role === "admin" && <><button className="cases-directory-edit" onClick={()=>void openAssignment(item.id)} aria-label={`Assign investigator to ${item.name}`} title="Assign investigator">+</button><button className="cases-directory-edit" disabled={deletingCaseId !== null} onClick={()=>void deleteCase(item)} aria-label={`Delete case ${item.id}`} title="Withdraw case">{deletingCaseId===item.id?"…":"×"}</button></>}
                </> : <button className="cases-directory-edit" onClick={()=>openEdit(item)} aria-label={`Edit ${item.name}`} title="Edit demo case"><Pencil size={14}/></button>}
              </div>
              {assigningCaseId === item.id && sourceIsApi && session?.profile.role === "admin" && <div style={{display:"flex",gap:8,flexWrap:"wrap",padding:"8px 14px",width:"100%"}} aria-label="Assigned investigators">{membersLoading ? <span>Loading assigned investigators…</span> : caseMembers.length ? caseMembers.map(member=><span key={member.username} style={{display:"inline-flex",alignItems:"center",gap:8,border:"1px solid var(--line, rgba(255,255,255,.15))",borderRadius:20,padding:"5px 10px"}}>{member.username}<button type="button" className="cases-directory-edit" aria-label={"Remove " + member.username} disabled={assignmentBusy} onClick={()=>void removeMember(item.id,member.username)}>×</button></span>) : <span>No investigators assigned yet.</span>}<form onSubmit={assignCase} aria-label={`Assign investigator to ${item.name}`} style={{display:"flex",gap:8,alignItems:"center",flexWrap:"wrap",padding:"10px 14px",width:"100%"}}><label style={{display:"flex",gap:8,alignItems:"center",flex:"1 1 220px"}}><span>Username</span><input aria-label="Investigator username" autoComplete="off" maxLength={80} required value={assignedUsername} onChange={event=>setAssignedUsername(event.target.value)} placeholder="Existing TRACE-DF username"/></label><button type="submit" className="secondary-button" disabled={assignmentBusy}>{assignmentBusy?"Assigning…":"Assign"}</button><button type="button" className="secondary-button" disabled={assignmentBusy} onClick={()=>setAssigningCaseId(null)}>Cancel</button>{assignmentError && <p role="alert" className="login-error" style={{width:"100%"}}>{assignmentError}</p>}</form></div>}
            </motion.article>
          ))}
          {!filtered.length && <div className="cases-directory-empty"><FolderKanban size={22}/><strong>No cases found</strong><span>Try another search or remove the status filter.</span><button className="secondary-button" onClick={()=>{setQuery("");setStatus("All");}}>Clear filters</button></div>}
        </div>
        <div className="cases-register-foot"><span>{sourceIsApi ? "CONNECTED SERVER REGISTER · API AUTHORITATIVE" : "LOCAL BROWSER DEMO · NOT A SERVER REGISTER"}</span><span>{sourceIsApi ? "DISPLAYING " + (pageTotal ? (page - 1) * pageSize + 1 : 0) + "–" + Math.min(page * pageSize, pageTotal) + " OF " + pageTotal : "DISPLAYING " + filtered.length + " CASES"}</span></div>
        {sourceIsApi && <nav aria-label="Case register pages" className="cases-register-pagination" style={{display:"flex",justifyContent:"space-between",alignItems:"center",gap:12,padding:"14px 18px",borderTop:"1px solid var(--line, rgba(255,255,255,.1))"}}>
          <span aria-live="polite">{pageLoading ? "Loading cases…" : "Page " + page + " of " + Math.max(1,pageCount)}</span>
          <div style={{display:"flex",gap:8}}>
            <button type="button" className="secondary-button" disabled={pageLoading || page <= 1} onClick={()=>setPage(value=>Math.max(1,value-1))}>Previous</button>
            <button type="button" className="secondary-button" disabled={pageLoading || pageCount === 0 || page >= pageCount} onClick={()=>setPage(value=>Math.min(pageCount,value+1))}>Next</button>
          </div>
        </nav>}
      </section>

      {creating && <div className="module-modal-backdrop" onMouseDown={event=>{if(event.target===event.currentTarget)setCreating(false);}}><form className="module-modal" role="dialog" aria-modal="true" aria-labelledby="new-case-title" onSubmit={submit}>
        <div className="module-modal-head"><div><span className="module-kicker">{sourceIsApi ? editingId ? "CASE DETAILS / CONNECTED API" : "NEW INVESTIGATION / CONNECTED API" : editingId ? "CASE DETAILS / LOCAL DEMO" : "NEW INVESTIGATION / LOCAL DEMO"}</span><h2 id="new-case-title">{sourceIsApi ? editingId ? "Edit case on server" : "Create case on server" : editingId ? "Edit case" : "Create a case"}</h2></div><button type="button" className="icon-button" onClick={()=>setCreating(false)} aria-label="Close"><X size={17}/></button></div>
        <label>Case title<input autoFocus required maxLength={100} value={name} onChange={e=>setName(e.target.value)} placeholder="e.g. Operation Northstar"/></label>
        <label>Investigation category<select value={category} onChange={e=>setCategory(e.target.value)}><option>Digital evidence review</option><option>Endpoint investigation</option><option>Network forensics</option><option>Account compromise</option><option>Artifact examination</option></select></label>
        {!sourceIsApi && <><label>Assigned investigator<select value={owner} onChange={e=>setOwner(e.target.value)}><option>{investigatorName}</option><option>{investigatorName === "Vagisha Goyal" ? "Vaidika Rai" : "Vagisha Goyal"}</option></select></label><label>Case status<select value={formStatus} onChange={e=>setFormStatus(e.target.value as CaseStatus)}><option>Active</option><option>Processing</option><option>Review</option><option>Closed</option></select></label></>}
        <div className="module-callout"><Filter size={15}/><div><strong>{sourceIsApi ? "Server-backed case metadata." : confirmClose ? "Confirm case closure." : formStatus === "Closed" ? "This case will be marked closed." : "Browser-only demo record."}</strong><span>{sourceIsApi ? "Title and description are persisted by the Flask API and recorded in case activity. Status changes remain governed by the server transition rules." : confirmClose ? "Closing a case is a deliberate action. Confirm to set its demo status to Closed; you can reopen it later by editing its status." : editingId ? "Changes are saved only in this browser. Status edits are demonstration behaviour and do not trigger a server workflow." : "This sample case will be saved in this browser's local storage. It is not sent to a server and is not a real investigation record."}</span></div></div>
        {formError && <p className="login-error" role="alert">{formError}</p>}<div className="module-modal-actions"><button type="button" className="secondary-button" disabled={saving} onClick={()=>{setCreating(false);setConfirmClose(false);setFormError("");}}>Cancel</button>{confirmClose && <button type="button" className="secondary-button" onClick={()=>{setConfirmClose(false);setFormStatus(cases.find((item)=>item.id===editingId)?.status ?? "Active");}}>Keep open</button>}<button type="submit" className="button-primary" disabled={saving}>{saving ? "Saving…" : sourceIsApi ? editingId ? "Save changes" : "Create on server" : confirmClose ? "Confirm closure" : editingId ? "Save changes" : "Create demo case"}</button></div>
      </form></div>}
    </motion.div>
  );
}
