import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  ExternalLink,
  GitCompare,
  Globe,
  Network,
  Search,
  Sparkles,
  Volume2,
  X,
} from 'lucide-react';
import { api, ApiError } from '../api';
import { Layout } from '../components/Layout';
import { Badge } from '../components/Badge';
import { KnowledgeGraph } from '../components/KnowledgeGraph';
import { NarrationPlayer } from '../components/NarrationPlayer';
import { ProvenanceStamp } from '../components/ProvenanceStamp';
import { Modal } from '../components/Modal';
import type { GraphEdge, GraphNode, HistoricalCase } from '../types';

type Mode = 'research' | 'graph' | 'compare';

export function HistoricalIntelPage() {
  const [mode, setMode] = useState<Mode>('research');
  const [searchInput, setSearchInput] = useState('');
  const [activeQuery, setActiveQuery] = useState('');
  const [countryFilter, setCountryFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [sortBy, setSortBy] = useState<'india_first' | 'relevance' | 'date'>('india_first');
  const [facets, setFacets] = useState<{ countries: string[]; categories: string[] }>({ countries: [], categories: [] });

  const [cases, setCases] = useState<HistoricalCase[]>([]);
  const [totalCases, setTotalCases] = useState(0);
  const [nodes, setNodes] = useState<GraphNode[]>([]);
  const [edges, setEdges] = useState<GraphEdge[]>([]);
  const [loading, setLoading] = useState(true);
  const [discovering, setDiscovering] = useState(false);
  const [error, setError] = useState('');
  const [notes, setNotes] = useState<string[]>([]);

  const [selectedCase, setSelectedCase] = useState<HistoricalCase | null>(null);
  const [connectedCases, setConnectedCases] = useState<HistoricalCase[]>([]);
  const [narrative, setNarrative] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareResult, setCompareResult] = useState<{
    cases: HistoricalCase[];
    comparison: { shared_entities: string[]; shared_keywords: string[]; same_country: boolean; same_category: boolean };
  } | null>(null);

  const reqSeqRef = useRef(0);

  const loadAll = useCallback(
    async (
      query = '',
      opts?: { country?: string; category?: string; sort?: 'india_first' | 'relevance' | 'date'; limit?: number },
    ) => {
      const seq = ++reqSeqRef.current;
      const cleanQ = query.trim();
      const ctry = opts?.country ?? countryFilter;
      const cat = opts?.category ?? categoryFilter;
      const sort = opts?.sort ?? sortBy;
      const limit = opts?.limit ?? 48;

      setLoading(true);
      setError('');
      try {
        const params = new URLSearchParams();
        if (cleanQ) params.set('q', cleanQ);
        if (ctry) params.set('country', ctry);
        if (cat) params.set('category', cat);
        params.set('sort', sort);
        params.set('limit', String(limit));

        const gParams = new URLSearchParams();
        if (cleanQ) gParams.set('q', cleanQ);
        if (ctry) gParams.set('country', ctry);
        if (cat) gParams.set('category', cat);

        const [cRes, gRes] = await Promise.all([
          api.get<{ cases: HistoricalCase[]; total: number; facets?: { countries: string[]; categories: string[] } }>(
            `/api/historical/cases?${params.toString()}`,
          ),
          api.get<{ nodes: GraphNode[]; edges: GraphEdge[] }>(
            `/api/historical/graph?${gParams.toString()}`,
          ),
        ]);
        if (seq !== reqSeqRef.current) return;
        setCases(cRes.cases);
        setTotalCases(cRes.total);
        if (cRes.facets) setFacets(cRes.facets);
        setNodes(gRes.nodes);
        setEdges(gRes.edges);
        setActiveQuery(cleanQ);
      } catch (err) {
        if (seq !== reqSeqRef.current) return;
        setError(err instanceof ApiError ? err.message : 'Unable to load historical intelligence.');
      } finally {
        if (seq === reqSeqRef.current) setLoading(false);
      }
    },
    [countryFilter, categoryFilter, sortBy],
  );

  useEffect(() => {
    loadAll('', { country: '', category: '', sort: 'india_first' });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleClearSearch = () => {
    setSearchInput('');
    setCountryFilter('');
    setCategoryFilter('');
    setNotes([]);
    setSelectedNodeId(null);
    loadAll('', { country: '', category: '', sort: sortBy });
  };

  const handleDiscover = async (e: FormEvent) => {
    e.preventDefault();
    const q = searchInput.trim();
    if (q.length < 3) {
      setError('Enter at least 3 characters (case name, location, person, or incident keyword).');
      return;
    }
    setDiscovering(true);
    setError('');
    setNotes([]);
    setSelectedNodeId(null);
    try {
      const res = await api.post<{ count: number; notes: string[] }>('/api/historical/discover', {
        query: q,
        limit: 16,
      });
      setNotes(res.notes || []);
      await loadAll(q, { country: countryFilter, category: categoryFilter, sort: sortBy });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'RAG discovery failed.');
    } finally {
      setDiscovering(false);
    }
  };

  const openProfile = async (id: string) => {
    setSelectedNodeId(id);
    setNarrative(null);
    try {
      const res = await api.get<{ case: HistoricalCase; connected_cases: HistoricalCase[] }>(`/api/historical/cases/${id}`);
      setSelectedCase(res.case);
      setConnectedCases(res.connected_cases);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to open historical case profile.');
    }
  };

  const closeProfile = () => {
    setSelectedCase(null);
    setNarrative(null);
    setSelectedNodeId(null);
  };

  const handleNarrate = async (id: string) => {
    try {
      const res = await api.get<{ narrative: string }>(`/api/historical/cases/${id}/narrate`);
      setNarrative(res.narrative);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to generate narration.');
    }
  };

  const toggleCompare = (id: string) => {
    setCompareIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : prev.length >= 4 ? prev : [...prev, id]));
  };

  const runCompare = async () => {
    if (compareIds.length < 2) return;
    try {
      const res = await api.post<{
        cases: HistoricalCase[];
        comparison: { shared_entities: string[]; shared_keywords: string[]; same_country: boolean; same_category: boolean };
      }>('/api/historical/compare', { case_ids: compareIds });
      setCompareResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Comparison failed.');
    }
  };

  return (
    <Layout>
      <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-[#E7D8C2]">
            Historical Case Intelligence
          </h1>
          <p className="mt-1 text-sm text-[#B0A4A9]">
            India-first &amp; worldwide public-source retrieval with interconnected case graph — isolated from active evidence.
          </p>
        </div>

        <div className="flex gap-1 rounded-xl border border-[#332D35] bg-[#19161A] p-1">
          {([
            { key: 'research', label: `Research (${totalCases})`, icon: Globe },
            { key: 'graph', label: 'Knowledge Graph', icon: Network },
            { key: 'compare', label: `Compare (${compareIds.length})`, icon: GitCompare },
          ] as const).map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              onClick={() => setMode(key)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-medium transition ${
                mode === key ? 'bg-[#221E24] text-[#C78761]' : 'text-[#B0A4A9] hover:text-[#E7D8C2]'
              }`}
            >
              <Icon className="h-4 w-4" /> {label}
            </button>
          ))}
        </div>
      </div>

      {/* Discovery & Filters */}
      <div className="mb-6 space-y-3 rounded-2xl border border-[#332D35] bg-[#19161A] p-4">
        <form onSubmit={handleDiscover} className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#B0A4A9]" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search case name, person, organization, Indian city/state, country, or keywords..."
              className="w-full rounded-xl border border-[#332D35] bg-[#121013] py-2.5 pl-10 pr-10 text-sm text-[#E7D8C2] placeholder-[#7B6F75] outline-none focus:border-[#C78761]"
            />
            {searchInput && (
              <button type="button" onClick={handleClearSearch} className="absolute right-3 top-1/2 -translate-y-1/2 rounded p-1 text-[#B0A4A9] hover:text-[#E7D8C2]" aria-label="Clear search">
                <X className="h-4 w-4" />
              </button>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => loadAll(searchInput)} className="rounded-xl border border-[#332D35] bg-[#221E24] px-4 py-2.5 text-sm font-medium text-[#E7D8C2] hover:border-[#C78761]/60">
              Filter Archive
            </button>
            {(activeQuery || countryFilter || categoryFilter) && (
              <button type="button" onClick={handleClearSearch} className="rounded-xl border border-[#332D35] bg-[#121013] px-3.5 py-2.5 text-sm text-[#B0A4A9] hover:text-[#E7D8C2]">
                Reset
              </button>
            )}
            <button type="submit" disabled={discovering} className="inline-flex items-center gap-2 rounded-xl bg-[#C78761] px-5 py-2.5 text-sm font-semibold text-[#121013] hover:bg-[#D49772] disabled:opacity-60">
              <Sparkles className={`h-4 w-4 ${discovering ? 'animate-pulse' : ''}`} />
              {discovering ? 'Discovering...' : 'Discover via RAG'}
            </button>
          </div>
        </form>

        <div className="flex flex-wrap items-center gap-3 border-t border-[#332D35]/70 pt-3 text-xs">
          <select
            value={countryFilter}
            onChange={(e) => {
              setCountryFilter(e.target.value);
              loadAll(searchInput, { country: e.target.value });
            }}
            className="rounded-lg border border-[#332D35] bg-[#121013] px-3 py-1.5 text-[#E7D8C2] outline-none focus:border-[#C78761]"
          >
            <option value="">All Countries / Regions</option>
            {facets.countries.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>

          <select
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              loadAll(searchInput, { category: e.target.value });
            }}
            className="rounded-lg border border-[#332D35] bg-[#121013] px-3 py-1.5 text-[#E7D8C2] outline-none focus:border-[#C78761]"
          >
            <option value="">All Incident Categories</option>
            {facets.categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>

          <select
            value={sortBy}
            onChange={(e) => {
              const v = e.target.value as 'india_first' | 'relevance' | 'date';
              setSortBy(v);
              loadAll(searchInput, { sort: v });
            }}
            className="rounded-lg border border-[#332D35] bg-[#121013] px-3 py-1.5 text-[#E7D8C2] outline-none focus:border-[#C78761]"
          >
            <option value="india_first">Sort: India &amp; Subcontinent First</option>
            <option value="relevance">Sort: Global Relevance</option>
            <option value="date">Sort: Most Recent Date</option>
          </select>
        </div>
      </div>

      {error && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-[#B77F7A]/45 bg-[#B77F7A]/15 px-4 py-3 text-sm text-[#D8A8A3]">
          <AlertCircle className="h-4 w-4 shrink-0" /> {error}
        </div>
      )}
      {notes.length > 0 && (
        <div className="mb-4 rounded-xl border border-[#729D94]/40 bg-[#729D94]/12 px-4 py-3 text-xs text-[#9BC4BC]">
          {notes.map((n, i) => <div key={i}>{n}</div>)}
        </div>
      )}

      <AnimatePresence mode="wait">
        {mode === 'research' && (
          <motion.div key="research" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.2 }}>
            {loading ? (
              <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
                {[1, 2, 3, 4, 5, 6].map((n) => (
                  <div key={n} className="h-56 animate-pulse rounded-2xl border border-[#332D35] bg-[#19161A] p-5" />
                ))}
              </div>
            ) : cases.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-[#332D35] bg-[#19161A] px-6 py-16 text-center">
                <Globe className="mx-auto mb-3 h-8 w-8 text-[#9B8196]" />
                <h3 className="font-display text-xl font-semibold text-[#E7D8C2]">
                  {activeQuery ? `No cases found matching "${activeQuery}"` : 'No historical cases retrieved yet'}
                </h3>
                <p className="mx-auto mt-1.5 max-w-md text-sm text-[#B0A4A9]">
                  Enter a topic, Indian city/state, case name, or keyword above and click <strong>Discover via RAG</strong> to retrieve real cases from public sources.
                </p>
              </div>
            ) : (
              <>
                <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
                  {cases.map((hc, idx) => {
                    const checked = compareIds.includes(hc.id);
                    const primarySource = hc.sources?.[0];
                    const isIndia = (hc.country || '').toLowerCase() === 'india';
                    return (
                      <motion.div
                        key={hc.id}
                        initial={{ opacity: 0, y: 12 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.22, delay: Math.min(idx * 0.025, 0.3) }}
                        className="flex flex-col justify-between rounded-2xl border border-[#332D35] bg-[#19161A] p-5 transition hover:border-[#C78761]/60"
                      >
                        <div>
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap gap-1.5">
                              {isIndia && <Badge variant="indigo">India</Badge>}
                              <Badge variant="blue">{hc.incident_category}</Badge>
                            </div>
                            <span className="text-xs text-[#B0A4A9]">
                              {hc.country}{hc.event_date ? ` · ${hc.event_date}` : ''}
                            </span>
                          </div>
                          <h3 className="font-display mt-3 text-lg font-semibold leading-snug text-[#E7D8C2]">{hc.title}</h3>
                          <p className="mt-2 line-clamp-3 text-sm text-[#B0A4A9]">{hc.short_description}</p>
                          {primarySource && (
                            <div className="mt-3">
                              <ProvenanceStamp
                                mode="intelligence"
                                sourceName={primarySource.title}
                                sourceUrl={primarySource.url}
                                publicationDate={hc.publication_date || primarySource.publication_date}
                                retrievedAt={hc.retrieved_at || primarySource.retrieved_at}
                                informationType={hc.information_type}
                                compact
                              />
                            </div>
                          )}
                        </div>
                        <div className="mt-4 flex items-center justify-between border-t border-[#332D35]/80 pt-3">
                          <label className="flex cursor-pointer items-center gap-1.5 text-xs text-[#B0A4A9]">
                            <input type="checkbox" checked={checked} onChange={() => toggleCompare(hc.id)} className="rounded border-[#332D35] bg-[#121013]" />
                            Compare
                          </label>
                          <button onClick={() => openProfile(hc.id)} className="text-xs font-semibold text-[#C78761] hover:underline">
                            Open Profile →
                          </button>
                        </div>
                      </motion.div>
                    );
                  })}
                </div>
                {cases.length < totalCases && (
                  <div className="mt-6 text-center">
                    <button
                      onClick={() => loadAll(searchInput, { limit: Math.min(cases.length + 30, 100) })}
                      className="rounded-xl border border-[#332D35] bg-[#221E24] px-6 py-2.5 text-sm font-medium text-[#E7D8C2] hover:border-[#C78761]"
                    >
                      Load More Cases ({cases.length} of {totalCases})
                    </button>
                  </div>
                )}
              </>
            )}
          </motion.div>
        )}

        {mode === 'graph' && (
          <motion.div key="graph" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.2 }}>
            {loading ? (
              <div className="flex h-[540px] items-center justify-center rounded-2xl border border-[#332D35] bg-[#19161A] text-sm text-[#B0A4A9]">
                Rebuilding knowledge graph...
              </div>
            ) : (
              <KnowledgeGraph nodes={nodes} edges={edges} selectedId={selectedNodeId} queryLabel={activeQuery} onSelectNode={(n) => openProfile(n.id)} />
            )}
          </motion.div>
        )}

        {mode === 'compare' && (
          <motion.div key="compare" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.2 }} className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#332D35] bg-[#19161A] p-5">
              <div className="text-sm text-[#B0A4A9]">
                Selected <strong className="text-[#E7D8C2]">{compareIds.length}</strong> case(s) for comparison (select 2–4 in Research mode).
              </div>
              <button onClick={runCompare} disabled={compareIds.length < 2} className="rounded-xl bg-[#C78761] px-5 py-2 text-sm font-semibold text-[#121013] disabled:opacity-50">
                Compare Selected
              </button>
            </div>
            {compareResult && (
              <div className="space-y-4">
                <div className="rounded-xl border border-[#332D35] bg-[#19161A] p-5 text-sm">
                  <div className="flex flex-wrap gap-3">
                    <Badge variant={compareResult.comparison.same_category ? 'emerald' : 'slate'}>Same Category: {compareResult.comparison.same_category ? 'Yes' : 'No'}</Badge>
                    <Badge variant={compareResult.comparison.same_country ? 'emerald' : 'slate'}>Same Country: {compareResult.comparison.same_country ? 'Yes' : 'No'}</Badge>
                  </div>
                  {compareResult.comparison.shared_entities.length > 0 && (
                    <p className="mt-3 text-[#E7D8C2]"><strong>Shared entities:</strong> {compareResult.comparison.shared_entities.join(', ')}</p>
                  )}
                  {compareResult.comparison.shared_keywords.length > 0 && (
                    <p className="mt-1 text-[#B0A4A9]"><strong>Shared keywords:</strong> {compareResult.comparison.shared_keywords.join(', ')}</p>
                  )}
                </div>
                <div className="grid gap-4 md:grid-cols-2">
                  {compareResult.cases.map((hc) => (
                    <div key={hc.id} className="space-y-2 rounded-2xl border border-[#332D35] bg-[#19161A] p-5 text-sm">
                      <h3 className="font-display text-lg font-semibold text-[#E7D8C2]">{hc.title}</h3>
                      <div className="text-xs text-[#C78761]">{hc.country} · {hc.continent} · {hc.incident_category}{hc.event_date ? ` · ${hc.event_date}` : ''}</div>
                      <p className="text-[#B0A4A9]">{hc.short_description}</p>
                      {hc.outcome && <p className="text-xs text-[#E7D8C2]"><strong>Outcome:</strong> {hc.outcome}</p>}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>

      <Modal open={Boolean(selectedCase)} title={selectedCase?.title || 'Historical Case Profile'} onClose={closeProfile} maxWidth="max-w-3xl">
        {selectedCase && (
          <div className="max-h-[74vh] space-y-5 overflow-y-auto pr-1 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-2">
                <Badge variant="blue">{selectedCase.incident_category}</Badge>
                <Badge variant="slate">{selectedCase.country} · {selectedCase.continent}</Badge>
                {selectedCase.event_date && <Badge variant="amber">{selectedCase.event_date}</Badge>}
              </div>
              <button onClick={() => handleNarrate(selectedCase.id)} className="inline-flex items-center gap-1.5 rounded-lg bg-[#C78761] px-3 py-1.5 text-xs font-semibold text-[#121013] hover:bg-[#D49772]">
                <Volume2 className="h-3.5 w-3.5" /> Narrate Case
              </button>
            </div>
            {selectedCase.sources?.[0] && (
              <ProvenanceStamp mode="intelligence" sourceName={selectedCase.sources[0].title} sourceUrl={selectedCase.sources[0].url} publicationDate={selectedCase.publication_date} retrievedAt={selectedCase.retrieved_at} informationType={selectedCase.information_type} />
            )}
            {narrative && <NarrationPlayer text={narrative} title={selectedCase.title} />}
            <div>
              <h4 className="font-display text-base font-semibold text-[#E7D8C2]">Background</h4>
              <p className="mt-1 whitespace-pre-line text-[#D8CBB8]">{selectedCase.background || selectedCase.short_description}</p>
            </div>
            {selectedCase.people_entities.length > 0 && (
              <div>
                <h4 className="font-display text-base font-semibold text-[#E7D8C2]">Important People &amp; Entities</h4>
                <div className="mt-2 flex flex-wrap gap-1.5">{selectedCase.people_entities.map((p, i) => <Badge key={i} variant="slate">{p}</Badge>)}</div>
              </div>
            )}
            {selectedCase.timeline.length > 0 && (
              <div>
                <h4 className="font-display mb-2 text-base font-semibold text-[#E7D8C2]">Chronological Timeline</h4>
                <div className="space-y-2 border-l-2 border-[#C78761]/45 pl-4">
                  {selectedCase.timeline.map((t, i) => (
                    <div key={i}>
                      <span className="font-mono text-xs font-semibold text-[#D4AE75]">{t.date}</span>
                      <p className="text-xs text-[#D8CBB8]">{t.event}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {selectedCase.outcome && (
              <div>
                <h4 className="font-display text-base font-semibold text-[#E7D8C2]">Documented Outcome</h4>
                <p className="mt-1 text-[#D8CBB8]">{selectedCase.outcome}</p>
              </div>
            )}
            {connectedCases.length > 0 && (
              <div>
                <h4 className="font-display mb-2 text-base font-semibold text-[#E7D8C2]">Connected Cases</h4>
                <div className="flex flex-wrap gap-2">
                  {connectedCases.map((cc) => (
                    <button key={cc.id} onClick={() => openProfile(cc.id)} className="rounded-lg border border-[#332D35] bg-[#221E24] px-3 py-1.5 text-xs text-[#729D94] hover:border-[#C78761]">
                      {cc.title}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {selectedCase.sources.length > 0 && (
              <div className="border-t border-[#332D35] pt-3">
                <h4 className="mb-1.5 text-xs font-semibold uppercase text-[#B0A4A9]">Original Source References</h4>
                <ul className="space-y-1">
                  {selectedCase.sources.map((s, i) => (
                    <li key={i}>
                      <a href={s.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs font-medium text-[#729D94] hover:underline">
                        {s.title} <ExternalLink className="h-3 w-3" />
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </Modal>
    </Layout>
  );
}
