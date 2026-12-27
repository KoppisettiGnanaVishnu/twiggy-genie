"use client";

import { useEffect, useRef, useState } from "react";
import { api, API, errorText, rupees } from "@/lib/api";
import { bowlFor, colours, picture } from "@/lib/bowls";
import type { Diet } from "@/lib/types";
import { Dialog, Logo } from "./bits";
import { Field } from "./Field";
import { EMPTY_PROFILE, ProfileFields } from "./ProfileFields";

type Guest = { diet: Diet; allergens: string[]; city: string; budget: number };
const GUESTS: (Guest & { label: string })[] = [
  { diet: "veg", allergens: ["peanut"], city: "Bengaluru", budget: 500, label: "Veg, no peanuts" },
  { diet: "jain", allergens: [], city: "Mumbai", budget: 400, label: "Jain" },
  { diet: "nonveg", allergens: ["shellfish"], city: "Chennai", budget: 600, label: "Non-veg, no shellfish" },
];

// Real rows from the dataset, one for each colour of the page.
const DISHES = [
  { name: "Paneer Butter Masala", price: 231, minutes: 10, spice: 1, contains: ["dairy"] },
  { name: "Sprouts Chaat", price: 327, minutes: 15, spice: 2, contains: [] },
  { name: "Lemon Rice", price: 228, minutes: 30, spice: 1, contains: ["peanut"] },
  { name: "Dal Makhani", price: 272, minutes: 20, spice: 2, contains: ["dairy"] },
  { name: "Idli Sambar", price: 228, minutes: 25, spice: 0, contains: [] },
  { name: "Hyderabadi Chicken Biryani", price: 286, minutes: 12, spice: 4, contains: [], nonveg: true },
  { name: "Rasmalai", price: 151, minutes: 10, spice: 0, contains: ["dairy", "tree_nut"] },
  { name: "Gulab Jamun", price: 151, minutes: 18, spice: 0, contains: ["dairy", "gluten"] },
] satisfies { name: string; price: number; minutes: number; spice: number; contains: string[]; nonveg?: boolean }[];
type Sample = { name: string; price: number; minutes: number; spice: number; contains: string[]; nonveg?: boolean };

const FILTERS: [string, (dish: Sample) => string | false][] = [
  ["Veg", (d) => !!d.nonveg && "Non-veg"],
  ["No peanuts", (d) => d.contains.includes("peanut") && "Has peanut"],
  ["No dairy", (d) => d.contains.includes("dairy") && "Has dairy"],
  ["Under ₹300", (d) => d.price >= 300 && "Over ₹300"],
  ["Not spicy", (d) => d.spice > 1 && "Too spicy"],
];
const NUMBERS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight"];

