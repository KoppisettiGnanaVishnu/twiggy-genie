"use client";

import { useEffect, useState } from "react";
import { api, API, errorText } from "@/lib/api";
import type { Order, Profile } from "@/lib/types";
import { Dialog } from "./bits";
import { OrderCard } from "./OrderCard";
import { ProfileFields, type ProfileValues } from "./ProfileFields";

export function ProfileDialog({ profile, onSaved, onClose }: {
  profile: Profile; onSaved: (profile: Profile) => void; onClose: () => void;
}) {
  const { diet, allergens, city, address, default_budget } = profile;
  const [value, setValue] = useState<ProfileValues>({ diet, allergens, city, address, default_budget });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    const { city: newCity, address: newAddress, ...changes } = value;
    try {
      onSaved(await api<Profile>("PATCH", "/api/profile", {
        ...changes,
        // Sending the city resets the location, so only send it when it changed.
        ...(newCity !== city && { city: newCity }),
        ...(newAddress.trim() && { address: newAddress.trim() }),
      }));
      onClose();
    } catch (error) {
      setProblem(errorText(error));
      setBusy(false);
    }
  }
  return (
    <Dialog title="Your food rules" onClose={onClose}>
      <form onSubmit={save}>
        <p className="quiet">{profile.email ?? "Guest"}. Genie and every connected assistant follow these.</p>
        <ProfileFields value={value} onChange={setValue} />
        {problem && <p className="problem" role="alert">{problem}</p>}
        <button className="primary" disabled={busy}>{busy ? "Saving…" : "Save changes"}</button>
      </form>
    </Dialog>
  );
}

export function OrdersDialog({ onClose }: { onClose: () => void }) {
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    api<Order[]>("GET", "/api/orders").then(setOrders, (error) => setProblem(errorText(error)));
  }, []);
  return (
    <Dialog title="Your orders" onClose={onClose}>
      {problem && <p className="problem" role="alert">{problem}</p>}
      {!orders && !problem && <p role="status">Loading…</p>}
      {orders?.length === 0 && <p className="quiet">No orders yet. Your first one will show up here.</p>}
      {orders?.map((order) => <OrderCard key={order.id} order={order} />)}
    </Dialog>
  );
}

export function ConnectDialog({ onClose }: { onClose: () => void }) {
  const [app, setApp] = useState<"cursor" | "claude" | "inspector">("cursor");
  const [token, setToken] = useState("");
  const [problem, setProblem] = useState("");
  const [copied, setCopied] = useState(false);

  const key = token || "YOUR_TOKEN";
  const setups = {
    cursor: ["Paste into ~/.cursor/mcp.json", JSON.stringify(
      { mcpServers: { twiggy: { url: `${API}/mcp`, headers: { Authorization: `Bearer ${key}` } } } }, null, 2)],
    claude: ["Paste into claude_desktop_config.json (needs Node.js)", JSON.stringify(
      { mcpServers: { twiggy: { command: "npx", args: ["-y", "mcp-remote", `${API}/mcp`, "--header", `Authorization: Bearer ${key}`] } } }, null, 2)],
    inspector: ["Run in a terminal",
      `npx @modelcontextprotocol/inspector --cli ${API}/mcp --transport http --header "Authorization: Bearer ${key}" --method tools/list`],
  };
  const [help, code] = setups[app];

  async function create() {
    try { setToken((await api<{ token: string }>("POST", "/api/tokens")).token); setProblem(""); }
    catch (error) { setProblem(errorText(error)); }
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch { setProblem("Copying was blocked. Select the text and copy it yourself."); }
  }
  return (
    <Dialog title="Order from your own AI assistant" onClose={onClose}>
      <p>Twiggy speaks MCP, so Claude, Cursor and others can order for you with the same food rules and the same cart.</p>
      <div className="tabs" role="group" aria-label="Assistant">
        {([["cursor", "Cursor"], ["claude", "Claude Desktop"], ["inspector", "MCP Inspector"]] as const).map(([id, label]) => (
          <button key={id} aria-pressed={app === id} onClick={() => setApp(id)}>{label}</button>
        ))}
      </div>
      <p className="quiet">{help}</p>
      <pre tabIndex={0}>{code}</pre>
      {token && <p className="warning">This token can order as you. Keep it private, because it isn’t shown again.</p>}
      {problem && <p className="problem" role="alert">{problem}</p>}
      <div className="row">
        {!token && <button className="primary" onClick={create}>Create my token</button>}
        <button className={token ? "primary" : "plain"} onClick={copy}>{copied ? "Copied" : "Copy"}</button>
      </div>
    </Dialog>
  );
}
