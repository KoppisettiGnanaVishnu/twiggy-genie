"use client";

import { useEffect, useRef } from "react";
import type { VegType } from "@/lib/types";

export function Logo() {
  return (
    <span className="logo">
      <svg viewBox="0 0 32 32" aria-hidden="true">
        <path d="M16 29V13" stroke="var(--turmeric)" strokeWidth="2.6" strokeLinecap="round" />
        <path d="M16 16C9 16 5 12 5 5c8 0 11 4 11 11Z" fill="var(--sprout)" />
        <path d="M16 21c0-7 3-10 11-10 0 7-4 10-11 10Z" fill="var(--turmeric)" />
      </svg>
      Twiggy Genie
    </span>
  );
}

const VEG_NAMES = { veg: "Vegetarian", egg: "Contains egg", nonveg: "Non-vegetarian" };

/** The square-and-dot mark that every food packet in India carries. */
export function VegMark({ type }: { type: VegType }) {
  return <span className={`vegmark ${type}`} role="img" aria-label={VEG_NAMES[type]} title={VEG_NAMES[type]} />;
}

export function Spice({ level }: { level: number }) {
  return (
    <span className="spice" role="img" aria-label={`Spice ${level} of 5`} title={`Spice ${level} of 5`}>
      {[1, 2, 3, 4, 5].map((n) => <i key={n} className={n <= level ? "on" : ""} />)}
    </span>
  );
}

const PATHS = {
  mic: "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3ZM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21",
  send: "M4 12h15M13 6l6 6-6 6",
  sound: "M4 10v4h4l5 4V6L8 10H4ZM16.5 9a4 4 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11",
  mute: "M4 10v4h4l5 4V6L8 10H4ZM17 10l4 4M21 10l-4 4",
  close: "M6 6l12 12M18 6 6 18",
  check: "M5 12.5l4.5 4.5L19 7.5",
  block: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM6 6l12 12",
};
export function Icon({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>
  );
}

/** The browser's own dialog: it traps focus and closes with Escape. */
export function Dialog({ title, onClose, children }: {
  title: string; onClose: () => void; children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (!ref.current?.open) ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} onClose={onClose} aria-label={title}
      onClick={(e) => { if (e.target === ref.current) ref.current?.close(); }}>
      <div className="dialog">
        <header>
          <h2>{title}</h2>
          <button className="round" onClick={() => ref.current?.close()} aria-label="Close"><Icon name="close" /></button>
        </header>
        {children}
      </div>
    </dialog>
  );
}
