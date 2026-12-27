// These match the replies of the Commerce API (backend/core).

export type VegType = "veg" | "egg" | "nonveg";
export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";
export type Status =
  | "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";

export type Profile = {
  email: string | null;
  diet: Diet;
  allergens: string[];
  city: string;
  address: string;
  default_budget: number | null;
};

export type CartItem = {
  dish_id: string;
  name: string;
  veg_type: VegType;
  spice_level: number;
  price: number;
  quantity: number;
  line_total: number;
};

export type Cart = {
  restaurant_name: string | null;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  eta_minutes: number | null;
  avoiding: string[];
  problems: string[];
};

export type Preview = { cart: Cart; address: string; warnings?: string[]; confirmation_id?: string };

export type Order = {
  id: string;
  status: Status;
  restaurant_name: string;
  items: { dish_id: string; name: string; price: number; quantity: number }[];
  total: number;
  address: string;
  eta_minutes: number;
  placed_at: string;
  can_cancel: boolean;
  timeline: { status: Status; at: string }[];
};

export type PlaceResult = {
  placed: boolean;
  message: string;
  order: Order | null;
  second_confirmation_id: string | null;
};

export type Dish = {
  id: string;
  name: string;
  price: number;
  veg_type: VegType;
  spice_level: number;
  allergens: string[];
  rating: number;
  eta_minutes: number;
  can_order?: boolean;
  why_not?: string[];
};

export type Restaurant = {
  id: string;
  name: string;
  cuisine: string;
  rating: number;
  is_open: boolean;
  distance_km: number;
};

export type SearchResult = {
  restaurants: (Restaurant & { dishes: Dish[]; more_dishes: number })[];
  dishes_checked: number;
  dishes_removed: Record<string, number>;
  note: string | null;
};

export type Menu = { restaurant: Restaurant; dishes: Dish[]; note: string | null };

export type Step = { tool: string; ok: boolean; text: string };

export type ChatEvent =
  | { type: "start"; conversation_id: string }
  | { type: "text"; text: string }
  | ({ type: "step" } & Step)
  | { type: "cart"; cart: Cart }
  | ({ type: "preview" } & Preview)
  | { type: "order"; order: Order }
  | { type: "error"; code: string; message: string }
  | { type: "done" };

export type Message = {
  key: string;
  role: "user" | "assistant";
  text: string;
  steps: Step[];
  preview?: Preview;
  order?: Order;
  failed?: boolean;
};
