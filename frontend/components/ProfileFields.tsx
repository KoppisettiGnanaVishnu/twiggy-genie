"use client";

import { words } from "@/lib/api";
import type { Diet } from "@/lib/types";

export const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS: [Diet, string][] = [
  ["veg", "Veg"], ["jain", "Jain"], ["eggetarian", "Veg + egg"], ["nonveg", "Non-veg"],
];
const ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"];

export type ProfileValues = {
  diet: Diet; allergens: string[]; city: string; address: string; default_budget: number | null;
};
export const EMPTY_PROFILE: ProfileValues = {
  diet: "veg", allergens: [], city: "Bengaluru", address: "", default_budget: 500,
};

type FoodRules = { diet: Diet; allergens: string[] };

/** Diet and allergens, for an account or for a guest at a friend's table. */
export function FoodFields({ value, onChange }: { value: FoodRules; onChange: (change: Partial<FoodRules>) => void }) {
  return (
    <>
      <fieldset>
        <legend>I eat</legend>
        <div className="choices">
          {DIETS.map(([diet, label]) => (
            <label key={diet} className="choice">
              <input type="radio" name="diet" checked={value.diet === diet} onChange={() => onChange({ diet })} />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>Never give me</legend>
        <div className="choices">
          {ALLERGENS.map((name) => (
            <label key={name} className="choice never">
              <input type="checkbox" checked={value.allergens.includes(name)}
                onChange={(e) => onChange({
                  allergens: e.target.checked
                    ? [...value.allergens, name] : value.allergens.filter((a) => a !== name),
                })} />
              {words(name)}
            </label>
          ))}
        </div>
      </fieldset>
    </>
  );
}

/** The same fields for signing up and for editing a profile. */
export function ProfileFields({ value, onChange }: {
  value: ProfileValues; onChange: (value: ProfileValues) => void;
}) {
  const set = (change: Partial<ProfileValues>) => onChange({ ...value, ...change });
  return (
    <>
      <FoodFields value={value} onChange={set} />
      <div className="pair">
        <label className="field">City
          <select value={value.city} onChange={(e) => set({ city: e.target.value, address: "" })}>
            {CITIES.map((city) => <option key={city}>{city}</option>)}
          </select>
        </label>
        <label className="field">Usual budget (₹)
          <input type="number" min={1} max={100000} inputMode="numeric" value={value.default_budget ?? ""}
            onChange={(e) => set({ default_budget: e.target.value ? Number(e.target.value) : null })} />
        </label>
      </div>
      <label className="field">Delivery address
        <input maxLength={300} autoComplete="street-address" placeholder="Flat, street, area"
          value={value.address} onChange={(e) => set({ address: e.target.value })} />
      </label>
    </>
  );
}
