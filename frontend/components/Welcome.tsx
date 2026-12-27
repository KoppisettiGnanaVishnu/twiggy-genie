"use client";

import { useState } from "react";
import { api, errorText } from "@/lib/api";
import type { Diet } from "@/lib/types";
import { Logo } from "./bits";
import { EMPTY_PROFILE, ProfileFields } from "./ProfileFields";

const GUESTS: { diet: Diet; allergens: string[]; city: string; budget: number; label: string; detail: string }[] = [
  { diet: "veg", allergens: ["peanut"], city: "Bengaluru", budget: 500, label: "Vegetarian, no peanuts", detail: "Bengaluru" },
  { diet: "jain", allergens: [], city: "Mumbai", budget: 400, label: "Jain", detail: "Mumbai" },
  { diet: "nonveg", allergens: ["shellfish"], city: "Chennai", budget: 600, label: "Non-veg, no shellfish", detail: "Chennai" },
];

export function Welcome({ onToken }: { onToken: (token: string) => void }) {
  const [mode, setMode] = useState<"guest" | "signup" | "login">("guest");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [profile, setProfile] = useState(EMPTY_PROFILE);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  async function enter(path: string, body: unknown) {
    setBusy(true);
    setProblem("");
    try {
      onToken((await api<{ token: string }>("POST", path, body)).token);
    } catch (error) {
      setProblem(errorText(error));
      setBusy(false);
    }
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (mode === "login") return enter("/api/auth/login", { email, password });
    return enter("/api/auth/signup", { email, password, ...profile, address: profile.address.trim() || null });
  }

  return (
    <main className="welcome">
      <section className="pitch">
        <Logo />
        <h1>Say what you’re craving. Genie does the checking.</h1>
        <div className="demo" aria-label="An example order">
          <p className="bubble">something spicy under ₹300 in 30 minutes, no peanuts, I’m vegetarian</p>
          <ol className="trace">
            <li>Checked 450 dishes, removed 56 non-veg, 79 with peanut, 36 with egg</li>
            <li>Added to cart: 1 item, ₹258</li>
            <li>Prepared the bill: ₹258</li>
          </ol>
          <p className="demo-reply">Paneer Butter Masala, ₹258, 29 minutes. Shall I place it?</p>
        </div>
        <p className="pitch-foot">Nothing is ordered until you say yes. That rule is in the code, not left to the AI.</p>
      </section>

      <section className="entry">
        <div className="tabs" role="group" aria-label="How to start">
          {([["guest", "Try it now"], ["signup", "Sign up"], ["login", "Log in"]] as const).map(([id, label]) => (
            <button key={id} aria-pressed={mode === id} onClick={() => { setMode(id); setProblem(""); }}>{label}</button>
          ))}
        </div>

        {mode === "guest" ? (
          <div className="guests">
            <h2>Start as a guest</h2>
            <p>Pick who’s hungry. No account needed, and no real food or money is involved.</p>
            {GUESTS.map(({ label, detail, ...person }) => (
              <button key={label} className="guest" disabled={busy} onClick={() => enter("/api/eval/token", person)}>
                <strong>{label}</strong><span>{detail}, ₹{person.budget} budget</span>
              </button>
            ))}
          </div>
        ) : (
          <form onSubmit={submit}>
            <h2>{mode === "login" ? "Welcome back" : "Create your account"}</h2>
            <label className="field">Email
              <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            <label className="field">Password
              <input type="password" required minLength={mode === "signup" ? 8 : 1} maxLength={128}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={password} onChange={(e) => setPassword(e.target.value)} />
              {mode === "signup" && <small>At least 8 characters</small>}
            </label>
            {mode === "signup" && <ProfileFields value={profile} onChange={setProfile} />}
            <button className="primary" disabled={busy}>
              {busy ? "One moment…" : mode === "login" ? "Log in" : "Create account"}
            </button>
          </form>
        )}
        {problem && <p className="problem" role="alert">{problem}</p>}
        {busy && mode === "guest" && <p role="status">Setting the table…</p>}
      </section>
    </main>
  );
}
