import { useEffect, useRef } from 'react';
import L from 'leaflet';
import type { EvidenceCorrelation, GPSLocation } from '../types';

interface CaseMapProps {
  locations: GPSLocation[];
  correlations?: EvidenceCorrelation[];
  onSelectEvidence?: (evidenceId: string) => void;
}

export function CaseMap({ locations, correlations = [], onSelectEvidence }: CaseMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;

    if (!mapRef.current) {
      mapRef.current = L.map(containerRef.current, { scrollWheelZoom: true }).setView([20.5937, 78.9629], 4);

      // Standard OpenStreetMap raster tiles (no API key required)
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
        maxZoom: 19,
      }).addTo(mapRef.current);
    }

    const map = mapRef.current;
    const layer = L.layerGroup().addTo(map);

    if (locations.length > 0) {
      const coordsMap = new Map<string, [number, number]>();
      const bounds: [number, number][] = [];

      locations.forEach((loc) => {
        const pt: [number, number] = [loc.latitude, loc.longitude];
        coordsMap.set(loc.evidence_id, pt);
        bounds.push(pt);

        const isExtracted = loc.location_origin === 'EXTRACTED';
        const marker = L.circleMarker(pt, {
          radius: 9,
          fillColor: isExtracted ? '#C78761' : '#D4AE75',
          color: '#E7D8C2',
          weight: 2.5,
          opacity: 1,
          fillOpacity: 0.92,
        });

        const mapsUrl = loc.google_maps_url || `https://www.google.com/maps?q=${loc.latitude},${loc.longitude}`;
        const originLabel = isExtracted ? 'Extracted metadata' : 'Inferred from document text';
        const popupDiv = document.createElement('div');
        popupDiv.style.cssText = 'font-size:12.5px;color:#E7D8C2;line-height:1.45;';
        popupDiv.innerHTML = `
          <div style="font-weight:700;margin-bottom:2px;">${loc.original_filename || loc.evidence_code || 'Evidence'}</div>
          <div style="font-family:monospace;font-size:11.5px;color:#C78761;">${loc.latitude.toFixed(6)}, ${loc.longitude.toFixed(6)}</div>
          <div style="font-size:11px;color:#B0A4A9;">Origin: ${originLabel} (${loc.source_field})</div>
          ${loc.altitude !== null ? `<div style="font-size:11px;color:#B0A4A9;">Altitude: ${loc.altitude} m</div>` : ''}
          ${loc.captured_at ? `<div style="font-size:11px;color:#B0A4A9;">Captured: ${loc.captured_at}</div>` : ''}
          <div style="margin-top:8px;">
            <a href="${mapsUrl}" target="_blank" rel="noopener noreferrer" style="display:inline-block;padding:4px 9px;background:#C78761;color:#121013;border-radius:6px;font-size:11px;text-decoration:none;font-weight:700;">Open in Google Maps ↗</a>
          </div>
          <div style="font-size:10px;color:#B0A4A9;margin-top:5px;">Embedded GPS metadata does not by itself confirm an incident location.</div>
        `;
        if (onSelectEvidence) {
          const btn = document.createElement('button');
          btn.textContent = 'Evidence Details';
          btn.style.cssText = 'margin-top:5px;padding:4px 9px;background:#221E24;color:#E7D8C2;border:1px solid #332D35;border-radius:6px;font-size:11px;cursor:pointer;font-weight:600;';
          btn.onclick = () => onSelectEvidence(loc.evidence_id);
          popupDiv.appendChild(btn);
        }

        marker.bindPopup(popupDiv);
        marker.addTo(layer);
      });

      correlations
        .filter((c) => c.correlation_type === 'gps_proximity')
        .forEach((c) => {
          const pA = coordsMap.get(c.evidence_a_id);
          const pB = coordsMap.get(c.evidence_b_id);
          if (pA && pB) {
            L.polyline([pA, pB], {
              color: '#729D94',
              weight: 2.2,
              dashArray: '6 6',
              opacity: 0.85,
            }).addTo(layer);
          }
        });

      if (bounds.length === 1) {
        map.setView(bounds[0], 13);
      } else {
        map.fitBounds(bounds, { padding: [48, 48] });
      }
    }

    return () => {
      layer.clearLayers();
      map.removeLayer(layer);
    };
  }, [locations, correlations, onSelectEvidence]);

  useEffect(() => {
    return () => {
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
      }
    };
  }, []);

  return (
    <div
      ref={containerRef}
      className="tracedf-osm-map h-[460px] w-full overflow-hidden rounded-2xl border border-[#332D35] bg-[#19161A]"
    />
  );
}
