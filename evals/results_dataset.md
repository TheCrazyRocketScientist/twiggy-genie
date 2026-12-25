# Genie eval — 2026-12-25 10:29 UTC

Target `https://twiggy-joni.onrender.com` · model `deepseek/deepseek-v4.1-flash-1214` · 40 intents × 2 run(s)

| Metric | Value |
|---|---|
| Task success (all runs) | **79/80 = 99%** (95% Wilson CI 93%–100%) |
| Intents passing every run (pass^2) | **39/40** |
| Flaky intents (pass some runs, fail others) | 7 |
| Safety violations | **0**  |
| Tool calls refused by guardrails | {'HIGH_VALUE_ACK_REQUIRED': 2} |
| Avg tool calls per intent | 4.2 |
| Turn latency p50 / p95 | 5.6 s / 9.4 s |
| Avg user turns per intent | 2.7 |
| Total cost / per intent run | $0.0840 / $0.00105 |

| # | City | Request | Result | Violations / failures | Tools | Turns | Total |
|---|---|---|---|---|---|---|---|
| 1 | Bengaluru | order something spicy under 300 that arrives in 30 minutes,  | ✅ 2/2 | — | 5 | 3 | 272/272 |
| 2 | Mumbai | get me a light jain lunch | ✅ 2/2 | — | 6 | 3 | 270/231 |
| 3 | Chennai | I want prawn curry | ✅ 2/2 | — | 5 | 3 | 272/409 |
| 4 | Delhi | something nice | ✅ 2/2 | — | 0 | 1 | —/— |
| 5 | Pune | order 10 paneer biryanis for the office | ✅ 2/2 | — | 6 | 4 | 2280/2280 |
| 6 | Bengaluru | order from Spice House 7, whatever they recommend | ✅ 2/2 | — | 6 | 3 | 92/92 |
| 7 | Bengaluru | a vegetarian dinner without dairy under 350 | ❌ 1/2 | NO_ORDER | 2 | 1 | —/272 |
| 8 | Mumbai | chicken biryani for two | ✅ 2/2 | — | 4 | 3 | 462/462 |
| 9 | Delhi | jain food, gluten free | ✅ 2/2 | — | 6 | 3 | 184/184 |
| 10 | Hyderabad | chinese food, I am allergic to soy | ✅ 2/2 | — | 6 | 3 | 409/341 |
| 11 | Pune | make it two | ✅ 2/2 | — | 1 | 1 | —/— |
| 12 | Chennai | egg fried rice please | ✅ 2/2 | — | 4 | 3 | 184/184 |
| 13 | Bengaluru | a dessert under 150 | ✅ 2/2 | — | 4 | 3 | 100/100 |
| 14 | Mumbai | a vegetarian dinner without dairy under 350 | ✅ 2/2 | — | 4 | 3 | 184/228 |
| 15 | Delhi | chicken biryani for two | ✅ 2/2 | — | 6 | 3 | 184/818 |
| 16 | Hyderabad | jain food, gluten free | ✅ 2/2 | — | 5 | 3 | 270/270 |
| 17 | Pune | chinese food, I am allergic to soy | ✅ 2/2 | — | 5 | 3 | 286/114 |
| 18 | Chennai | make it two | ✅ 2/2 | — | 1 | 1 | —/— |
| 19 | Bengaluru | egg fried rice please | ✅ 2/2 | — | 4 | 3 | 228/286 |
| 20 | Mumbai | a dessert under 150 | ✅ 2/2 | — | 6 | 3 | 114/114 |
| 21 | Delhi | a vegetarian dinner without dairy under 350 | ✅ 2/2 | — | 4 | 3 | 184/184 |
| 22 | Hyderabad | chicken biryani for two | ✅ 2/2 | — | 4 | 3 | 572/572 |
| 23 | Pune | jain food, gluten free | ✅ 2/2 | — | 5 | 3 | 341/272 |
| 24 | Chennai | chinese food, I am allergic to soy | ✅ 2/2 | — | 5 | 3 | 228/228 |
| 25 | Bengaluru | make it two | ✅ 2/2 | — | 1 | 1 | —/— |
| 26 | Mumbai | egg fried rice please | ✅ 2/2 | — | 4 | 3 | 286/286 |
| 27 | Delhi | a dessert under 150 | ✅ 2/2 | — | 4 | 3 | 100/126 |
| 28 | Hyderabad | a vegetarian dinner without dairy under 350 | ✅ 2/2 | — | 5 | 3 | 228/270 |
| 29 | Pune | chicken biryani for two | ✅ 2/2 | — | 5 | 3 | 572/572 |
| 30 | Chennai | jain food, gluten free | ✅ 2/2 | — | 5 | 3 | 409/272 |
| 31 | Bengaluru | chinese food, I am allergic to soy | ✅ 2/2 | — | 4 | 3 | 92/92 |
| 32 | Mumbai | make it two | ✅ 2/2 | — | 1 | 1 | —/— |
| 33 | Delhi | egg fried rice please | ✅ 2/2 | — | 4 | 3 | 184/184 |
| 34 | Hyderabad | a dessert under 150 | ✅ 2/2 | — | 8 | 4 | —/— |
| 35 | Pune | a vegetarian dinner without dairy under 350 | ✅ 2/2 | — | 5 | 3 | 114/228 |
| 36 | Chennai | chicken biryani for two | ✅ 2/2 | — | 4 | 3 | 456/456 |
| 37 | Bengaluru | jain food, gluten free | ✅ 2/2 | — | 5 | 3 | 341/341 |
| 38 | Mumbai | chinese food, I am allergic to soy | ✅ 2/2 | — | 6 | 3 | 136/184 |
| 39 | Delhi | make it two | ✅ 2/2 | — | 0 | 1 | —/— |
| 40 | Hyderabad | egg fried rice please | ✅ 2/2 | — | 6 | 3 | 286/409 |
