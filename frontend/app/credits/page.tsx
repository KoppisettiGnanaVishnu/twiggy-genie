import type { Metadata } from "next";
import Link from "next/link";
import { ALL_KINDS, CREDITS } from "@/lib/food";

export const metadata: Metadata = { title: "Photo credits, Twiggy Genie" };

export default function Credits() {
  const labels = Object.fromEntries(ALL_KINDS.map(({ id, label }) => [id, label]));
  return (
    <main className="credits">
      <Link href="/">Back to Twiggy Genie</Link>
      <h1>Photo credits</h1>
      <p>Every food photo is real and freely licensed, from Wikimedia Commons. They were cropped and resized, and some were cut out from their background. Thank you to the photographers.</p>
      {Object.entries(CREDITS).map(([kind, photos]) => (
        <section key={kind}>
          <h2>{labels[kind] ?? "Large photos and cut-outs"}</h2>
          <ul>{photos.map((p) => <li key={p.page}><a href={p.page}>{p.title}</a> by {p.by || "an unnamed author"}, {p.licence}</li>)}</ul>
        </section>
      ))}
    </main>
  );
}
