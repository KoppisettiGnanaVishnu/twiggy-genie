"use client";

import { useEffect, useRef, useState } from "react";
import { api, errorText } from "@/lib/api";
import { ALL_KINDS, kindOf, kindPhoto } from "@/lib/food";
import type { DishList, ListedDish, Profile } from "@/lib/types";
import { type CartTools, DishCard } from "./DishCard";
import { Icon } from "./bits";
import { CITIES } from "./ProfileFields";

const CUISINES = ["Biryani", "Chinese", "Desserts", "Healthy", "North Indian", "Seafood", "South Indian", "Street Food"];
const NO_FILTERS = { query: "", cuisine: "", city: "", max_price: "", max_eta_minutes: "", only_mine: "", sort_by: "rating" };
const TOTAL = 3000;

export function mealOf(hour: number) {
  if (hour >= 5 && hour < 11) return { hello: "Good morning", image: "morning", want: "A light breakfast that arrives fast" };
  if (hour >= 11 && hour < 16) return { hello: "Good afternoon", image: "noon", want: "A filling lunch, well rated" };
  if (hour >= 16 && hour < 19) return { hello: "Good evening", image: "evening", want: "An evening snack, something street style" };
  return { hello: hour >= 19 && hour < 23 ? "Good evening" : "Still awake?", image: "night", want: hour >= 19 && hour < 23 ? "Dinner for tonight, well rated" : "A late-night dessert" };
}

const list = (filters: Record<string, string>) =>
  api<DishList>("GET", `/api/dishes?${new URLSearchParams(Object.entries(filters).filter(([, value]) => value))}`);

const EGG = /egg/i, MEAT = /chicken|mutton|prawn|crab|fish|rogan|kung|kathi/i;
/** Up to 12 dishes for a row: one of each kind first, so a row is not five dosas from one kitchen. */
function mix({ dishes }: DishList) {
  const seen = new Set<string>();
  const first = dishes.filter((dish) => !seen.has(kindOf(dish.name)) && seen.add(kindOf(dish.name)));
  return [...first, ...dishes.filter((dish) => !first.includes(dish))].slice(0, 12);
}

/** A row that scrolls sideways, with arrows for people who use a mouse. */
function Row({ title, children }: { title: string; children: React.ReactNode }) {
  const track = useRef<HTMLUListElement>(null);
  const move = (way: number) => track.current?.scrollBy({ left: way * track.current.clientWidth * .8, behavior: "smooth" });
  return (
    <section className="row-section">
      <header>
        <h2>{title}</h2>
        <div><button className="round" onClick={() => move(-1)} aria-label="Back"><Icon name="back" /></button>
          <button className="round" onClick={() => move(1)} aria-label="More"><Icon name="send" /></button></div>
      </header>
      <ul className="track" ref={track}>{children}</ul>
    </section>
  );
}

