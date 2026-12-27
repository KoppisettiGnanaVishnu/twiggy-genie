"use client";

import { useEffect, useState } from "react";
import { type Bowl, colours, picture } from "@/lib/bowls";

/** A bowl on its own colour. When the bowl changes, the new colour spreads out from it. */
export function Field({ bowl }: { bowl: Bowl }) {
  const [layers, setLayers] = useState([{ id: 0, bowl }]);
  const top = layers[layers.length - 1];
  if (top.bowl !== bowl) setLayers([...layers, { id: top.id + 1, bowl }]);

  useEffect(() => {
    if (layers.length < 2) return;
    const timer = setTimeout(() => setLayers((all) => all.slice(-1)), 1800);
    return () => clearTimeout(timer);
  }, [layers]);

  return (
    <div className="field-stack" aria-hidden="true">
      {layers.map((layer) => (
        <div key={layer.id} className={layer.id ? "layer in" : "layer"} style={colours(layer.bowl)}>
          <img src={picture(layer.bowl, "large")} alt="" />
        </div>
      ))}
    </div>
  );
}
