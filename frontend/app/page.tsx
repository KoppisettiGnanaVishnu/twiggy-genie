"use client";

import { useEffect, useState } from "react";
import { Home } from "@/components/Home";
import { Welcome } from "@/components/Welcome";
import { forgetToken, savedToken, saveToken } from "@/lib/api";

export default function Page() {
  // undefined means we haven't looked in the browser's storage yet
  const [token, setToken] = useState<string | null>();
  const [first, setFirst] = useState<string>(); // typed on the welcome page
  useEffect(() => setToken(savedToken()), []);

  if (token === undefined) return null;
  if (token === null) {
    return <Welcome onToken={(value, message) => { saveToken(value); setFirst(message); setToken(value); }} />;
  }
  return <Home key={token} first={first} onLeave={() => { forgetToken(); setFirst(undefined); setToken(null); }} />;
}