export function Discover({ profile, rules, returning, cart, friends, onAsk, onShare }: {
  profile: Profile; rules: string; returning: boolean; cart: CartTools; onAsk: (text: string) => void;
  friends?: string[]; onShare: () => void;
}) {
  const [text, setText] = useState("");
  const [rows, setRows] = useState<{ title: string; dishes: ListedDish[] }[]>([]);
  const [filters, setFilters] = useState(NO_FILTERS);
  const [found, setFound] = useState<DishList | null>(null);
  const [page, setPage] = useState(1);
  const [problem, setProblem] = useState("");
  const all = useRef<HTMLElement>(null);
  const meal = mealOf(new Date().getHours());

  useEffect(() => {
    let current = true;
    const mine = { only_mine: "true", page_size: "60" };
    Promise.all([
      list({ ...mine, sort_by: "eta" }), list({ ...mine, max_price: "200" }), list({ ...mine, cuisine: "Desserts" }),
    ]).then(([fast, cheap, sweet]) => {
      if (!current) return;
      setRows([
        { title: "Fastest to your door", dishes: mix(fast) }, { title: "Under ₹200, rated best", dishes: mix(cheap) },
        { title: "Something sweet", dishes: mix(sweet) },
      ].filter((row) => row.dishes.length > 0));
    }).catch((error) => { if (current) setProblem(errorText(error)); });
    return () => { current = false; };
  }, [rules]);

  useEffect(() => {
    let current = true; // an older, slower search must not replace a newer one
    const timer = setTimeout(() => {
      list(filters).then((result) => { if (current) { setFound(result); setPage(1); setProblem(""); } },
        (error) => { if (current) setProblem(errorText(error)); });
    }, 250);
    return () => { current = false; clearTimeout(timer); };
  }, [filters, rules]);

  async function more() {
    try {
      const next = await list({ ...filters, page: String(page + 1) });
      setFound((old) => old && { ...next, dishes: [...old.dishes, ...next.dishes] });
      setPage(page + 1);
    } catch (error) { setProblem(errorText(error)); }
  }
  function look(change: Partial<typeof NO_FILTERS>) {
    setFilters({ ...NO_FILTERS, ...change });
    all.current?.scrollIntoView({ behavior: "smooth" });
  }
  const set = (change: Partial<typeof NO_FILTERS>) => setFilters({ ...filters, ...change });
  const select = (name: keyof typeof NO_FILTERS, label: string, options: [string, string][]) => (
    <select aria-label={label} value={filters[name]} onChange={(e) => set({ [name]: e.target.value })}>
      {options.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
    </select>
  );
  // Everything is in the full list below. This row leaves out what this person never eats.
  const cravings = ALL_KINDS.filter(({ label }) => profile.diet === "nonveg" || (!MEAT.test(label) && (profile.diet === "eggetarian" || !EGG.test(label))));
  const ideas = [meal.want, profile.diet === "nonveg" ? "Chicken biryani for two" : profile.diet === "jain" ? "Jain khana, 300 ke andar" : "Something spicy with paneer",
    returning ? "My usual, please" : "What’s good near me?"];

  return (
    <div className="discover">
      <section className="welcome-back">
        <img src={`/food/hero-${meal.image}.webp`} alt="" />
        <div>
          <p className="hello">{meal.hello}</p>
          <h1>Khana khaya?</h1>
          <form className="askbox" onSubmit={(e) => { e.preventDefault(); if (text.trim()) onAsk(text.trim()); }}>
            <input value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} aria-label="Ask Genie" placeholder="Something spicy under ₹300…" />
            <button className="pill" disabled={!text.trim()}>Ask Genie</button>
          </form>
          <div className="ideas">{ideas.map((idea) => <button key={idea} onClick={() => onAsk(idea)}>{idea}</button>)}</div>
        </div>
      </section>

      <Row title="What are you craving?">
        {cravings.map(({ id, label }) => (
          <li key={id} className="kind"><button onClick={() => look({ query: label })}><img src={kindPhoto(id)} alt="" loading="lazy" />{label}</button></li>
        ))}
      </Row>
      {rows.map((row) => (
        <Row key={row.title} title={row.title}>
          {row.dishes.map((dish) => <DishCard key={dish.id} dish={dish} cart={cart} onPlace={(name) => look({ query: name })} />)}
        </Row>
      ))}

      <section className="together">
        <img src="/food/cut-a.webp" alt="" loading="lazy" />
        <div>
          <h2>One table, everyone’s choice</h2>
          <p>{friends ? `${friends.length ? friends.join(", ") : "Nobody"} joined so far. ` : ""}Send friends a link and they add dishes to your cart. Each dish is checked for the person eating it. Only you can place the order.</p>
          <button className="pill" onClick={onShare}>{friends ? "Show the link" : "Order with friends"}</button>
        </div>
      </section>

      <section className="all" ref={all} aria-label="All dishes">
        <header>
          <h2>Every dish on Twiggy</h2>
          <p>{found
            ? <>{found.total.toLocaleString("en-IN")} {found.total === TOTAL ? "dishes from 120 restaurants in 6 cities" : found.total === 1 ? "dish matches" : "dishes match"}. <b>{found.can_order.toLocaleString("en-IN")} you can order now.</b> The rest show why not.</>
            : "Loading the menu…"}</p>
        </header>
        <div className="filters">
          <label className="search"><Icon name="search" /><input type="search" placeholder="Search a dish or restaurant" aria-label="Search a dish or restaurant" maxLength={100} value={filters.query} onChange={(e) => set({ query: e.target.value })} /></label>
          {select("cuisine", "Cuisine", [["", "Any cuisine"], ...CUISINES.map((c): [string, string] => [c, c])])}
          {select("city", "City", [["", "All cities"], ...CITIES.map((c): [string, string] => [c, c])])}
          {select("max_price", "Price", [["", "Any price"], ["150", "Up to ₹150"], ["250", "Up to ₹250"], ["400", "Up to ₹400"]])}
          {select("max_eta_minutes", "Delivery time", [["", "Any time"], ["25", "In 25 min"], ["35", "In 35 min"], ["45", "In 45 min"]])}
          {select("sort_by", "Sort by", [["rating", "Best rated"], ["price", "Cheapest"], ["eta", "Fastest"]])}
          <button className="toggle" aria-pressed={!!filters.only_mine} onClick={() => set({ only_mine: filters.only_mine ? "" : "true" })}>Only what I can order</button>
        </div>
        {problem && <p className="problem" role="alert">{problem}</p>}
        {found?.total === 0 && <p className="quiet">Nothing matches. <button className="plain" onClick={() => setFilters(NO_FILTERS)}>Clear the filters</button></p>}
        <ul className="grid">
          {found?.dishes.map((dish) => <DishCard key={dish.id} dish={dish} cart={cart} onPlace={(name) => look({ query: name })} />)}
        </ul>
        {found && page < found.pages && <button className="pill more" onClick={more}>Show more dishes</button>}
      </section>
    </div>
  );
}
