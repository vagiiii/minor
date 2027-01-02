import { useState } from 'react';
import { Check, Copy, ExternalLink, MapPin } from 'lucide-react';
import type { GPSLocation } from '../types';
import { Badge } from './Badge';

export function isValidCoord(lat: number, lon: number): boolean {
  return Number.isFinite(lat) && Number.isFinite(lon) && lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180;
}

export function GpsCoordinateCard({
  location,
  onOpenEvidence,
}: {
  location: GPSLocation;
  onOpenEvidence?: (evidenceId: string) => void;
}) {
  const [copied, setCopied] = useState(false);
  const valid = isValidCoord(location.latitude, location.longitude);
  const coordStr = `${location.latitude.toFixed(6)}, ${location.longitude.toFixed(6)}`;
  const mapsUrl =
    location.google_maps_url ||
    `https://www.google.com/maps?q=${location.latitude},${location.longitude}`;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(coordStr);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard blocked
    }
  };

  if (!valid) {
    return (
      <div className="rounded-xl border border-[#D4AE75]/40 bg-[#D4AE75]/10 p-4 text-xs text-[#D4AE75]">
        Invalid GPS coordinates rejected (latitude must be -90 to +90, longitude -180 to +180).
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-4 transition hover:border-[#C78761]/60">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          {onOpenEvidence ? (
            <button
              type="button"
              onClick={() => onOpenEvidence(location.evidence_id)}
              className="truncate text-left text-sm font-semibold text-[#E7D8C2] hover:text-[#C78761] hover:underline"
            >
              {location.original_filename || location.evidence_code || 'Evidence Location'}
            </button>
          ) : (
            <div className="truncate text-sm font-semibold text-[#E7D8C2]">
              {location.original_filename || location.evidence_code || 'Extracted Location'}
            </div>
          )}
          <div className="mt-0.5 text-[11px] text-[#B0A4A9]">
            Source: <span className="text-[#E7D8C2]">{location.source_field}</span>
          </div>
        </div>
        <Badge variant={location.location_origin === 'EXTRACTED' ? 'emerald' : 'amber'}>
          {location.location_origin === 'EXTRACTED' ? 'Extracted' : 'Inferred'}
        </Badge>
      </div>

      <a
        href={mapsUrl}
        target="_blank"
        rel="noopener noreferrer"
        className="mt-3 flex items-center justify-between gap-2 rounded-xl border border-[#C78761]/40 bg-[#C78761]/12 px-3 py-2 transition hover:border-[#C78761] hover:bg-[#C78761]/20"
        title="Open exact coordinates in Google Maps"
      >
        <span className="inline-flex items-center gap-2 font-mono text-xs font-semibold text-[#E7D8C2]">
          <MapPin className="h-3.5 w-3.5 text-[#C78761]" />
          {coordStr}
        </span>
        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#C78761]">
          Google Maps <ExternalLink className="h-3 w-3" />
        </span>
      </a>

      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#B0A4A9]">
        <div className="flex gap-3">
          {location.altitude !== null && <span>Alt: {location.altitude} m</span>}
          {location.captured_at && <span>{location.captured_at}</span>}
        </div>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded-lg border border-[#332D35] bg-[#221E24] px-2.5 py-1 text-[#E7D8C2] transition hover:border-[#C78761]/60"
        >
          {copied ? (
            <>
              <Check className="h-3 w-3 text-[#A4B092]" /> Copied
            </>
          ) : (
            <>
              <Copy className="h-3 w-3" /> Copy
            </>
          )}
        </button>
      </div>
    </div>
  );
}
