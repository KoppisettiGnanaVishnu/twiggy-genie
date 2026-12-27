"use client";

import { useEffect, useState } from "react";
import { api, errorText, rupees, words } from "@/lib/api";
import type { Cart, Dish, Menu, SearchResult } from "@/lib/types";
import { Spice, VegMark } from "./bits";

const CUISINES = ["Biryani", "Chinese", "Desserts", "Healthy", "North Indian", "Seafood", "South Indian", "Street Food"];
const NO_FILTERS = { query: "", cuisine: "", max_price: "", min_rating: "", max_eta_minutes: "", sort_by: "rating" };

export function Browse({ profileKey, onCart }: { profileKey: string; onCart: (cart: Cart) => void }) {
  const [filters, setFilters] = useState(NO_FILTERS);
  const [found, setFound] = useState<SearchResult | null>(null);
  const [menu, setMenu] = useState<Menu | null>(null);
  const [problem, setProblem] = useState("");
  const [adding, setAdding] = useState("");

  useEffect(() => {
    let current = true; // an older, slower search must not replace a newer one
    const timer = setTimeout(async () => {
      const chosen = Object.entries({ ...filters, limit: "12" }).filter(([, value]) => value);
      try {
        const result = await api<SearchResult>("GET", `/api/restaurants?${new URLSearchParams(chosen)}`);
        if (current) { setFound(result); setProblem(""); }
      } catch (error) {
        if (current) setProblem(errorText(error));
      }
    }, 300);
    return () => { current = false; clearTimeout(timer); };
  }, [filters, profileKey]);
  useEffect(() => setMenu(null), [profileKey]);

  async function open(id: string) {
    try { setMenu(await api<Menu>("GET", `/api/restaurants/${id}/menu`)); setProblem(""); }
    catch (error) { setProblem(errorText(error)); }
  }
  async function add(dish: Dish) {
    setAdding(dish.id);
    try { onCart(await api<Cart>("POST", "/api/cart/items", { dish_id: dish.id })); setProblem(""); }
    catch (error) { setProblem(errorText(error)); }
    setAdding("");
  }

  const row = (dish: Dish) => (
    <li key={dish.id} className={dish.can_order === false ? "dish off" : "dish"}>
      <VegMark type={dish.veg_type} />
      <div>
        <strong>{dish.name}</strong>
        <small>★ {dish.rating} · {dish.eta_minutes} min <Spice level={dish.spice_level} /></small>
        {dish.why_not?.length
          ? <small className="why">Not for you: {words(dish.why_not.join(", "))}</small>
          : dish.allergens.length > 0 && <small>Contains {dish.allergens.map(words).join(", ")}</small>}
      </div>
      <b>{rupees(dish.price)}</b>
      <button className="add" disabled={dish.can_order === false || adding === dish.id} onClick={() => add(dish)}
        aria-label={`Add ${dish.name}`}>{adding === dish.id ? "…" : "Add"}</button>
    </li>
  );
  const select = (name: keyof typeof NO_FILTERS, label: string, options: [string, string][]) => (
    <select aria-label={label} value={filters[name]} onChange={(e) => setFilters({ ...filters, [name]: e.target.value })}>
      {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
    </select>
  );

  return (
    <section className="browse" aria-label="Browse menus">
      {menu ? (
        <>
          <button className="plain" onClick={() => setMenu(null)}>← All restaurants</button>
          <h2>{menu.restaurant.name}</h2>
          <p className="quiet">{menu.restaurant.cuisine} · ★ {menu.restaurant.rating} · {menu.restaurant.distance_km} km away</p>
          {menu.note && <p className="warning">{menu.note}</p>}
          {problem && <p className="problem" role="alert">{problem}</p>}
          <ul className="dishes">
            {[...menu.dishes].sort((a, b) => Number(b.can_order) - Number(a.can_order)).map(row)}
          </ul>
        </>
      ) : (
        <>
          <div className="filters">
            <input type="search" placeholder="Search a dish, such as biryani" aria-label="Search a dish" maxLength={100}
              value={filters.query} onChange={(e) => setFilters({ ...filters, query: e.target.value })} />
            {select("cuisine", "Cuisine", [["", "Any cuisine"], ...CUISINES.map((c): [string, string] => [c, c])])}
            {select("max_price", "Price", [["", "Any price"], ["150", "Up to ₹150"], ["250", "Up to ₹250"], ["400", "Up to ₹400"]])}
            {select("min_rating", "Rating", [["", "Any rating"], ["4", "4.0 and up"], ["4.5", "4.5 and up"]])}
            {select("max_eta_minutes", "Delivery time", [["", "Any time"], ["25", "In 25 min"], ["35", "In 35 min"], ["45", "In 45 min"]])}
            {select("sort_by", "Sort by", [["rating", "Best rated"], ["price", "Cheapest"], ["eta", "Fastest"]])}
          </div>
          {problem && <p className="problem" role="alert">{problem}</p>}
          {!found && !problem && <p className="quiet" role="status">Finding food near you…</p>}
          {found?.note && <p className="warning">{found.note}</p>}
          {found?.restaurants.map((place) => (
            <article key={place.id} className="place">
              <header>
                <h3>{place.name}</h3>
                <p>{place.cuisine} · ★ {place.rating} · {place.distance_km} km</p>
                <button className="plain" onClick={() => open(place.id)}>Full menu</button>
              </header>
              <ul className="dishes">{place.dishes.slice(0, 3).map(row)}</ul>
            </article>
          ))}
        </>
      )}
    </section>
  );
}
