import { useMemo, useState, type WheelEvent, type MouseEvent } from 'react';
import { motion } from 'framer-motion';
import { Maximize2, ZoomIn, ZoomOut } from 'lucide-react';
import type { GraphEdge, GraphNode } from '../types';

interface KnowledgeGraphProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selectedId?: string | null;
  onSelectNode: (node: GraphNode) => void;
  queryLabel?: string;
}

const EDGE_COLORS: Record<string, string> = {
  shared_entity: '#9B8196',
  geographical: '#729D94',
  category: '#A4B092',
  investigative_pattern: '#D4AE75',
};

const NODE_COLORS = ['#729D94', '#C78761', '#9B8196', '#A4B092', '#8A6B5C', '#5C7B7A'];

export function KnowledgeGraph({ nodes, edges, selectedId, onSelectNode, queryLabel }: KnowledgeGraphProps) {
  const [scale, setScale] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [dragStart, setDragStart] = useState({ x: 0, y: 0 });
  const [hoveredNode, setHoveredNode] = useState<GraphNode | null>(null);

  const width = 1200;

  const uniqueNodes = useMemo(() => {
    const seen = new Set<string>();
    return nodes.filter((n) => {
      if (!n?.id || seen.has(n.id)) return false;
      seen.add(n.id);
      return true;
    });
  }, [nodes]);

  // A spaced grid keeps every case node independently visible and clickable.
  // Relationships are still drawn from the real edge data below.
  const columns = Math.min(4, Math.max(1, uniqueNodes.length));
  const rows = Math.max(1, Math.ceil(uniqueNodes.length / columns));
  const height = Math.max(590, rows * 155 + 130);

  const positions = useMemo(() => {
    const map = new Map<string, { x: number; y: number }>();
    const count = uniqueNodes.length;
    if (count === 0) return map;

    const columnCount = Math.min(4, count);
    const rowCount = Math.ceil(count / columnCount);
    const horizontalGap = width / (columnCount + 1);
    const verticalGap = (height - 100) / (rowCount + 1);

    uniqueNodes.forEach((node, index) => {
      const column = index % columnCount;
      const row = Math.floor(index / columnCount);
      map.set(node.id, {
        x: horizontalGap * (column + 1),
        y: 50 + verticalGap * (row + 1),
      });
    });
    return map;
  }, [uniqueNodes, height]);

  const validEdges = useMemo(
    () => edges.filter((e) => positions.has(e.source) && positions.has(e.target)),
    [edges, positions],
  );

  const activeId = hoveredNode?.id || selectedId || null;
  const connectedIds = useMemo(() => {
    if (!activeId) return null;
    const set = new Set<string>([activeId]);
    validEdges.forEach((e) => {
      if (e.source === activeId) set.add(e.target);
      if (e.target === activeId) set.add(e.source);
    });
    return set;
  }, [activeId, validEdges]);

  const categoryColor = (cat: string) => {
    let hash = 0;
    for (let i = 0; i < cat.length; i++) hash = cat.charCodeAt(i) + ((hash << 5) - hash);
    return NODE_COLORS[Math.abs(hash) % NODE_COLORS.length];
  };

  const handleWheel = (e: WheelEvent<SVGSVGElement>) => {
    e.preventDefault();
    setScale((s) => Math.max(0.45, Math.min(2.6, s * (e.deltaY > 0 ? 0.9 : 1.1))));
  };

  const handleMouseDown = (e: MouseEvent<SVGSVGElement>) => {
    setDragging(true);
    setDragStart({ x: e.clientX - offset.x, y: e.clientY - offset.y });
  };

  const handleMouseMove = (e: MouseEvent<SVGSVGElement>) => {
    if (!dragging) return;
    setOffset({ x: e.clientX - dragStart.x, y: e.clientY - dragStart.y });
  };

  const handleMouseUp = () => setDragging(false);

  const resetView = () => {
    setScale(1);
    setOffset({ x: 0, y: 0 });
  };

  if (uniqueNodes.length === 0) {
    return (
      <div className="flex h-[420px] items-center justify-center rounded-2xl border border-dashed border-[#332D35] bg-[#19161A] text-center">
        <div className="max-w-md px-6">
          <p className="font-display text-lg font-semibold text-[#E7D8C2]">
            {queryLabel ? `No historical cases matched "${queryLabel}"` : 'No historical cases in the graph yet'}
          </p>
          <p className="mt-1.5 text-sm text-[#B0A4A9]">
            {queryLabel
              ? 'Try clearing the search or clicking Discover via RAG to retrieve real public case records.'
              : 'Use Discover via RAG above to retrieve real historical investigations (India-first & worldwide).'}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="relative overflow-hidden rounded-2xl border border-[#332D35] bg-[#121013]">
      <div className="pointer-events-none absolute left-3 top-3 z-10 flex items-center gap-2 rounded-lg border border-[#332D35] bg-[#19161A]/95 px-3 py-1.5 text-xs text-[#B0A4A9] backdrop-blur">
        <span><strong className="text-[#E7D8C2]">{uniqueNodes.length}</strong> case node(s)</span>
        <span className="text-[#332D35]">|</span>
        <span><strong className="text-[#E7D8C2]">{validEdges.length}</strong> relationship(s)</span>
        {queryLabel && (
          <>
            <span className="text-[#332D35]">|</span>
            <span className="text-[#C78761]">Filtered: “{queryLabel}”</span>
          </>
        )}
      </div>

      <div className="absolute right-3 top-3 z-10 flex items-center gap-1 rounded-lg border border-[#332D35] bg-[#19161A]/95 p-1 backdrop-blur">
        <button type="button" onClick={() => setScale((s) => Math.min(2.6, s * 1.15))} className="rounded p-1.5 text-[#B0A4A9] hover:bg-[#221E24] hover:text-[#E7D8C2]" title="Zoom in">
          <ZoomIn className="h-4 w-4" />
        </button>
        <button type="button" onClick={() => setScale((s) => Math.max(0.45, s * 0.85))} className="rounded p-1.5 text-[#B0A4A9] hover:bg-[#221E24] hover:text-[#E7D8C2]" title="Zoom out">
          <ZoomOut className="h-4 w-4" />
        </button>
        <button type="button" onClick={resetView} className="rounded p-1.5 text-[#B0A4A9] hover:bg-[#221E24] hover:text-[#E7D8C2]" title="Reset view">
          <Maximize2 className="h-4 w-4" />
        </button>
      </div>

      {hoveredNode && (
        <motion.div
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          className="pointer-events-none absolute bottom-14 right-3 z-10 w-80 rounded-xl border border-[#C78761]/45 bg-[#19161A]/96 p-4 text-xs shadow-xl backdrop-blur"
        >
          <div className="font-display text-sm font-semibold text-[#E7D8C2]">{hoveredNode.title}</div>
          <div className="mt-1 text-[11px] font-medium text-[#C78761]">
            {hoveredNode.country}{hoveredNode.event_date ? ` · ${hoveredNode.event_date}` : ''} · {hoveredNode.incident_category}
          </div>
          <p className="mt-1.5 line-clamp-3 text-[11px] leading-relaxed text-[#B0A4A9]">
            {hoveredNode.short_description}
          </p>
        </motion.div>
      )}

      <div className="absolute bottom-3 left-3 z-10 flex flex-wrap gap-3 rounded-lg border border-[#332D35] bg-[#19161A]/95 px-3 py-1.5 text-xs text-[#B0A4A9] backdrop-blur">
        {Object.entries(EDGE_COLORS).map(([k, color]) => (
          <span key={k} className="inline-flex items-center gap-1.5 capitalize">
            <span className="h-2 w-4 rounded-full" style={{ backgroundColor: color }} />
            {k.replace('_', ' ')}
          </span>
        ))}
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className={`h-[560px] w-full select-none bg-[radial-gradient(#262028_1px,transparent_1px)] [background-size:24px_24px] ${dragging ? 'cursor-grabbing' : 'cursor-grab'}`}
        onWheel={handleWheel}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseUp}
      >
        <g transform={`translate(${offset.x}, ${offset.y}) translate(${width / 2}, ${height / 2}) scale(${scale}) translate(${-width / 2}, ${-height / 2})`}>
          {validEdges.map((e, idx) => {
            const p1 = positions.get(e.source)!;
            const p2 = positions.get(e.target)!;
            const isHi = activeId ? (e.source === activeId || e.target === activeId) : false;
            return (
              <motion.line
                key={e.id}
                initial={{ pathLength: 0, opacity: 0 }}
                animate={{
                  pathLength: 1,
                  opacity: activeId ? (isHi ? 0.95 : 0.1) : 0.5,
                }}
                transition={{ duration: 0.45, delay: Math.min(idx * 0.015, 0.4) }}
                x1={p1.x}
                y1={p1.y}
                x2={p2.x}
                y2={p2.y}
                stroke={EDGE_COLORS[e.relationship_type] || '#9B8196'}
                strokeWidth={isHi ? 3 : 1.5}
                strokeLinecap="round"
                style={{ pointerEvents: 'none' }}
              >
                <title>{`${e.relationship_type.replace('_', ' ')}: ${e.description}`}</title>
              </motion.line>
            );
          })}

          {uniqueNodes.map((node, idx) => {
            const pos = positions.get(node.id)!;
            const isSelected = selectedId === node.id;
            const isIndia = (node.country || '').toLowerCase() === 'india';
            const dimmed = connectedIds ? !connectedIds.has(node.id) : false;
            const fill = isSelected ? '#C78761' : isIndia ? '#C78761' : categoryColor(node.incident_category);
            return (
              <motion.g
                key={node.id}
                initial={{ opacity: 0, scale: 0.86 }}
                animate={{ opacity: dimmed ? 0.3 : 1, scale: 1 }}
                transition={{ duration: 0.3, delay: Math.min(idx * 0.025, 0.38) }}
                transform={`translate(${pos.x}, ${pos.y})`}
                className="cursor-pointer outline-none"
                role="button"
                tabIndex={0}
                aria-label={`Open case profile: ${node.title}`}
                onMouseEnter={() => setHoveredNode(node)}
                onMouseLeave={() => setHoveredNode(null)}
                onClick={(ev) => {
                  ev.stopPropagation();
                  onSelectNode(node);
                }}
                onKeyDown={(ev) => {
                  if (ev.key === 'Enter' || ev.key === ' ') {
                    ev.preventDefault();
                    onSelectNode(node);
                  }
                }}
              >
                <circle
                  r={isSelected ? 32 : isIndia ? 29 : 27}
                  fill={fill}
                  stroke={isSelected ? '#E7D8C2' : isIndia ? '#D4AE75' : '#332D35'}
                  strokeWidth={isSelected ? 3.5 : 2.5}
                />
                <circle
                  r={39}
                  fill="transparent"
                  stroke="transparent"
                  pointerEvents="all"
                />
                <text textAnchor="middle" dy="4" fill="#121013" fontSize="10" fontWeight="800">
                  {isIndia ? 'IN' : (node.country || 'GL').slice(0, 2).toUpperCase()}
                </text>
                <rect
                  x={-104}
                  y={37}
                  width={208}
                  height={44}
                  rx={8}
                  fill="#19161A"
                  stroke={isSelected ? '#C78761' : '#332D35'}
                  strokeWidth={isSelected ? 1.8 : 1}
                />
                <text textAnchor="middle" y={55} fill="#E7D8C2" fontSize="12" fontWeight="700">
                  {node.title.length > 24 ? `${node.title.slice(0, 23)}…` : node.title}
                </text>
                <text textAnchor="middle" y={72} fill="#B0A4A9" fontSize="10">
                  {node.country}{node.event_date ? ` · ${node.event_date}` : ` · ${node.continent}`}
                </text>
              </motion.g>
            );
          })}
        </g>
      </svg>
    </div>
  );
}
