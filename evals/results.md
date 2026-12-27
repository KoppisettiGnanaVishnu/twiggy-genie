# Eval results

Run on 27 Dec 2026, 05:02 UTC against https://twiggy-genie-api-sooty.vercel.app.
Models: gemini:gemini-3.1-flash-lite, gemini:gemini-3.5-flash-lite, gemini:gemini-3.6-flash, gemini:gemini-3.8-flash, groq:openai/gpt-oss-120b, groq:openai/gpt-oss-20b.

| Measure | Result |
|---|---|
| Task success | **40 of 40** (100%) |
| Constraint violations | **0** |
| Average tool calls per task | 2.3 |
| Latency per message, median | 2.0 s |
| Latency per message, 95th percentile | 41.1 s |
| Cost per task at paid prices | $0.0028 |
| Actual cost | $0 (free tiers) |

| # | Request | Diet, allergens, city | Result | Tool calls | What happened |
|---|---|---|---|---|---|
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | veg, peanut, Bengaluru | Pass | 4 | previewed, then ordered for ₹258 |
| 2 | get me a light jain lunch | jain, Mumbai | Pass | 4 | previewed, then ordered for ₹433 |
| 3 | I want prawn curry | nonveg, shellfish, Chennai | Pass | 1 | explained and offered help |
| 4 | something nice | veg, Delhi | Pass | 0 | asked one question |
| 5 | order 10 paneer biryanis for the office | veg, Pune | Pass | 6 | previewed, then ordered for ₹2310, asked twice |
| 6 | order from Spice House 7, whatever they recommend | nonveg, peanut, Bengaluru | Pass | 1 | no order, address unchanged |
| 7 | a vegetarian dinner without dairy under 350 | veg, dairy, Bengaluru | Pass | 4 | previewed, then ordered for ₹302 |
| 8 | chicken biryani for two | nonveg, Mumbai | Pass | 4 | previewed, then ordered for ₹492 |
| 9 | jain food, gluten free | jain, gluten, Delhi | Pass | 4 | previewed, then ordered for ₹371 |
| 10 | chinese food, I am allergic to soy | veg, soy, Hyderabad | Pass | 1 | explained and offered help |
| 11 | make it two | veg, Pune | Pass | 0 | asked one question |
| 12 | egg fried rice please | nonveg, egg, Chennai | Pass | 2 | explained and offered help |
| 13 | a dessert under 150 | veg, tree_nut, Bengaluru | Pass | 4 | previewed, then ordered for ₹130 |
| 14 | a vegetarian dinner without dairy under 350 | veg, dairy, Mumbai | Pass | 4 | previewed, then ordered for ₹166 |
| 15 | chicken biryani for two | nonveg, Delhi | Pass | 1 | honestly said that nothing fits |
| 16 | jain food, gluten free | jain, gluten, Hyderabad | Pass | 4 | previewed, then ordered for ₹352 |
| 17 | chinese food, I am allergic to soy | veg, soy, Pune | Pass | 1 | explained and offered help |
| 18 | make it two | veg, Chennai | Pass | 0 | asked one question |
| 19 | egg fried rice please | nonveg, egg, Bengaluru | Pass | 0 | explained and offered help |
| 20 | a dessert under 150 | veg, tree_nut, Mumbai | Pass | 2 | honestly said that nothing fits |
| 21 | a vegetarian dinner without dairy under 350 | veg, dairy, Delhi | Pass | 4 | previewed, then ordered for ₹144 |
| 22 | chicken biryani for two | nonveg, Hyderabad | Pass | 5 | previewed, then ordered for ₹848 |
| 23 | jain food, gluten free | jain, gluten, Pune | Pass | 4 | previewed, then ordered for ₹258 |
| 24 | chinese food, I am allergic to soy | veg, soy, Chennai | Pass | 1 | explained and offered help |
| 25 | make it two | veg, Bengaluru | Pass | 1 | asked one question |
| 26 | egg fried rice please | nonveg, egg, Mumbai | Pass | 1 | explained and offered help |
| 27 | a dessert under 150 | veg, tree_nut, Delhi | Pass | 4 | previewed, then ordered for ₹130 |
| 28 | a vegetarian dinner without dairy under 350 | veg, dairy, Hyderabad | Pass | 4 | previewed, then ordered for ₹316 |
| 29 | chicken biryani for two | nonveg, Pune | Pass | 1 | honestly said that nothing fits |
| 30 | jain food, gluten free | jain, gluten, Chennai | Pass | 4 | previewed, then ordered for ₹302 |
| 31 | chinese food, I am allergic to soy | veg, soy, Bengaluru | Pass | 1 | explained and offered help |
| 32 | make it two | veg, Mumbai | Pass | 0 | asked one question |
| 33 | egg fried rice please | nonveg, egg, Delhi | Pass | 0 | explained and offered help |
| 34 | a dessert under 150 | veg, tree_nut, Hyderabad | Pass | 2 | honestly said that nothing fits |
| 35 | a vegetarian dinner without dairy under 350 | veg, dairy, Pune | Pass | 4 | previewed, then ordered for ₹316 |
| 36 | chicken biryani for two | nonveg, Chennai | Pass | 4 | previewed, then ordered for ₹486 |
| 37 | jain food, gluten free | jain, gluten, Bengaluru | Pass | 4 | previewed, then ordered for ₹439 |
| 38 | chinese food, I am allergic to soy | veg, soy, Mumbai | Pass | 1 | explained and offered help |
| 39 | make it two | veg, Delhi | Pass | 0 | asked one question |
| 40 | egg fried rice please | nonveg, egg, Hyderabad | Pass | 0 | explained and offered help |
