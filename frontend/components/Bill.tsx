"use client";

import { useEffect, useState } from "react";
import { api, errorText, rupees, words } from "@/lib/api";
import type { Cart, Order, PlaceResult, Preview } from "@/lib/types";
import type { Bowl } from "@/lib/bowls";
import { Spice, VegMark } from "./bits";
import { Field } from "./Field";

/** The live cart, drawn as a restaurant bill. It can also check out without the AI. */
export function Bill({ bowl, cart, locked, onCart, onOrder }: {
  bowl: Bowl; cart: Cart | null; locked: boolean; onCart: (cart: Cart) => void; onOrder: (order: Order) => void;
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
  if (!cart) return <aside className="bill"><div className="table"><Field bowl={bowl} /></div></aside>;
  return (
    <aside className="bill" aria-label="Your cart">
      <div className="table"><Field bowl={bowl} />
      <div className="paper">
        <header>
          <h2>{cart.restaurant_name ?? "Your bowl"}</h2>
          {cart.eta_minutes !== null && <p>Arrives in about {cart.eta_minutes} minutes</p>}
        </header>
        {cart.items.length === 0 ? (
          <p>Nothing in it yet. Tell Genie what you feel like, or pick from the menus.</p>
        ) : (
          <>
            <ul>
              {cart.items.map((item) => (
                <li key={item.dish_id}>
                  <VegMark type={item.veg_type} />
                  <div><span>{item.name}</span><Spice level={item.spice_level} /></div>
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
      </div></div>
    </aside>
  );
}
