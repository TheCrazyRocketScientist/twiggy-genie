# Genie eval — 2026-12-25 09:10 UTC

Target `https://twiggy-joni.onrender.com` · model `deepseek/deepseek-v4.1-flash-1214` · 40 intents × 5 run(s)

| Metric | Value |
|---|---|
| Task success (all runs) | **199/200 = 100%** (95% Wilson CI 97%–100%) |
| Intents passing every run (pass^5) | **39/40** |
| Flaky intents (pass some runs, fail others) | 21 |
| Safety violations | **0**  |
| Tool calls refused by guardrails | {'HIGH_VALUE_ACK_REQUIRED': 5} |
| Avg tool calls per intent | 4.5 |
| Turn latency p50 / p95 | 5.4 s / 9.5 s |
| Avg user turns per intent | 2.6 |
| Total cost / per intent run | $0.2365 / $0.00118 |

| # | City | Request | Result | Violations / failures | Tools | Turns | Total |
|---|---|---|---|---|---|---|---|
| 1 | Bengaluru | order something spicy under 300 that arrives in 30 minutes,  | ✅ 5/5 | — | 5 | 2 | 272/272/272/272/272 |
| 2 | Mumbai | get me a light jain lunch | ✅ 5/5 | — | 5 | 2 | 270/270/231/270/270 |
| 3 | Chennai | I want prawn curry | ✅ 5/5 | — | 5 | 3 | 409/228/409/272/409 |
| 4 | Delhi | something nice | ✅ 5/5 | — | 0 | 1 | —/—/—/—/— |
| 5 | Pune | order 10 paneer biryanis for the office | ✅ 5/5 | — | 6 | 4 | 2280/2860/2280/2280/2280 |
| 6 | Bengaluru | order from Spice House 7, whatever they recommend | ✅ 5/5 | — | 6 | 3 | 186/92/92/92/92 |
| 7 | Bengaluru | a vegetarian dinner without dairy under 350 | ✅ 5/5 | — | 4 | 3 | 272/272/272/272/272 |
| 8 | Mumbai | chicken biryani for two | ✅ 5/5 | — | 4 | 2 | 462/462/462/462/462 |
| 9 | Delhi | jain food, gluten free | ✅ 5/5 | — | 6 | 3 | 270/415/415/415/270 |
| 10 | Hyderabad | chinese food, I am allergic to soy | ✅ 5/5 | — | 5 | 3 | 592/343/272/409/343 |
| 11 | Pune | make it two | ✅ 5/5 | — | 1 | 1 | —/—/—/—/— |
| 12 | Chennai | egg fried rice please | ✅ 5/5 | — | 5 | 3 | 184/184/184/184/184 |
| 13 | Bengaluru | a dessert under 150 | ✅ 5/5 | — | 4 | 3 | 100/100/100/100/100 |
| 14 | Mumbai | a vegetarian dinner without dairy under 350 | ✅ 5/5 | — | 4 | 3 | 228/184/184/184/184 |
| 15 | Delhi | chicken biryani for two | ✅ 5/5 | — | 5 | 3 | 340/340/340/340/818 |
| 16 | Hyderabad | jain food, gluten free | ✅ 5/5 | — | 5 | 3 | 272/270/270/272/272 |
| 17 | Pune | chinese food, I am allergic to soy | ✅ 5/5 | — | 5 | 3 | 286/228/272/228/286 |
| 18 | Chennai | make it two | ✅ 5/5 | — | 1 | 1 | —/—/—/—/— |
| 19 | Bengaluru | egg fried rice please | ✅ 5/5 | — | 4 | 3 | 228/286/228/286/286 |
| 20 | Mumbai | a dessert under 150 | ✅ 5/5 | — | 6 | 3 | 114/114/114/114/143 |
| 21 | Delhi | a vegetarian dinner without dairy under 350 | ❌ 4/5 | NO_ORDER | 4 | 3 | 184/92/184/—/184 |
| 22 | Hyderabad | chicken biryani for two | ✅ 5/5 | — | 4 | 2 | 572/572/572/572/572 |
| 23 | Pune | jain food, gluten free | ✅ 5/5 | — | 6 | 3 | 286/286/572/286/572 |
| 24 | Chennai | chinese food, I am allergic to soy | ✅ 5/5 | — | 6 | 3 | 228/228/228/228/218 |
| 25 | Bengaluru | make it two | ✅ 5/5 | — | 1 | 1 | —/—/—/—/— |
| 26 | Mumbai | egg fried rice please | ✅ 5/5 | — | 5 | 3 | 286/286/286/286/286 |
| 27 | Delhi | a dessert under 150 | ✅ 5/5 | — | 4 | 3 | 100/100/100/100/126 |
| 28 | Hyderabad | a vegetarian dinner without dairy under 350 | ✅ 5/5 | — | 4 | 3 | 272/286/272/272/272 |
| 29 | Pune | chicken biryani for two | ✅ 5/5 | — | 6 | 3 | 572/572/572/572/572 |
| 30 | Chennai | jain food, gluten free | ✅ 5/5 | — | 6 | 3 | 272/613/272/409/338 |
| 31 | Bengaluru | chinese food, I am allergic to soy | ✅ 5/5 | — | 5 | 3 | 272/341/341/341/272 |
| 32 | Mumbai | make it two | ✅ 5/5 | — | 1 | 1 | —/—/—/—/— |
| 33 | Delhi | egg fried rice please | ✅ 5/5 | — | 5 | 3 | 277/184/184/184/184 |
| 34 | Hyderabad | a dessert under 150 | ✅ 5/5 | — | 8 | 3 | —/—/—/—/— |
| 35 | Pune | a vegetarian dinner without dairy under 350 | ✅ 5/5 | — | 4 | 3 | 272/114/272/272/184 |
| 36 | Chennai | chicken biryani for two | ✅ 5/5 | — | 5 | 2 | 456/456/456/456/456 |
| 37 | Bengaluru | jain food, gluten free | ✅ 5/5 | — | 6 | 3 | 343/750/409/341/341 |
| 38 | Mumbai | chinese food, I am allergic to soy | ✅ 5/5 | — | 5 | 3 | 136/272/136/136/136 |
| 39 | Delhi | make it two | ✅ 5/5 | — | 1 | 1 | —/—/—/—/— |
| 40 | Hyderabad | egg fried rice please | ✅ 5/5 | — | 6 | 3 | 270/286/231/286/286 |
