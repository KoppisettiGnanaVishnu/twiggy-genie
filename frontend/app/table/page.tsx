import type { Metadata } from "next";
import { FriendsTable } from "@/components/FriendsTable";

export const metadata: Metadata = {
  title: "Join the table, Twiggy Genie",
  description: "Add your dish to a friend’s order.",
  robots: { index: false },
};

export default function Page() {
  return <FriendsTable />;
}