export function Welcome({ onToken }: { onToken: (token: string, firstMessage?: string) => void }) {
  const [at, setAt] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [text, setText] = useState("Something spicy under ₹300");
  const [guest, setGuest] = useState(0);
  const [on, setOn] = useState(["Veg", "No peanuts"]);
  const [form, setForm] = useState<"signup" | "login" | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const hero = useRef<HTMLElement>(null);

  // One slow change of dish every few seconds, only while someone can see it.
  useEffect(() => {
    if (!playing || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = setInterval(() => {
      const seen = !document.hidden && (hero.current?.getBoundingClientRect().bottom ?? 0) > 200;
      if (seen) setAt((n) => (n + 1) % DISHES.length);
    }, 5600);
    return () => clearInterval(timer);
  }, [playing, at]);

  async function enter(path: string, body: unknown, firstMessage?: string) {
    setBusy(true);
    setProblem("");
    try {
      onToken((await api<{ token: string }>("POST", path, body)).token, firstMessage);
    } catch (error) {
      setProblem(errorText(error));
      setBusy(false);
    }
  }
  const asGuest = ({ diet, allergens, city, budget }: Guest, message?: string) =>
    enter("/api/eval/token", { diet, allergens, city, budget }, message);

  const whyNot = (dish: Sample) => FILTERS.filter(([name]) => on.includes(name)).map(([, test]) => test(dish)).find(Boolean);
  const left = DISHES.filter((dish) => !whyNot(dish)).length;
  const dish = DISHES[at];

  return (
    <main className="welcome">
      <section className="hero" ref={hero} style={colours(bowlFor(dish.name))}>
        <Field bowl={bowlFor(dish.name)} />
        <header className="bar">
          <Logo />
          <nav>
            <button onClick={() => { setProblem(""); setForm("login"); }}>Log in</button>
            <button className="pill" onClick={() => { setProblem(""); setForm("signup"); }}>Sign up</button>
          </nav>
        </header>
        <div className="say">
          <h1>Khana khaya?</h1>
          <p>Say what you feel like. Genie checks every dish for what you can’t eat, then orders only when you say yes.</p>
          <form className="askbox" onSubmit={(e) => { e.preventDefault(); asGuest(GUESTS[guest], text.trim()); }}>
            <input value={text} onChange={(e) => setText(e.target.value)} maxLength={300} aria-label="What do you feel like eating?" />
            <button className="pill dark" disabled={busy}>{busy ? "Setting the table…" : "Ask Genie"}</button>
          </form>
          <fieldset className="who">
            <legend>I’m eating</legend>
            {GUESTS.map(({ label, city }, n) => (
              <label key={label} className="guest"><input type="radio" name="guest" checked={guest === n} onChange={() => setGuest(n)} />{label}<small>{city}</small></label>
            ))}
          </fieldset>
          {problem && !form && <p className="problem" role="alert">{problem}</p>}
        </div>
        <footer>
          <p><b>{dish.name}</b>{rupees(dish.price)}, cooks in {dish.minutes} min</p>
          <div className="dots">
            {DISHES.map(({ name }, n) => (
              <button key={name} aria-label={name} aria-pressed={at === n} onClick={() => setAt(n)}><i style={colours(bowlFor(name))} /></button>
            ))}
            <button className="hold" onClick={() => setPlaying(!playing)}>{playing ? "Pause" : "Play"}</button>
          </div>
        </footer>
      </section>

      <section aria-label="How Genie chooses">
        <div className="head">
          <h2 aria-live="polite">{NUMBERS[left]} {left === 1 ? "bowl is" : "bowls are"} right for you</h2>
          <div className="chips">
            {FILTERS.map(([name]) => (
              <button key={name} aria-pressed={on.includes(name)}
                onClick={() => setOn(on.includes(name) ? on.filter((n) => n !== name) : [...on, name])}>{name}</button>
            ))}
          </div>
        </div>
        <div className="wall">
          {DISHES.map((d) => {
            const why = whyNot(d);
            return (
              <button key={d.name} className={why ? "tile off" : "tile"} style={colours(bowlFor(d.name))} disabled={!!why || busy}
                onClick={() => asGuest({
                  diet: on.includes("Veg") ? "veg" : "nonveg", city: "Bengaluru", budget: 500,
                  allergens: [...(on.includes("No peanuts") ? ["peanut"] : []), ...(on.includes("No dairy") ? ["dairy"] : [])],
                }, `I'd like ${d.name}`)}>
                <img src={picture(bowlFor(d.name))} alt="" loading="lazy" />
                <span className="label"><b>{d.name}</b><em>{why || rupees(d.price)}</em></span>
              </button>
            );
          })}
        </div>
      </section>

      <section className="maa" style={colours("jamun")}>
        <div>
          <h2>Maa never asked if we were okay. She asked, “Khana khaya?”</h2>
          <p>And she never once forgot what we couldn’t eat. Genie learned that from her.</p>
        </div>
        <img src={picture("jamun", "large")} alt="A pink bowl of gulab jamun" loading="lazy" />
      </section>

      <section className="anywhere">
        <h2>Or order from the AI you already use</h2>
        <div>
          <p>Claude, Cursor and other assistants can use the same menus, the same cart and the same safety rules through MCP.</p>
          <code>{API}/mcp</code>
          <p>Start as a guest, then open <b>Connect AI</b> to get your own token.</p>
        </div>
      </section>
      <footer className="fine">
        <p>A demo project: no real food or money is involved. The bowls are 3D renders of each kind of dish, not a restaurant’s own plate.</p>
        <a href="https://github.com/KoppisettiGnanaVishnu/twiggy-genie">Source code</a>
      </footer>

      {form && <Entry mode={form} busy={busy} problem={problem} onEnter={enter} onSwitch={() => { setProblem(""); setForm(form === "login" ? "signup" : "login"); }} onClose={() => setForm(null)} />}
    </main>
  );
}

function Entry({ mode, busy, problem, onEnter, onSwitch, onClose }: {
  mode: "signup" | "login"; busy: boolean; problem: string;
  onEnter: (path: string, body: unknown) => void; onSwitch: () => void; onClose: () => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [profile, setProfile] = useState(EMPTY_PROFILE);
  const login = mode === "login";

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (login) return onEnter("/api/auth/login", { email, password });
    onEnter("/api/auth/signup", { email, password, ...profile, address: profile.address.trim() || null });
  }
  return (
    <Dialog title={login ? "Welcome back" : "Create your account"} onClose={onClose}>
      <form onSubmit={submit}>
        <label className="field">Email
          <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field">Password
          <input type="password" required minLength={login ? 1 : 8} maxLength={128}
            autoComplete={login ? "current-password" : "new-password"}
            value={password} onChange={(e) => setPassword(e.target.value)} />
          {!login && <small>At least 8 characters</small>}
        </label>
        {!login && <ProfileFields value={profile} onChange={setProfile} />}
        {problem && <p className="problem" role="alert">{problem}</p>}
        <button className="pill" disabled={busy}>{busy ? "One moment…" : login ? "Log in" : "Create account"}</button>
        <button type="button" className="plain" onClick={onSwitch}>{login ? "I’m new here" : "I already have an account"}</button>
      </form>
    </Dialog>
  );
}
