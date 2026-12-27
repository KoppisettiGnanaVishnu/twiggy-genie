"use client";

import { useState } from "react";
import { api, errorText } from "@/lib/api";
import type { Group, HostView } from "@/lib/types";
import { Dialog } from "./bits";

/** Opens the cart to friends and shows the link to send them. */
export function ShareDialog({ group, onStarted, onClose }: {
  group: Group | null; onStarted: (view: HostView) => void; onClose: () => void;
}) {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [problem, setProblem] = useState("");
  // The code comes after #, so browsers never send it to the website's server or its logs.
  const link = group ? `${location.origin}/table#${group.code}` : "";
  const invitation = `Khana khaya? Add your dish to my Twiggy order: ${link}`;

  async function start(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try { onStarted(await api<HostView>("POST", "/api/group", { host_name: name })); setProblem(""); }
    catch (error) { setProblem(errorText(error)); }
    setBusy(false);
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch { setProblem("Copying was blocked. Select the link and copy it yourself."); }
  }
  return (
    <Dialog title="Order with friends" onClose={onClose}>
      <p>Friends open your link, say what they can’t eat, and add dishes to this cart. Only you can place the order, and they never see your address.</p>
      {group ? (
        <>
          <div className="link">
            <input readOnly value={link} aria-label="Link for friends" onFocus={(e) => e.target.select()} />
            <button className="pill" onClick={copy}>{copied ? "Copied" : "Copy link"}</button>
          </div>
          <div className="share-row">
            <a href={`https://wa.me/?text=${encodeURIComponent(invitation)}`} target="_blank" rel="noreferrer">Send on WhatsApp</a>
            <a href={link} target="_blank" rel="noreferrer">Open it as a friend</a>
          </div>
          <p className="quiet">{group.guests.length ? `${group.guests.join(", ")} joined.` : "Nobody has joined yet."} The link works for 6 hours, or until you order.</p>
        </>
      ) : (
        <form onSubmit={start}>
          <label className="field">Your name, so friends know whose table it is
            <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={30} autoComplete="given-name" />
          </label>
          <button className="pill" disabled={busy || !name.trim()}>{busy ? "Setting the table…" : "Create the link"}</button>
        </form>
      )}
      {problem && <p className="problem" role="alert">{problem}</p>}
    </Dialog>
  );
}
