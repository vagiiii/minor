import { useEffect, useRef } from "react";

/**
 * Decorative, local-only canvas visual. It never reads files, contacts a service,
 * stores pointer data, or sends telemetry. Pointer coordinates stay in memory.
 */
export function ForensicTraceCanvas({ reducedMotion = false }: { reducedMotion: boolean }) {
  const hostRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const host = hostRef.current;
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d", { alpha: true });
    if (!host || !canvas || !ctx) return;

    type Particle = { x: number; y: number; ox: number; oy: number; phase: number; size: number };
    let width = 1;
    let height = 1;
    let dpr = 1;
    let raf = 0;
    let running = false;
    let pointerActive = false;
    let pointerX = 0.5;
    let pointerY = 0.5;
    let targetX = 0.5;
    let targetY = 0.5;
    let lastMove = 0;
    let inViewport = true;
    let lastFrameAt = 0;
    const frameInterval = 1000 / 30;
    const particles: Particle[] = [];
    const count = 72;

    // Deterministic positions: no random identifiers, external assets or network calls.
    for (let i = 0; i < count; i += 1) {
      const angle = i * 2.399963229728653;
      const radius = 0.08 + ((i * 37) % 83) / 100;
      const x = 0.5 + Math.cos(angle) * radius * 0.43;
      const y = 0.5 + Math.sin(angle) * radius * 0.38;
      particles.push({
        x, y, ox: x, oy: y,
        phase: i * 0.71,
        size: 0.7 + ((i * 13) % 11) / 10,
      });
    }

    const resize = () => {
      const rect = host.getBoundingClientRect();
      width = Math.max(1, rect.width);
      height = Math.max(1, rect.height);
      dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      paint(performance.now(), true);
    };

    const onPointerMove = (event: PointerEvent) => {
      if (event.pointerType === "touch" || reducedMotion) return;
      const rect = host.getBoundingClientRect();
      targetX = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
      targetY = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height));
      pointerActive = true;
      lastMove = performance.now();
    };
    const onPointerLeave = () => { pointerActive = false; };

    const paint = (time: number, staticFrame = false) => {
      if (!staticFrame && !reducedMotion && time - lastFrameAt < frameInterval) {
        raf = window.requestAnimationFrame((next) => paint(next));
        return;
      }
      lastFrameAt = time;
      ctx.clearRect(0, 0, width, height);
      const t = time * 0.00018;
      pointerX += (targetX - pointerX) * 0.11;
      pointerY += (targetY - pointerY) * 0.11;
      const idle = time - lastMove > 850;
      const focusX = reducedMotion || staticFrame
        ? 0.53
        : pointerActive && !idle ? pointerX : 0.53 + Math.cos(t) * 0.035;
      const focusY = reducedMotion || staticFrame
        ? 0.48
        : pointerActive && !idle ? pointerY : 0.48 + Math.sin(t * 1.3) * 0.035;

      const px = (value: number) => value * width;
      const py = (value: number) => value * height;

      // Soft orbital rings.
      const cx = px(focusX);
      const cy = py(focusY);
      const radius = Math.min(width, height) * 0.27;
      for (let i = 0; i < 3; i += 1) {
        ctx.beginPath();
        ctx.ellipse(cx, cy, radius * (0.62 + i * 0.24), radius * (0.42 + i * 0.18), -0.32 + i * 0.18, 0, Math.PI * 2);
        ctx.strokeStyle = i === 0 ? "rgba(197,132,91,0.23)" : "rgba(169,174,145,0.13)";
        ctx.lineWidth = 0.8;
        ctx.stroke();
      }

      // Draw a web of local trace connections. The pointer subtly pulls nearby points.
      const positions = particles.map((particle) => {
        const drift = reducedMotion || staticFrame ? 0 : Math.sin(t + particle.phase) * 0.006;
        const ax = particle.ox + drift;
        const ay = particle.oy + (reducedMotion || staticFrame ? 0 : Math.cos(t * 1.1 + particle.phase) * 0.006);
        const dx = ax - focusX;
        const dy = ay - focusY;
        const distance = Math.sqrt(dx * dx + dy * dy);
        const pull = pointerActive && !idle && distance < 0.34 ? (1 - distance / 0.34) * 0.10 : 0;
        const nextX = ax - dx * pull;
        const nextY = ay - dy * pull;
        particle.x += (nextX - particle.x) * (reducedMotion ? 1 : 0.08);
        particle.y += (nextY - particle.y) * (reducedMotion ? 1 : 0.08);
        return { x: particle.x, y: particle.y, particle };
      });

      for (let i = 0; i < positions.length; i += 1) {
        const a = positions[i];
        for (let j = i + 1; j < positions.length; j += 1) {
          const b = positions[j];
          const dx = a.x - b.x;
          const dy = a.y - b.y;
          const d = Math.sqrt(dx * dx + dy * dy);
          if (d < 0.115) {
            ctx.beginPath();
            ctx.moveTo(px(a.x), py(a.y));
            ctx.lineTo(px(b.x), py(b.y));
            ctx.strokeStyle = `rgba(180,151,118,${(1 - d / 0.115) * 0.25})`;
            ctx.lineWidth = 0.55;
            ctx.stroke();
          }
        }
        const dx = a.x - focusX;
        const dy = a.y - focusY;
        const distance = Math.sqrt(dx * dx + dy * dy);
        if (distance < 0.36) {
          ctx.beginPath();
          ctx.moveTo(px(a.x), py(a.y));
          ctx.lineTo(cx, cy);
          ctx.strokeStyle = `rgba(196,126,87,${(1 - distance / 0.36) * (pointerActive && !idle ? 0.38 : 0.14)})`;
          ctx.lineWidth = 0.7;
          ctx.stroke();
        }
        ctx.beginPath();
        ctx.arc(px(a.x), py(a.y), a.particle.size, 0, Math.PI * 2);
        ctx.fillStyle = a.particle.phase % 3 < 1 ? "rgba(208,169,127,0.78)" : "rgba(162,177,146,0.7)";
        ctx.fill();
      }

      // Cursor reticle, with a soft lock pulse when the pointer pauses.
      if (pointerActive && !reducedMotion) {
        const pulse = idle ? 1 + Math.sin(time * 0.003) * 0.045 : 1;
        ctx.save();
        ctx.translate(cx, cy);
        ctx.scale(pulse, pulse);
        ctx.beginPath();
        ctx.arc(0, 0, 11, 0, Math.PI * 2);
        ctx.strokeStyle = idle ? "rgba(202,147,105,0.9)" : "rgba(220,190,155,0.8)";
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(0, 0, 22, -Math.PI * 0.8, Math.PI * 0.25);
        ctx.strokeStyle = "rgba(202,147,105,0.42)";
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(-28, 0); ctx.lineTo(-15, 0);
        ctx.moveTo(15, 0); ctx.lineTo(28, 0);
        ctx.moveTo(0, -28); ctx.lineTo(0, -15);
        ctx.moveTo(0, 15); ctx.lineTo(0, 28);
        ctx.strokeStyle = "rgba(220,190,155,0.5)";
        ctx.stroke();
        ctx.restore();
      }
      if (!reducedMotion && !staticFrame && running) {
        raf = window.requestAnimationFrame((next) => paint(next));
      }
    };

    const start = () => {
      if (running || reducedMotion || !inViewport || document.hidden) return;
      running = true;
      raf = window.requestAnimationFrame((time) => paint(time));
    };
    const stop = () => {
      running = false;
      window.cancelAnimationFrame(raf);
    };

    const observer = new ResizeObserver(resize);
    observer.observe(host);
    const visibilityObserver = new IntersectionObserver((entries) => {
      inViewport = Boolean(entries[0]?.isIntersecting);
      if (inViewport) start();
      else stop();
    }, { threshold: 0.05 });
    visibilityObserver.observe(host);
    const onDocumentVisibility = () => {
      if (document.hidden) stop();
      else start();
    };
    document.addEventListener("visibilitychange", onDocumentVisibility);
    host.addEventListener("pointermove", onPointerMove, { passive: true });
    host.addEventListener("pointerleave", onPointerLeave, { passive: true });
    resize();
    if (reducedMotion) paint(performance.now(), true);
    else start();

    return () => {
      stop();
      observer.disconnect();
      visibilityObserver.disconnect();
      document.removeEventListener("visibilitychange", onDocumentVisibility);
      host.removeEventListener("pointermove", onPointerMove);
      host.removeEventListener("pointerleave", onPointerLeave);
    };
  }, [reducedMotion]);

  return (
    <div className="forensic-trace-field" ref={hostRef}>
      <canvas ref={canvasRef} aria-hidden="true" />
      <div className="trace-field-vignette" />
      <div className="trace-field-label trace-label-top"><span className="trace-field-dot" /> TRACE FIELD / INTERACTIVE</div>
      <div className="trace-field-label trace-label-bottom">POINTER-REACTIVE MODEL · LOCAL ONLY</div>
      <div className="trace-field-center" aria-hidden="true">
        <span className="trace-center-ring" />
        <span className="trace-center-core" />
      </div>
      <div className="trace-field-coordinate" aria-hidden="true">N 04° / E 09°</div>
    </div>
  );
}
