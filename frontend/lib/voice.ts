"use client";

import { useEffect, useRef, useState } from "react";

// Speech recognition isn't in TypeScript's own browser types yet.
type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult: (event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
  onend: () => void;
  onerror: (event: { error: string }) => void;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

/** Turns speech into text. `onWords` runs while the user talks, `onDone` when they stop. */
export function useListening(onWords: (text: string) => void, onDone: (text: string) => void) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [problem, setProblem] = useState("");
  const current = useRef<Recognition | null>(null);

  useEffect(() => {
    setSupported("SpeechRecognition" in window || "webkitSpeechRecognition" in window);
    return () => current.current?.abort();
  }, []);

  function toggle() {
    if (listening) return current.current?.stop();
    const all = window as unknown as Record<string, new () => Recognition>;
    const recognition = new (all.SpeechRecognition ?? all.webkitSpeechRecognition)();
    let heard = "";
    recognition.lang = "en-IN"; // also copes with Hinglish
    recognition.interimResults = true;
    recognition.onresult = (event) => {
      heard = Array.from(event.results, (result) => result[0].transcript).join(" ");
      onWords(heard);
    };
    recognition.onerror = (event) => {
      if (event.error === "not-allowed") setProblem("Allow the microphone in your browser to speak.");
      else if (event.error === "no-speech") setProblem("I didn’t hear anything. Try again.");
    };
    recognition.onend = () => {
      setListening(false);
      if (heard.trim()) onDone(heard.trim());
    };
    current.current = recognition;
    setProblem("");
    setListening(true);
    recognition.start();
  }
  return { supported, listening, problem, toggle };
}

export function speak(text: string) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const speech = new SpeechSynthesisUtterance(text.replaceAll("₹", "rupees "));
  speech.lang = "en-IN";
  window.speechSynthesis.speak(speech);
}
export const stopSpeaking = () => {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
};
