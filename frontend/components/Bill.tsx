"use client";

import { useEffect, useState } from "react";
import { api, errorText, rupees, words } from "@/lib/api";
import { photo } from "@/lib/food";
import type { Cart, Group, Order, Pick, PlaceResult, Preview } from "@/lib/types";
import { Spice, VegMark } from "./bits";

/** "2 for Ravi", under a dish that friends picked. */
export function WhoPicked({ picks, dishId }: { picks?: Pick[]; dishId: string }) {
  const mine = picks?.filter((pick) => pick.dish_id === dishId) ?? [];
  if (!mine.length) return null;
  return <small className="who-picked">{mine.map((pick) => `${pick.quantity} for ${pick.name}`).join(", ")}</small>;
}

/** The live cart, drawn as a restaurant bill. It can also check out without the AI. */
export function Bill({ cart, group, locked, onCart, onOrder, onShare }: {
  cart: Cart | null; group: Group | null; locked: boolean; onShare: () => void; onCart: (cart: Cart) => void; onOrder: (order: Order) => void;
}) {
  const [preview, setPreview] = useState<Preview | null>(null);
  const [secondId, setSecondId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  // Any change to the cart makes the old bill meaningless.
  useEffect(() => { setPreview(null); setSecondId(null); setProblem(""); }, [cart]);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setProblem("");
    try { await work(); } catch (error) { setProblem(errorText(error)); }
    setBusy(false);
  }
  const change = (id: string, quantity: number) =>
    run(async () => onCart(await api<Cart>("PATCH", `/api/cart/items/${id}`, { quantity })));
  const empty = () => run(async () => {
    await api("DELETE", "/api/cart");
    onCart(await api<Cart>("GET", "/api/cart"));
  });
  const review = () => run(async () => setPreview(await api<Preview>("POST", "/api/orders/preview")));
  const place = () => run(async () => {
    const result = await api<PlaceResult>("POST", "/api/orders", {
      confirmation_id: secondId ?? preview!.confirmation_id,
    });
    if (result.placed && result.order) onOrder(result.order);
    else setSecondId(result.second_confirmation_id);
  });

  const off = busy || locked;
  const newest = cart?.items.at(-1);
  if (!cart) return <aside className="bill"><p className="quiet">Loading…</p></aside>;
  return (
    <aside className="bill" aria-label="Your cart">
      <div className="paper">
        <header className={newest ? "with-photo" : ""}>
          {newest && <img key={newest.dish_id} src={photo(newest.name, newest.dish_id)} alt="" />}
          <h2>{cart.restaurant_name ?? "Your bill"}</h2>
          {cart.eta_minutes !== null && <p>Arrives in about {cart.eta_minutes} minutes</p>}
        </header>
        {cart.items.length === 0 ? (
          <p>Nothing in it yet. Tell Genie what you feel like, or pick from the menus.</p>
        ) : (
          <>
            <ul>
              {cart.items.map((item) => (
                <li key={item.dish_id}>
                  <img src={photo(item.name, item.dish_id)} alt="" />
                  <div><VegMark type={item.veg_type} /><span>{item.name}</span><Spice level={item.spice_level} />
                    <WhoPicked picks={group?.picks} dishId={item.dish_id} /></div>
                  <b>{rupees(item.line_total)}</b>
                  <div className="stepper">
                    <button disabled={off} onClick={() => change(item.dish_id, item.quantity - 1)}
                      aria-label={item.quantity === 1 ? `Remove ${item.name}` : `One less ${item.name}`}>−</button>
                    <span>{item.quantity}</span>
                    <button disabled={off || item.quantity >= 50} onClick={() => change(item.dish_id, item.quantity + 1)}
                      aria-label={`One more ${item.name}`}>+</button>
                  </div>
                </li>
              ))}
            </ul>
            <dl>
              <div><dt>Food</dt><dd>{rupees(cart.subtotal)}</dd></div>
              <div><dt>Delivery</dt><dd>{rupees(cart.delivery_fee)}</dd></div>
              <div className="total"><dt>Total</dt><dd>{rupees(cart.total)}</dd></div>
            </dl>
          </>
        )}
        {cart.items.length > 0 && (
          <button className="friends" onClick={onShare}>
            <b>{group ? "Friends can add dishes" : "Order with friends"}</b>
            <span>{group ? (group.guests.length ? `${group.guests.join(", ")} joined` : "Nobody has joined yet") : "Share a link and fill one cart together"}</span>
            <em>{group ? "Show link" : "Share"}</em>
          </button>
        )}
        {cart.avoiding.length > 0 && (
          <p className="stamp">Kept out: {cart.avoiding.map(words).join(", ")}</p>
        )}
        {cart.problems.map((text) => <p key={text} className="problem">{text}</p>)}
        {problem && <p className="problem" role="alert">{problem}</p>}
        {cart.items.length > 0 && (
          <div className="actions">
            {preview && (
              <div className="confirm">
                <p>Deliver to <b>{preview.address}</b></p>
                {preview.warnings?.map((text) => <p key={text} className="warning">{text}</p>)}
                {secondId && <p className="warning"><b>Nothing is ordered yet.</b> This is above ₹2,000, so please confirm once more.</p>}
              </div>
            )}
            {preview ? (
              <button className="pill" disabled={off} onClick={place}>
                {secondId ? `Yes, order for ${rupees(cart.total)}` : `Place order, ${rupees(cart.total)}`}
              </button>
            ) : (
              <button className="pill" disabled={off || cart.problems.length > 0} onClick={review}>Review order</button>
            )}
            <button className="plain" disabled={off} onClick={empty}>Empty cart</button>
          </div>
        )}
      </div>
    </aside>
  );
}
