"use client";

import { useEffect, useRef, useState } from "react";
import { bowlFor, colours, picture } from "@/lib/bowls";
import { rupees } from "@/lib/api";
import type { Message, Profile } from "@/lib/types";
import { speak, stopSpeaking, useListening } from "@/lib/voice";
import { Icon } from "./bits";
import { OrderCard } from "./OrderCard";

/** Ideas that suit the time of day and the user's own rules. */
function ideas(profile: Profile, hour: number, returning: boolean): string[] {
  const budget = Math.min(profile.default_budget ?? 300, 300);
  const meal =
    hour < 11 ? "A light breakfast that arrives fast"
    : hour < 16 ? `A filling lunch under ₹${budget}`
    : hour < 19 ? "An evening snack, something street style"
    : hour < 23 ? `Dinner under ₹${budget}, well rated`
    : "A late-night dessert";
  const diet = profile.diet === "nonveg" ? "Chicken biryani for two" : profile.diet === "jain" ? "Jain khana, 300 ke andar" : "Something spicy with paneer";
  return [meal, diet, returning ? "My usual, please" : "What’s good near me?"];
}

export function Chat({ profile, messages, thinking, returning, onSend }: {
  profile: Profile; messages: Message[]; thinking: boolean; returning: boolean;
  onSend: (text: string) => void;
}) {
  const [text, setText] = useState("");
  const [aloud, setAloud] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const stick = useRef(true); // follow new messages unless the user scrolled up
  const wasThinking = useRef(false);
  const last = messages.at(-1);

  function send(words: string) {
    if (!words.trim() || thinking) return;
    stopSpeaking();
    stick.current = true;
    setText("");
    onSend(words.trim());
  }
  const voice = useListening(setText, (words) => { setAloud(true); send(words); });

  useEffect(() => { if (stick.current) end.current?.scrollIntoView({ block: "end" }); }, [messages, thinking]);
  useEffect(() => {
    if (wasThinking.current && !thinking && aloud && last?.role === "assistant") speak(last.text);
    wasThinking.current = thinking;
  }, [thinking, aloud, last]);

  return (
    <section className="chat" aria-label="Chat with Genie">
      <div className="messages" ref={list} onScroll={() => {
        const box = list.current!;
        stick.current = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
      }}>
        {messages.length === 0 && (
          <div className="hello">
            <h1>Khana khaya?</h1>
            <p>Say what you feel like, in English or Hinglish. I’ll check every dish against your rules and show you the bill first.</p>
            <div className="ideas">
              {ideas(profile, new Date().getHours(), returning).map((idea) => <button key={idea} onClick={() => send(idea)}>{idea}</button>)}
            </div>
          </div>
        )}
        {messages.map((message) => (
          <div key={message.key} className={`message ${message.role}`}>
            {message.steps.length > 0 && (
              <ol className="trace" aria-label="What Genie did">
                {message.steps.map((step, n) => (
                  <li key={n} className={step.ok ? "" : "refused"} title={step.tool}>
                    <Icon name={step.ok ? "check" : "block"} /><span>{step.text}</span><code>{step.tool}</code>
                  </li>
                ))}
              </ol>
            )}
            {message.text && <p className={message.failed ? "bubble failed" : "bubble"}>{message.text.replaceAll("**", "").trim()}</p>}
            {message.preview && message === last && !thinking && (
              <div className="ask" style={colours(bowlFor(message.preview.cart.items.at(-1)?.name ?? ""))}>
                <img src={picture(bowlFor(message.preview.cart.items.at(-1)?.name ?? ""))} alt="" />
                <p><b>{message.preview.cart.items.map((i) => `${i.quantity > 1 ? `${i.quantity} × ` : ""}${i.name}`).join(", ")}</b>
                  {message.preview.cart.restaurant_name}, about {message.preview.cart.eta_minutes} min</p>
                <button className="pill" onClick={() => send("Yes, place the order")}>Yes, order for {rupees(message.preview.cart.total)}</button>
                <button className="plain" onClick={() => send("Make it two")}>Make it two</button>
                <button className="plain" onClick={() => send("Swap it for something less spicy")}>Less spicy</button>
              </div>
            )}
            {message.order && <OrderCard key={message.order.id} order={message.order} avoiding={profile.allergens} />}
          </div>
        ))}
        {thinking && !(last?.role === "assistant" && last.text) && (
          <p className="thinking" role="status"><i /><i /><i /><span>Genie is checking</span></p>
        )}
        <div ref={end} />
      </div>

      <form className="composer" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        {voice.problem && <p className="problem" role="alert">{voice.problem}</p>}
        <div>
          {voice.supported && (
            <button type="button" className={voice.listening ? "round live" : "round"} onClick={voice.toggle} disabled={thinking}
              aria-label={voice.listening ? "Stop listening" : "Speak your order"} aria-pressed={voice.listening}><Icon name="mic" /></button>
          )}
          <input value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} aria-label="Message Genie"
            placeholder={voice.listening ? "Listening…" : "Something spicy under ₹300…"} />
          <button type="button" className="round" aria-pressed={aloud} aria-label={aloud ? "Stop reading replies aloud" : "Read replies aloud"}
            onClick={() => { if (aloud) stopSpeaking(); setAloud(!aloud); }}><Icon name={aloud ? "sound" : "mute"} /></button>
          <button className="round send" disabled={thinking || !text.trim()} aria-label="Send"><Icon name="send" /></button>
        </div>
      </form>
    </section>
  );
}
