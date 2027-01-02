import { useEffect, useState } from 'react';
import { Pause, Play, Square, Volume2 } from 'lucide-react';

export function NarrationPlayer({ text, title }: { text: string; title: string }) {
  const [status, setStatus] = useState<'idle' | 'playing' | 'paused'>('idle');
  const supported = typeof window !== 'undefined' && 'speechSynthesis' in window;

  useEffect(() => {
    return () => {
      if (supported) window.speechSynthesis.cancel();
    };
  }, [supported, text]);

  if (!supported) {
    return (
      <div className="rounded-xl border border-[#D4AE75]/40 bg-[#D4AE75]/10 px-3 py-2 text-xs text-[#D4AE75]">
        Browser speech synthesis is unavailable on this device. Narrative text is displayed below.
      </div>
    );
  }

  const handlePlay = () => {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.rate = 0.96;
    utter.onend = () => setStatus('idle');
    utter.onerror = () => setStatus('idle');
    window.speechSynthesis.speak(utter);
    setStatus('playing');
  };

  return (
    <div className="rounded-xl border border-[#332D35] bg-[#121013] p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-[#E7D8C2]">
          <Volume2 className="h-4 w-4 text-[#C78761]" />
          Case Narration: {title}
        </div>
        <div className="flex items-center gap-2">
          {status === 'idle' && (
            <button onClick={handlePlay} className="inline-flex items-center gap-1.5 rounded-lg bg-[#C78761] px-3 py-1.5 text-xs font-semibold text-[#121013] hover:bg-[#D49772]">
              <Play className="h-3.5 w-3.5" /> Play
            </button>
          )}
          {status === 'playing' && (
            <button onClick={() => { window.speechSynthesis.pause(); setStatus('paused'); }} className="inline-flex items-center gap-1.5 rounded-lg bg-[#D4AE75] px-3 py-1.5 text-xs font-semibold text-[#121013]">
              <Pause className="h-3.5 w-3.5" /> Pause
            </button>
          )}
          {status === 'paused' && (
            <button onClick={() => { window.speechSynthesis.resume(); setStatus('playing'); }} className="inline-flex items-center gap-1.5 rounded-lg bg-[#A4B092] px-3 py-1.5 text-xs font-semibold text-[#121013]">
              <Play className="h-3.5 w-3.5" /> Resume
            </button>
          )}
          {status !== 'idle' && (
            <button onClick={() => { window.speechSynthesis.cancel(); setStatus('idle'); }} className="inline-flex items-center gap-1.5 rounded-lg border border-[#332D35] bg-[#221E24] px-3 py-1.5 text-xs text-[#E7D8C2]">
              <Square className="h-3.5 w-3.5" /> Stop
            </button>
          )}
        </div>
      </div>
      <p className="mt-3 text-sm leading-relaxed text-[#D8CBB8]">{text}</p>
    </div>
  );
}
