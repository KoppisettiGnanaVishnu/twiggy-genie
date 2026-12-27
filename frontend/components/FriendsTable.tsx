"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, errorText, rupees } from "@/lib/api";
import { photo } from "@/lib/food";
import type { Diet, Table } from "@/lib/types";
import { WhoPicked } from "./Bill";
import { Logo } from "./bits";
import { DishCard } from "./DishCard";
import { FoodFields } from "./ProfileFields";

const seatKey = (code: string) => `twiggy-table-${code}`;

/** The page behind a shared link. A friend needs no account: the link and a name are enough. */
export function FriendsTable() {
  const [code, setCode] = useState<string>();
  const [table, setTable] = useState<Table | null>(null);
  const [ended, setEnded] = useState("");
  const [problem, setProblem] = useState("");
  const [guest, setGuest] = useState({ name: "", diet: "veg" as Diet, allergens: [] as string[] });
  const [joining, setJoining] = useState(false);
  const changes = useRef(0); // a look that started before a change must not undo it on screen

  useEffect(() => {
    const read = () => { setTable(null); setEnded(""); setCode(location.hash.slice(1)); };
    read();
    addEventListener("hashchange", read);
    return () => removeEventListener("hashchange", read);
  }, []);

  const call = useCallback((method: string, path = "", body?: unknown) => {
    const seat = localStorage.getItem(seatKey(code!));
    return api<Table>(method, `/api/table/${encodeURIComponent(code!)}${path}`, body, seat ? { "X-Guest": seat } : undefined);
  }, [code]);

  const look = useCallback(async () => {
    const before = changes.current;
    try {
      const now = await call("GET");
      if (before === changes.current) setTable(now);
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) setEnded(error.message);
      else if (error instanceof ApiError && error.status === 401) localStorage.removeItem(seatKey(code!));
      else setProblem(errorText(error));
    }
  }, [call, code]);

  useEffect(() => {
    if (code === undefined || ended) return;
    if (!code) { setEnded("This link is incomplete. Ask your friend to send it again."); return; }
    look();
    const timer = setInterval(() => { if (!document.hidden) look(); }, 4000);
    return () => clearInterval(timer);
  }, [code, ended, look]);

  async function join(event: React.FormEvent) {
    event.preventDefault();
    setJoining(true);
    setProblem("");
    try {
      const { guest_id } = await api<{ guest_id: string }>("POST", `/api/table/${encodeURIComponent(code!)}/guests`, guest);
      localStorage.setItem(seatKey(code!), guest_id);
      changes.current++;
      await look();
      scrollTo({ top: 0 });
    } catch (error) { setProblem(errorText(error)); }
    setJoining(false);
  }
  async function pick(dishId: string, quantity: number) {
    changes.current++;
    setProblem("");
    try { setTable(await call("PUT", `/picks/${dishId}`, { quantity })); }
    catch (error) { setProblem(errorText(error)); }
    changes.current++;
  }

  if (ended) {
    return (
      <main className="loading">
        <Logo />
        <h1>The table is cleared</h1>
        <p>{ended}</p>
        <Link className="pill" href="/">Start your own order</Link>
      </main>
    );
  }
  if (!table) return <main className="loading"><Logo /><p role="status">{problem || "Finding your seat…"}</p></main>;

  const cover = table.items[0];
  const count = table.items.reduce((sum, item) => sum + item.quantity, 0);
  const cart = { count: (id: string) => table.mine[id] ?? 0, set: pick };
  return (
    <main className="table-page">
      <section className="table-hero">
        <img src={cover ? photo(cover.name, cover.dish_id) : "/food/hero-noon.webp"} alt="" />
        <header className="bar"><Link href="/"><Logo /></Link></header>
        <div>
          <h1>{table.host_name} saved you a seat</h1>
          <p>Ordering from {table.restaurant_name}. {table.guests.length > 0 && `At the table: ${table.host_name}, ${table.guests.join(", ")}.`}</p>
        </div>
      </section>

      {table.you === null ? (
        <form className="join" onSubmit={join}>
          <label className="field">Your name
            <input value={guest.name} onChange={(e) => setGuest({ ...guest, name: e.target.value })} required maxLength={30} autoComplete="given-name" />
          </label>
          <FoodFields value={guest} onChange={(change) => setGuest({ ...guest, ...change })} />
          <p className="quiet">You’ll only be able to add dishes that are safe for you and for {table.host_name}. {table.host_name} sees your name and your picks.</p>
          {problem && <p className="problem" role="alert">{problem}</p>}
          <button className="pill" disabled={joining || !guest.name.trim()}>{joining ? "Pulling up a chair…" : "Join the table"}</button>
        </form>
      ) : (
        <>
          {table.items.length > 0 && (
            <section className="on-table" aria-label="On the table">
              <h2>On the table</h2>
              <ul>{table.items.map((item) => (
                <li key={item.dish_id}>
                  <img src={photo(item.name, item.dish_id)} alt="" />
                  <span>{item.quantity} × {item.name}<WhoPicked picks={table.picks} dishId={item.dish_id} /></span>
                </li>
              ))}</ul>
            </section>
          )}
          {problem && <p className="problem" role="alert">{problem}</p>}
          <h2>What will you have, {table.you}?</h2>
          <ul className="grid">{table.menu.map((dish) => <DishCard key={dish.id} dish={dish} cart={cart} />)}</ul>
          <p className="cart-bar" role="status">
            <span><b>{count} {count === 1 ? "item" : "items"}, {rupees(table.total)}</b>{table.host_name} will place the order</span>
          </p>
        </>
      )}
    </main>
  );
}
