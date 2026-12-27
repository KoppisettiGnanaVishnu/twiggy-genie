"use client";

import { useEffect, useRef } from "react";

// Dishes cut out of real photos. [file, left %, top %, width in vw, how fast it drifts]
const PIECES: [string, number, number, number, number][] = [
  ["a", 4, 6, 21, .22], ["b", 77, 2, 20, .34], ["c", 1, 58, 18, .4], ["d", 79, 55, 20, .18], ["e", 27, 77, 13, .5], ["f", 59, 80, 14, .3],
];

/** What Twiggy holds, with dishes that drift past each other as the page scrolls. */
export function Floating() {
  const box = useRef<HTMLElement>(null);
  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let waiting = false;
    const move = () => {
      if (waiting) return;
      waiting = true;
      requestAnimationFrame(() => {
        waiting = false;
        const area = box.current?.getBoundingClientRect();
        if (!area) return;
        box.current!.style.setProperty("--drift", (innerHeight / 2 - area.top - area.height / 2).toFixed(1));
        // The line is fully drawn when the section fills the screen.
        const seen = (innerHeight - area.top) / area.height;
        box.current!.style.setProperty("--drawn", Math.min(1, Math.max(0, seen)).toFixed(3));
      });
    };
    move();
    addEventListener("scroll", move, { passive: true });
    return () => removeEventListener("scroll", move);
  }, []);
  return (
    <section className="floating" ref={box}>
      <svg viewBox="0 0 1440 800" preserveAspectRatio="none" aria-hidden="true">
        <path pathLength="1" d="M-20 210 C 210 40, 330 330, 250 500 S 420 830, 720 700 S 1010 560, 1190 640 S 1500 420, 1300 260 S 1120 60, 1460 40" />
      </svg>
      {PIECES.map(([name, left, top, width, speed], n) => (
        <img key={name} src={`/food/cut-${name}.webp`} alt="" loading="lazy"
          style={{ left: `${left}%`, top: `${top}%`, width: `clamp(110px, ${width}vw, 380px)`, "--speed": -speed, "--turn": n % 2 ? 1 : -1 } as React.CSSProperties} />
      ))}
      <div>
        <h2>3,000 dishes. Genie reads every label.</h2>
        <p>120 restaurants in 6 cities. Each dish is checked for your diet and allergies before you ever see it as a choice.</p>
      </div>
    </section>
  );
}
