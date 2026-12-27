"use client";

import { useEffect, useState } from "react";
import { api, ApiError, errorText, rupees, stream, words } from "@/lib/api";
import { bowlFor, colours, picture } from "@/lib/bowls";
import type { Order, Status } from "@/lib/types";

const STAGES: [Status, string][] = [
  ["PLACED", "Placed"], ["ACCEPTED", "Accepted"], ["PREPARING", "Cooking"],
  ["OUT_FOR_DELIVERY", "On the way"], ["DELIVERED", "Delivered"],
];
const NEWS: Record<Status, string> = {
  PLACED: "Sent to the restaurant",
  ACCEPTED: "The restaurant said yes",
  PREPARING: "Your food is being cooked",
  OUT_FOR_DELIVERY: "Your food is on the way",
  DELIVERED: "Delivered. Enjoy!",
  CANCELLED: "Cancelled",
};
export const isActive = (order: Order) => order.status !== "DELIVERED" && order.status !== "CANCELLED";

/** An order that updates itself. The server pushes each new status. */
export function OrderCard({ order: first, avoiding }: { order: Order; avoiding?: string[] }) {
  const [order, setOrder] = useState(first);
  const [problem, setProblem] = useState("");
  const [cancelling, setCancelling] = useState(false);

  useEffect(() => {
    if (!isActive(first)) return;
    const stop = new AbortController();
    (async () => {
      // The server ends each stream after 100 seconds, so connect again until the food arrives.
      while (!stop.signal.aborted) {
        try {
          for await (const update of stream<Order>("GET", `/api/orders/${first.id}/events`, undefined, stop.signal)) {
            setOrder(update);
            if (!isActive(update)) return;
          }
        } catch (error) {
          if (stop.signal.aborted || (error instanceof ApiError && [401, 404].includes(error.status))) return;
          await new Promise((resolve) => setTimeout(resolve, 4000));
        }
      }
    })();
    return () => stop.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [first.id]);

  async function cancel() {
    setCancelling(true);
    setProblem("");
    try {
      setOrder(await api<Order>("POST", `/api/orders/${order.id}/cancel`));
    } catch (error) {
      setProblem(errorText(error));
    }
    setCancelling(false);
  }

  const reached = STAGES.findIndex(([status]) => status === order.status);
  const bowl = bowlFor(order.items[0]?.name ?? "");
  return (
    <article className={`order ${order.status.toLowerCase()}`} style={colours(bowl)}>
      <img src={picture(bowl)} alt="" />
      <header>
        <strong aria-live="polite">{NEWS[order.status]}</strong>
        <span>{order.id}</span>
      </header>
      {order.status !== "CANCELLED" && (
        <ol className="stages">
          {STAGES.map(([status, label], n) => (
            <li key={status} className={n < reached ? "done" : n === reached ? "done now" : ""}
              aria-current={n === reached ? "step" : undefined}>{label}</li>
          ))}
        </ol>
      )}
      <p>
        {order.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")} from {order.restaurant_name}
        <br />{rupees(order.total)}, to {order.address}
      </p>
      {avoiding && order.status !== "CANCELLED" && (
        <p className="note">Garam garam kha lena.{avoiding.length > 0 && ` No ${avoiding.map(words).join(", no ")}, I checked twice.`}<b>Maa</b></p>
      )}
      {order.can_cancel && (
        <button className="plain" onClick={cancel} disabled={cancelling}>{cancelling ? "Cancelling…" : "Cancel order"}</button>
      )}
      {problem && <p className="problem" role="alert">{problem}</p>}
    </article>
  );
}
