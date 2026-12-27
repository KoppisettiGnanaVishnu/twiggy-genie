import type { CSSProperties } from "react";

// Every kind of dish has a bowl in /public/bowls and brings its own colour to the screen.
// Each entry is [background, text on that background].
const COLOURS = {
  paneer: ["#f2643a", "#3a0d02"], butterchicken: ["#f5a64f", "#3c1c00"], curry: ["#b93224", "#ffffff"],
  dal: ["#6d2a45", "#ffe6ee"], chole: ["#e08a9d", "#3d0616"], paratha: ["#8fb2dd", "#0d2748"],
  thali: ["#f0a463", "#3b1800"], khichdi: ["#b3cf8e", "#1d330a"], biryani: ["#cf351f", "#ffffff"],
  paneerbiryani: ["#7fc3ca", "#062f35"], vegbiryani: ["#f8c95a", "#3d2800"], eggbiryani: ["#a5bfe6", "#10264d"],
  lemon: ["#ffd23f", "#3d2a00"], idli: ["#a9d8d3", "#0d3835"], dosa: ["#f0bd78", "#3d2204"],
  vada: ["#9fd0bb", "#0c3527"], noodles: ["#f5b452", "#3d2300"], friedrice: ["#f07a4e", "#3a1002"],
  manchurian: ["#5e3a30", "#ffeadf"], bun: ["#ee8490", "#42060f"], puri: ["#7cc2ae", "#06332a"],
  bhel: ["#cfa6da", "#351243"], roll: ["#abcb70", "#21330a"], sprouts: ["#7dbb58", "#12300a"],
  prawn: ["#62bcc0", "#03302f"], fish: ["#2f6f90", "#ffffff"], rasmalai: ["#ffe3a3", "#43290a"],
  jamun: ["#f6a9b8", "#4a0f1e"], custard: ["#b9a3db", "#25124a"], brownie: ["#f3c3bd", "#45140e"],
  chikki: ["#dfa55a", "#3b1d00"],
} satisfies Record<string, [string, string]>;
export type Bowl = keyof typeof COLOURS;

// The first match wins, so the more exact names come first.
const KINDS: [RegExp, Bowl][] = [
  [/egg biryani/, "eggbiryani"], [/paneer biryani/, "paneerbiryani"], [/veg dum biryani/, "vegbiryani"],
  [/biryani/, "biryani"], [/butter chicken/, "butterchicken"], [/kathi|roll/, "roll"], [/paneer/, "paneer"],
  [/dal/, "dal"], [/chole/, "chole"], [/paratha/, "paratha"], [/thali/, "thali"], [/lemon rice/, "lemon"],
  [/fried rice/, "friedrice"], [/jeera|khichdi|upma/, "khichdi"], [/idli/, "idli"], [/dosa/, "dosa"],
  [/medu vada/, "vada"], [/noodles/, "noodles"], [/manchurian/, "manchurian"], [/pav|dabeli/, "bun"],
  [/pani puri/, "puri"], [/bhel/, "bhel"], [/sprouts|salad/, "sprouts"], [/prawn|crab/, "prawn"],
  [/fish/, "fish"], [/rasmalai/, "rasmalai"], [/jamun/, "jamun"], [/custard/, "custard"],
  [/brownie/, "brownie"], [/chikki/, "chikki"], [/chicken|rogan|mutton/, "curry"],
];

export const bowlFor = (dish: string): Bowl =>
  KINDS.find(([pattern]) => pattern.test(dish.toLowerCase()))?.[1] ?? "thali";
export const picture = (bowl: Bowl, size: "large" | "small" = "small") => `/bowls/${bowl}${size === "small" ? "-s" : ""}.webp`;
/** The dish's colours, for the CSS of anything drawn on its background. */
export const colours = (bowl: Bowl) => {
  const [ground, ink] = COLOURS[bowl];
  const light = ["#ffffff", "#ffe6ee", "#ffeadf"].includes(ink);
  return { "--c": ground, "--ink": ink, "--on": light ? ground : "#ffffff" } as CSSProperties;
};
