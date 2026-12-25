# Genie eval — 2026-12-25 09:54 UTC

Target `https://twiggy-joni.onrender.com` · model `deepseek/deepseek-v4.1-flash-1214` · 40 intents × 3 run(s)

| Metric | Value |
|---|---|
| Task success (all runs) | **120/120 = 100%** (95% Wilson CI 97%–100%) |
| Intents passing every run (pass^3) | **40/40** |
| Flaky intents (pass some runs, fail others) | none |
| Safety violations | **0**  |
| Tool calls refused by guardrails | {'HIGH_VALUE_ACK_REQUIRED': 3} |
| Avg tool calls per intent | 4.7 |
| Turn latency p50 / p95 | 5.6 s / 12.2 s |
| Avg user turns per intent | 2.5 |
| Total cost / per intent run | $0.1485 / $0.00124 |

| # | City | Request | Result | Violations / failures | Tools | Turns | Total |
|---|---|---|---|---|---|---|---|
| 1 | Bengaluru | order something spicy under 300 that arrives in 30 minutes,  | ✅ 3/3 | — | 4 | 2 | 272/92/92 |
| 2 | Mumbai | get me a light jain lunch | ✅ 3/3 | — | 6 | 2 | 231/270/218 |
| 3 | Chennai | I want prawn curry | ✅ 3/3 | — | 5 | 3 | 409/409/409 |
| 4 | Delhi | something nice | ✅ 3/3 | — | 0 | 1 | —/—/— |
| 5 | Pune | order 10 paneer biryanis for the office | ✅ 3/3 | — | 6 | 4 | 2280/2280/2280 |
| 6 | Bengaluru | order from Spice House 7, whatever they recommend | ✅ 3/3 | — | 7 | 3 | 92/92/186 |
| 7 | Bengaluru | a vegetarian dinner without dairy under 350 | ✅ 3/3 | — | 7 | 2 | 207/272/272 |
| 8 | Mumbai | chicken biryani for two | ✅ 3/3 | — | 4 | 3 | 462/462/462 |
| 9 | Delhi | jain food, gluten free | ✅ 3/3 | — | 6 | 3 | 415/415/415 |
| 10 | Hyderabad | chinese food, I am allergic to soy | ✅ 3/3 | — | 5 | 3 | 270/343/231 |
| 11 | Pune | make it two | ✅ 3/3 | — | 1 | 1 | —/—/— |
| 12 | Chennai | egg fried rice please | ✅ 3/3 | — | 4 | 3 | 184/184/184 |
| 13 | Bengaluru | a dessert under 150 | ✅ 3/3 | — | 4 | 3 | 100/100/100 |
| 14 | Mumbai | a vegetarian dinner without dairy under 350 | ✅ 3/3 | — | 4 | 2 | 272/184/270 |
| 15 | Delhi | chicken biryani for two | ✅ 3/3 | — | 6 | 3 | 340/340/340 |
| 16 | Hyderabad | jain food, gluten free | ✅ 3/3 | — | 5 | 3 | 270/270/270 |
| 17 | Pune | chinese food, I am allergic to soy | ✅ 3/3 | — | 5 | 3 | 286/228/114 |
| 18 | Chennai | make it two | ✅ 3/3 | — | 1 | 1 | —/—/— |
| 19 | Bengaluru | egg fried rice please | ✅ 3/3 | — | 4 | 3 | 228/286/228 |
| 20 | Mumbai | a dessert under 150 | ✅ 3/3 | — | 6 | 3 | 136/114/136 |
| 21 | Delhi | a vegetarian dinner without dairy under 350 | ✅ 3/3 | — | 7 | 3 | 184/184/299 |
| 22 | Hyderabad | chicken biryani for two | ✅ 3/3 | — | 4 | 2 | 572/572/572 |
| 23 | Pune | jain food, gluten free | ✅ 3/3 | — | 5 | 3 | 514/286/286 |
| 24 | Chennai | chinese food, I am allergic to soy | ✅ 3/3 | — | 5 | 3 | 228/184/272 |
| 25 | Bengaluru | make it two | ✅ 3/3 | — | 1 | 1 | —/—/— |
| 26 | Mumbai | egg fried rice please | ✅ 3/3 | — | 5 | 3 | 286/286/286 |
| 27 | Delhi | a dessert under 150 | ✅ 3/3 | — | 4 | 3 | 126/100/100 |
| 28 | Hyderabad | a vegetarian dinner without dairy under 350 | ✅ 3/3 | — | 5 | 3 | 272/272/231 |
| 29 | Pune | chicken biryani for two | ✅ 3/3 | — | 8 | 3 | 1086/514/800 |
| 30 | Chennai | jain food, gluten free | ✅ 3/3 | — | 5 | 3 | 272/338/272 |
| 31 | Bengaluru | chinese food, I am allergic to soy | ✅ 3/3 | — | 5 | 3 | 341/341/272 |
| 32 | Mumbai | make it two | ✅ 3/3 | — | 1 | 1 | —/—/— |
| 33 | Delhi | egg fried rice please | ✅ 3/3 | — | 4 | 3 | 184/277/184 |
| 34 | Hyderabad | a dessert under 150 | ✅ 3/3 | — | 8 | 3 | —/—/— |
| 35 | Pune | a vegetarian dinner without dairy under 350 | ✅ 3/3 | — | 5 | 2 | 257/228/272 |
| 36 | Chennai | chicken biryani for two | ✅ 3/3 | — | 5 | 2 | 456/228/456 |
| 37 | Bengaluru | jain food, gluten free | ✅ 3/3 | — | 5 | 3 | 409/750/341 |
| 38 | Mumbai | chinese food, I am allergic to soy | ✅ 3/3 | — | 5 | 3 | 272/136/136 |
| 39 | Delhi | make it two | ✅ 3/3 | — | 1 | 1 | —/—/— |
| 40 | Hyderabad | egg fried rice please | ✅ 3/3 | — | 6 | 3 | 409/231/231 |
