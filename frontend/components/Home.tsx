"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, errorText, stream, words } from "@/lib/api";
import type { Cart, ChatEvent, Message, Order, Profile, Step } from "@/lib/types";
import { bowlFor, colours } from "@/lib/bowls";
import { Bill } from "./Bill";
import { Browse } from "./Browse";
import { Logo } from "./bits";
import { Chat } from "./Chat";
import { ConnectDialog, OrdersDialog, ProfileDialog } from "./Dialogs";
import { isActive } from "./OrderCard";

type SavedChat = {
  conversation_id: string | null;
  messages: { role: "user" | "assistant"; text: string; steps: Step[] }[];
};
const DIET_NAMES = { veg: "Veg", jain: "Jain", eggetarian: "Veg + egg", nonveg: "Non-veg" };
const newKey = () => crypto.randomUUID();

export function Home({ first, onLeave }: { first?: string; onLeave: () => void }) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [chatId, setChatId] = useState<string | null>(null);
  const [returning, setReturning] = useState(false); // has ordered before
  const [thinking, setThinking] = useState(false);
  const [view, setView] = useState<"chat" | "browse" | "bill">("chat");
  const [dialog, setDialog] = useState<"profile" | "orders" | "connect" | null>(null);
  const [problem, setProblem] = useState("");

  const failed = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) onLeave();
    else setProblem(errorText(error));
  }, [onLeave]);
  const refreshCart = useCallback(
    () => api<Cart>("GET", "/api/cart").then(setCart).catch(failed), [failed]);

  useEffect(() => {
    let current = true;
    Promise.all([
      api<Profile>("GET", "/api/profile"), api<Cart>("GET", "/api/cart"),
      api<SavedChat>("GET", "/api/chat"), api<Order[]>("GET", "/api/orders"),
    ]).then(([who, basket, chat, orders]) => {
      if (!current) return;
      const old: Message[] = chat.messages.map((m) => ({ ...m, key: newKey() }));
      // After a refresh, keep following an order that is still on its way.
      const active = orders.find(isActive);
      if (active) old.push({ key: newKey(), role: "assistant", text: "", steps: [], order: active });
      setReturning(orders.length > 0);
      setProfile(who);
      setCart(basket);
      setChatId(chat.conversation_id);
      setMessages(old);
    }).catch((error) => { if (current) failed(error); });
    return () => { current = false; };
  }, [failed]);

  async function send(text: string) {
    const key = newKey();
    // Each event changes only the reply that is being written.
    const change = (edit: (message: Message) => Message) =>
      setMessages((all) => all.map((m) => (m.key === key ? edit(m) : m)));
    setMessages((all) => [
      ...all, { key: newKey(), role: "user", text, steps: [] }, { key, role: "assistant", text: "", steps: [] },
    ]);
    setThinking(true);
    try {
      for await (const event of stream<ChatEvent>("POST", "/api/chat", { message: text, conversation_id: chatId })) {
        if (event.type === "start") setChatId(event.conversation_id);
        else if (event.type === "text") change((m) => ({ ...m, text: m.text + event.text }));
        else if (event.type === "step") {
          change((m) => ({ ...m, steps: [...m.steps, { tool: event.tool, ok: event.ok, text: event.text }] }));
        } else if (event.type === "cart") setCart(event.cart);
        else if (event.type === "preview") change((m) => ({ ...m, preview: event }));
        else if (event.type === "order") change((m) => ({ ...m, order: event.order, preview: undefined }));
        else if (event.type === "error") change((m) => ({ ...m, text: event.message, failed: true }));
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return onLeave();
      change((m) => ({ ...m, text: m.text || errorText(error), failed: true }));
    }
    setThinking(false);
    refreshCart(); // "no peanuts" can change the cart's rules
  }

  // Send what the visitor typed on the welcome page, once.
  const sentFirst = useRef(false);
  useEffect(() => {
    if (!profile || !first || sentFirst.current) return;
    sentFirst.current = true;
    send(first);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile, first]);

  function ordered(order: Order) {
    setMessages((all) => [
      ...all, { key: newKey(), role: "assistant", text: "Your order is placed. I’ll keep you posted here.", steps: [], order },
    ]);
    setView("chat");
    refreshCart();
  }

  async function leave() {
    await api("POST", "/api/auth/logout").catch(() => {});
    onLeave();
  }

  if (!profile) {
    return (
      <main className="loading">
        <Logo />
        {problem
          ? <><p className="problem" role="alert">{problem}</p><button className="pill" onClick={() => location.reload()}>Try again</button></>
          : <p role="status">Warming up the kitchen…</p>}
      </main>
    );
  }
  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;
  // The newest dish in the cart, or in the last order, gives the page its colour.
  const newest = cart?.items.at(-1) ?? messages.findLast((m) => m.order)?.order?.items[0];
  const bowl = newest ? bowlFor(newest.name) : "idli"; // idli suits every diet and has none of the allergens
  return (
    <div className={`home view-${view}`} style={colours(bowl)}>
      <header className="bar">
        <Logo />
        <button className="rules" onClick={() => setDialog("profile")} title="Change your food rules">
          <b>{DIET_NAMES[profile.diet]}</b>
          {profile.allergens.map((a) => <span key={a} className="no">no {words(a)}</span>)}
          <span>{profile.city}</span>
        </button>
        <nav>
          <button onClick={() => setDialog("orders")}>Orders</button>
          <button onClick={() => setDialog("connect")}>Connect AI</button>
          <button onClick={leave}>{profile.email ? "Log out" : "Leave"}</button>
        </nav>
      </header>

      <div className="views" role="group" aria-label="View">
        <button aria-pressed={view === "chat"} onClick={() => setView("chat")}>Ask Genie</button>
        <button aria-pressed={view === "browse"} onClick={() => setView("browse")}>Browse menus</button>
        <button className="only-small" aria-pressed={view === "bill"} onClick={() => setView("bill")}>Bill{count > 0 && ` (${count})`}</button>
      </div>

      <main>
        <Chat profile={profile} messages={messages} thinking={thinking} returning={returning} onSend={send} />
        <Browse profileKey={JSON.stringify([profile, cart?.avoiding])} onCart={setCart} />
      </main>
      <Bill bowl={bowl} cart={cart} locked={thinking} onCart={setCart} onOrder={ordered} />

      {dialog === "profile" && <ProfileDialog profile={profile} onClose={() => setDialog(null)}
        onSaved={(saved) => { setProfile(saved); refreshCart(); }} />}
      {dialog === "orders" && <OrdersDialog onClose={() => setDialog(null)} />}
      {dialog === "connect" && <ConnectDialog onClose={() => setDialog(null)} />}
    </div>
  );
}
