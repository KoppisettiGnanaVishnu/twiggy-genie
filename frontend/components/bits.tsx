"use client";

import { useEffect, useRef } from "react";
import type { VegType } from "@/lib/types";

export function Logo() {
  return (
    <span className="logo">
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
  back: "M20 12H5M11 6l-6 6 6 6",
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14ZM16.2 16.2 21 21",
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
export function Dialog({ title, side, onClose, children }: {
  title: string; side?: boolean; onClose: () => void; children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (!ref.current?.open) ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} className={side ? "side" : undefined} onClose={onClose} aria-label={title}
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
