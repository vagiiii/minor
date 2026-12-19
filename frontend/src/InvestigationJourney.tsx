import { useRef } from "react";
import { motion, useScroll, useSpring, useTransform } from "motion/react";
import { Archive, Fingerprint, Network, ScanSearch, ShieldCheck } from "lucide-react";

const stages = [
  { number: "01", title: "Acquire", detail: "Register the source and its context.", icon: Archive, tone: "copper" },
  { number: "02", title: "Preserve", detail: "Record integrity and custody.", icon: ShieldCheck, tone: "sage" },
  { number: "03", title: "Examine", detail: "Extract supported artifacts with provenance.", icon: ScanSearch, tone: "ochre" },
  { number: "04", title: "Correlate", detail: "Explore indicators, relationships and time.", icon: Network, tone: "plum" },
  { number: "05", title: "Review", detail: "Keep the investigator in control of conclusions.", icon: Fingerprint, tone: "rose" },
] as const;

export function InvestigationJourney({ reducedMotion }: { reducedMotion: boolean }) {
  const sectionRef = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ["start 0.82", "end 0.62"],
  });
  const smoothProgress = useSpring(scrollYProgress, { stiffness: 90, damping: 24, mass: 0.35 });
  const scale = useTransform(smoothProgress, [0, 1], [0, 1]);

  return (
    <section className="investigation-journey" ref={sectionRef} aria-labelledby="journey-title">
      <div className="journey-heading">
        <div>
          <div className="eyebrow"><span className="eyebrow-line" /> THE TRACE-DF METHOD <span className="eyebrow-index">/ 05 STAGES</span></div>
          <h2 id="journey-title">From source to <em>understanding.</em></h2>
          <p>A designed investigation sequence. This is a methodology guide—not a live processing status.</p>
        </div>
        <span className="journey-side-note">FIELD GUIDE / 001</span>
      </div>
      <div className="journey-rail">
        <div className="journey-progress-track"><motion.span style={reducedMotion ? { scaleX: 1 } : { scaleX: scale }} /></div>
        <div className="journey-stages">
          {stages.map((stage, index) => {
            const Icon = stage.icon;
            return (
              <motion.article
                className={`journey-stage journey-tone-${stage.tone}`}
                key={stage.number}
                initial={reducedMotion ? false : { opacity: 0, y: 22, filter: "blur(7px)" }}
                whileInView={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                viewport={{ once: true, amount: 0.35 }}
                transition={reducedMotion ? { duration: 0 } : { duration: 0.65, delay: index * 0.07, ease: [0.2, 0.8, 0.2, 1] }}
              >
                <div className="journey-stage-top"><span>{stage.number}</span><span className="journey-stage-icon"><Icon size={17} /></span></div>
                <h3>{stage.title}</h3>
                <p>{stage.detail}</p>
                <span className="journey-stage-line" />
              </motion.article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
