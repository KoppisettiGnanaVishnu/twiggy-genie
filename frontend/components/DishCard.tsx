"use client";

import { useState } from "react";
import { rupees, words } from "@/lib/api";
import { photo } from "@/lib/food";
import type { ListedDish } from "@/lib/types";
import { Spice, VegMark } from "./bits";

export type CartTools = {
  count: (dishId: string) => number;
  set: (dishId: string, quantity: number) => Promise<void>;
};

/** Sends a copy of the photo to the cart button, so it is clear where the dish went. */
function flyToCart(image: HTMLImageElement) {
  const target = document.querySelector(".cart-button, .cart-bar")?.getBoundingClientRect();
  if (!target || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const from = image.getBoundingClientRect();
  const copy = image.cloneNode() as HTMLImageElement;
  copy.className = "flying";
  Object.assign(copy.style, { left: `${from.left}px`, top: `${from.top}px`, width: `${from.width}px`, height: `${from.height}px` });
  document.body.append(copy);
  copy.animate([
    { transform: "none", borderRadius: "20px" },
    { transform: `translate(${target.left + target.width / 2 - from.left - from.width / 2}px, ${target.top + target.height / 2 - from.top - from.height / 2}px) scale(.08)`, borderRadius: "50%", opacity: .7 },
  ], { duration: 750, easing: "cubic-bezier(.5, -.15, .3, 1)" }).onfinish = () => copy.remove();
}

export function DishCard({ dish, cart, onPlace }: {
  dish: ListedDish; cart: CartTools; onPlace?: (restaurant: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const amount = cart.count(dish.id);
  async function change(quantity: number) {
    setBusy(true);
    await cart.set(dish.id, quantity);
    setBusy(false);
  }
  return (
    <li className={dish.can_order ? "dish" : "dish off"}>
      <div className="shot">
        <img src={photo(dish.name, dish.id)} alt="" loading="lazy" />
        <span className="time">{dish.can_order ? `${dish.eta_minutes} min` : dish.city}</span>
        <span className="rating">★ {dish.rating.toFixed(1)}</span>
      </div>
      <div className="about">
        <h3><VegMark type={dish.veg_type} />{dish.name}</h3>
        {onPlace && <button className="place" onClick={() => onPlace(dish.restaurant_name)}>{dish.restaurant_name}</button>}
        <p>{dish.spice_level > 0 && <Spice level={dish.spice_level} />}{dish.allergens.length ? `Has ${dish.allergens.map(words).join(", ")}` : "No listed allergens"}</p>
      </div>
      <div className="buy">
        <b>{rupees(dish.price)}</b>
        {!dish.can_order ? <span className="why">{words(dish.why_not.join(", ")).replace(/^\w/, (c) => c.toUpperCase())}</span>
          : amount > 0 ? (
            <span className="stepper">
              <button disabled={busy} onClick={() => change(amount - 1)} aria-label={`One less ${dish.name}`}>−</button>
              <span>{amount}</span>
              <button disabled={busy || amount >= 50} onClick={() => change(amount + 1)} aria-label={`One more ${dish.name}`}>+</button>
            </span>
          ) : (
            <button className="add" disabled={busy} aria-label={`Add ${dish.name}`} onClick={(e) => {
              flyToCart(e.currentTarget.closest("li")!.querySelector("img")!);
              change(1);
            }}>{busy ? "Adding" : "Add"}</button>
          )}
      </div>
    </li>
  );
}
