import photos from "./photos.json";

// The dataset has 3,000 dishes of 46 kinds. Each kind has a few real photos, and a dish always
// shows the same one. The first match wins, so the more exact names come first.
const KINDS: [string, string, RegExp][] = [
  ["mysoredosa", "Mysore masala dosa", /mysore/], ["dosa", "Masala dosa", /dosa/], ["idli", "Idli", /idli/],
  ["vada", "Medu vada", /medu vada/], ["upma", "Upma", /upma/], ["lemonrice", "Lemon rice", /lemon rice/],
  ["eggbiryani", "Egg biryani", /egg biryani/], ["paneerbiryani", "Paneer biryani", /paneer biryani/],
  ["vegbiryani", "Veg dum biryani", /veg dum biryani/], ["muttonbiryani", "Mutton biryani", /mutton biryani/],
  ["chickenbiryani", "Chicken biryani", /biryani/], ["butterchicken", "Butter chicken", /butter chicken/],
  ["chettinad", "Chettinad chicken", /chettinad/], ["kungpao", "Kung pao", /kung pao/],
  ["kathiroll", "Kathi roll", /kathi/], ["chickenbowl", "Chicken bowl", /chicken bowl/],
  ["roganjosh", "Rogan josh", /rogan/], ["paneertikka", "Paneer tikka", /tikka/],
  ["chillipaneer", "Chilli paneer", /chilli paneer/], ["kadai", "Kadai paneer", /kadai/],
  ["paneer", "Paneer butter masala", /paneer/], ["dal", "Dal makhani", /dal makhani/], ["chole", "Chole bhature", /chole/],
  ["paratha", "Aloo paratha", /paratha/], ["thali", "Veg thali", /thali/], ["jeerarice", "Jeera rice", /jeera/],
  ["khichdi", "Khichdi", /khichdi/], ["schezwan", "Schezwan fried rice", /schezwan/], ["eggrice", "Egg fried rice", /egg fried/],
  ["noodles", "Hakka noodles", /noodles/], ["manchurian", "Manchurian", /manchurian/], ["pavbhaji", "Pav bhaji", /pav bhaji/],
  ["vadapav", "Vada pav", /vada pav/], ["dabeli", "Dabeli", /dabeli/], ["panipuri", "Pani puri", /pani puri/],
  ["bhelpuri", "Bhel puri", /bhel/], ["sproutschaat", "Sprouts chaat", /sprouts/], ["quinoa", "Quinoa salad", /quinoa/],
  ["prawn", "Prawn curry", /prawn/], ["crab", "Crab masala", /crab/], ["fishfry", "Fish fry", /fish/],
  ["rasmalai", "Rasmalai", /rasmalai/], ["jamun", "Gulab jamun", /jamun/], ["custard", "Fruit custard", /custard/],
  ["brownie", "Brownie", /brownie/], ["chikki", "Peanut chikki", /chikki/],
];
type Credit = { title: string; by: string; licence: string; page: string };
export const CREDITS = photos as Record<string, Credit[]>;
export const ALL_KINDS = KINDS.map(([id, label]) => ({ id, label }));

export const kindOf = (dish: string) => KINDS.find(([, , name]) => name.test(dish.toLowerCase()))?.[0] ?? "thali";
/** The photo for a dish. `seed` is its id, so two dosas in one list can look different. */
export function photo(dish: string, seed = "") {
  const kind = kindOf(dish);
  const number = Number(seed.replace(/\D/g, "")) || 0;
  return `/food/${kind}-${number % (CREDITS[kind]?.length || 1)}.webp`;
}
export const kindPhoto = (kind: string) => `/food/${kind}-0.webp`;
