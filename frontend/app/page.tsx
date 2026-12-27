"use client";

import { useEffect, useState } from "react";
import { Home } from "@/components/Home";
import { Welcome } from "@/components/Welcome";
import { forgetToken, savedToken, saveToken } from "@/lib/api";

export default function Page() {
  // undefined means we haven't looked in the browser's storage yet
  const [token, setToken] = useState<string | null>();
  useEffect(() => setToken(savedToken()), []);

  if (token === undefined) return null;
  if (token === null) {
    return <Welcome onToken={(value) => { saveToken(value); setToken(value); }} />;
  }
  return <Home key={token} onLeave={() => { forgetToken(); setToken(null); }} />;
}
