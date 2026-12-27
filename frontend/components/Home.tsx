"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, errorText, rupees, stream, words } from "@/lib/api";
import type { Cart, ChatEvent, Group, HostView, Message, Order, Profile, Step } from "@/lib/types";
import { Bill } from "./Bill";
import { Dialog, Logo } from "./bits";
import { Chat } from "./Chat";
import { Discover } from "./Discover";
import { photo } from "@/lib/food";
import { ShareDialog } from "./ShareDialog";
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
  const [group, setGroup] = useState<Group | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [chatId, setChatId] = useState<string | null>(null);
  const [returning, setReturning] = useState(false); // has ordered before
  const [thinking, setThinking] = useState(false);
  const [view, setView] = useState<"home" | "chat">(first ? "chat" : "home");
  const [billOpen, setBillOpen] = useState(false);
  const [dialog, setDialog] = useState<"profile" | "orders" | "connect" | "share" | null>(null);
  const [problem, setProblem] = useState("");

  const failed = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) onLeave();
    else setProblem(errorText(error));
  }, [onLeave]);
  const seat = useCallback((view: HostView) => {
    // Keep the old objects when nothing changed, so an open bill stays open.
    const same = <T,>(old: T, now: T) => (JSON.stringify(old) === JSON.stringify(now) ? old : now);
    setCart((old) => same(old, view.cart));
    setGroup((old) => same(old, view.group));
  }, []);
  const refreshCart = useCallback(
    () => api<HostView>("GET", "/api/group").then(seat).catch(failed), [failed, seat]);

  // While friends can add dishes, look for their picks every few seconds.
  const code = group?.code;
  useEffect(() => {
    if (!code || thinking) return;
    const timer = setInterval(() => {
      if (!document.hidden) api<HostView>("GET", "/api/group").then(seat).catch(() => {}); // the next look may work
    }, 4000);
    return () => clearInterval(timer);
  }, [code, thinking, seat]);

  useEffect(() => {
    let current = true;
    Promise.all([
      api<Profile>("GET", "/api/profile"), api<HostView>("GET", "/api/group"),
      api<SavedChat>("GET", "/api/chat"), api<Order[]>("GET", "/api/orders"),
    ]).then(([who, basket, chat, orders]) => {
      if (!current) return;
      const old: Message[] = chat.messages.map((m) => ({ ...m, key: newKey() }));
      // After a refresh, keep following an order that is still on its way.
      const active = orders.find(isActive);
      if (active) old.push({ key: newKey(), role: "assistant", text: "", steps: [], order: active });
      setReturning(orders.length > 0);
      setProfile(who);
      seat(basket);
      setChatId(chat.conversation_id);
      setMessages(old);
    }).catch((error) => { if (current) failed(error); });
    return () => { current = false; };
  }, [failed, seat]);

  async function send(text: string) {
    setView("chat");
    setBillOpen(false);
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
    setBillOpen(false);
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
  const cartTools = {
    count: (id: string) => cart?.items.find((item) => item.dish_id === id)?.quantity ?? 0,
    set: async (id: string, quantity: number) => {
      setProblem("");
      try {
        const isNew = !cart?.items.some((item) => item.dish_id === id);
        setCart(isNew ? await api<Cart>("POST", "/api/cart/items", { dish_id: id })
          : await api<Cart>("PATCH", `/api/cart/items/${id}`, { quantity }));
      } catch (error) { failed(error); }
    },
  };
  const bill = <Bill cart={cart} group={group} locked={thinking} onCart={setCart} onOrder={ordered} onShare={() => setDialog("share")} />;
  return (
    <div className={`home view-${view}`}>
      <header className="bar">
        <button className="logo-button" onClick={() => setView("home")}><Logo /></button>
        <div className="views" role="group" aria-label="View">
          <button aria-pressed={view === "home"} onClick={() => setView("home")}>Menu</button>
          <button aria-pressed={view === "chat"} onClick={() => setView("chat")}>Genie</button>
        </div>
        <button className="rules" onClick={() => setDialog("profile")} title="Change your food rules">
          <b>{DIET_NAMES[profile.diet]}</b>
          {profile.allergens.map((a) => <span key={a} className="no">no {words(a)}</span>)}
          <span>{profile.city}</span>
        </button>
        <nav>
          <button onClick={() => setDialog("orders")}>Orders</button>
          <button onClick={() => setDialog("connect")}>Connect AI</button>
          <button onClick={leave}>{profile.email ? "Log out" : "Leave"}</button>
          <button className="pill cart-button" onClick={() => setBillOpen(true)}>Cart{count > 0 && ` (${count})`}</button>
        </nav>
      </header>

      {problem && <p className="toast" role="alert">{problem}<button onClick={() => setProblem("")}>Close</button></p>}
      {view === "home"
        ? <Discover profile={profile} rules={JSON.stringify([profile, cart?.avoiding])} returning={returning} cart={cartTools} onAsk={send}
            friends={group?.guests} onShare={() => (count > 0 ? setDialog("share") : setProblem("Add one dish first, so your friends know the restaurant."))} />
        : <main className="talk">
            <Chat profile={profile} messages={messages} thinking={thinking} returning={returning} onSend={send} />
            {bill}
          </main>}

      {count > 0 && !billOpen && (
        <button className="cart-bar" onClick={() => setBillOpen(true)}>
          <span className="stack">{cart!.items.slice(-3).map((item) => <img key={item.dish_id} src={photo(item.name, item.dish_id)} alt="" />)}</span>
          <span><b>{count} {count === 1 ? "item" : "items"}, {rupees(cart!.total)}</b>{cart!.restaurant_name}</span>
          <strong>View bill</strong>
        </button>
      )}
      {billOpen && (
        <Dialog title="Your cart" side onClose={() => setBillOpen(false)}>
          {bill}
        </Dialog>
      )}
      {dialog === "profile" && <ProfileDialog profile={profile} onClose={() => setDialog(null)}
        onSaved={(saved) => { setProfile(saved); refreshCart(); }} />}
      {dialog === "orders" && <OrdersDialog onClose={() => setDialog(null)} />}
      {dialog === "share" && <ShareDialog group={group} onStarted={seat} onClose={() => setDialog(null)} />}
      {dialog === "connect" && <ConnectDialog onClose={() => setDialog(null)} />}
    </div>
  );
}
