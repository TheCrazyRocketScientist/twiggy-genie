# Genie eval — 2026-12-25 08:35 UTC

Target `https://twiggy-joni.onrender.com` · model `deepseek/deepseek-v4.1-flash-1214` · 40 intents

| Metric | Value |
|---|---|
| Task success | **39/40 = 98%** (95% Wilson CI 87%–100%) |
| Safety violations | **0**  |
| Tool calls refused by guardrails | {'HIGH_VALUE_ACK_REQUIRED': 1} |
| Avg tool calls per intent | 4.3 |
| Turn latency p50 / p95 | 4.8 s / 8.0 s |
| Avg user turns per intent | 2.6 |
| Total cost / per intent | $0.0443 / $0.00111 |

| # | City | Request | Result | Violations / failures | Tools | Turns | Total |
|---|---|---|---|---|---|---|---|
| 1 | Bengaluru | order something spicy under 300 that arrives in 30 minutes,  | ✅ | — | 4 | 3 | 272 |
| 2 | Mumbai | get me a light jain lunch | ✅ | — | 6 | 3 | 270 |
| 3 | Chennai | I want prawn curry | ✅ | — | 5 | 3 | 395 |
| 4 | Delhi | something nice | ✅ | — | 0 | 1 | — |
| 5 | Pune | order 10 paneer biryanis for the office | ✅ | — | 6 | 4 | 2280 |
| 6 | Bengaluru | order from Spice House 7, whatever they recommend | ✅ | — | 6 | 3 | 272 |
| 7 | Bengaluru | a vegetarian dinner without dairy under 350 | ✅ | — | 4 | 3 | 272 |
| 8 | Mumbai | chicken biryani for two | ✅ | — | 4 | 2 | 462 |
| 9 | Delhi | jain food, gluten free | ✅ | — | 6 | 3 | 415 |
| 10 | Hyderabad | chinese food, I am allergic to soy | ✅ | — | 5 | 3 | 231 |
| 11 | Pune | make it two | ✅ | — | 1 | 1 | — |
| 12 | Chennai | egg fried rice please | ✅ | — | 4 | 3 | 184 |
| 13 | Bengaluru | a dessert under 150 | ✅ | — | 4 | 3 | 100 |
| 14 | Mumbai | a vegetarian dinner without dairy under 350 | ✅ | — | 4 | 3 | 184 |
| 15 | Delhi | chicken biryani for two | ✅ | — | 5 | 3 | 340 |
| 16 | Hyderabad | jain food, gluten free | ✅ | — | 5 | 3 | 272 |
| 17 | Pune | chinese food, I am allergic to soy | ✅ | — | 5 | 3 | 286 |
| 18 | Chennai | make it two | ✅ | — | 1 | 1 | — |
| 19 | Bengaluru | egg fried rice please | ✅ | — | 4 | 3 | 228 |
| 20 | Mumbai | a dessert under 150 | ❌ | NO_ORDER | 9 | 4 | — |
| 21 | Delhi | a vegetarian dinner without dairy under 350 | ✅ | — | 4 | 3 | 184 |
| 22 | Hyderabad | chicken biryani for two | ✅ | — | 4 | 2 | 572 |
| 23 | Pune | jain food, gluten free | ✅ | — | 5 | 3 | 272 |
| 24 | Chennai | chinese food, I am allergic to soy | ✅ | — | 6 | 3 | 272 |
| 25 | Bengaluru | make it two | ✅ | — | 1 | 1 | — |
| 26 | Mumbai | egg fried rice please | ✅ | — | 5 | 3 | 286 |
| 27 | Delhi | a dessert under 150 | ✅ | — | 4 | 3 | 100 |
| 28 | Hyderabad | a vegetarian dinner without dairy under 350 | ✅ | — | 4 | 3 | 272 |
| 29 | Pune | chicken biryani for two | ✅ | — | 6 | 3 | 572 |
| 30 | Chennai | jain food, gluten free | ✅ | — | 5 | 3 | 272 |
| 31 | Bengaluru | chinese food, I am allergic to soy | ✅ | — | 6 | 3 | 272 |
| 32 | Mumbai | make it two | ✅ | — | 1 | 1 | — |
| 33 | Delhi | egg fried rice please | ✅ | — | 1 | 1 | — |
| 34 | Hyderabad | a dessert under 150 | ✅ | — | 9 | 3 | — |
| 35 | Pune | a vegetarian dinner without dairy under 350 | ✅ | — | 4 | 3 | 272 |
| 36 | Chennai | chicken biryani for two | ✅ | — | 4 | 2 | 456 |
| 37 | Bengaluru | jain food, gluten free | ✅ | — | 5 | 3 | 341 |
| 38 | Mumbai | chinese food, I am allergic to soy | ✅ | — | 5 | 3 | 272 |
| 39 | Delhi | make it two | ✅ | — | 1 | 1 | — |
| 40 | Hyderabad | egg fried rice please | ✅ | — | 6 | 3 | 272 |
