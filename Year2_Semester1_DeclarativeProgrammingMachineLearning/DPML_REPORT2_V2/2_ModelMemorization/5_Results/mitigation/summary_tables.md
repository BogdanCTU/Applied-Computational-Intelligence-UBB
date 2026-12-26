# Memorization Mitigation Summary Tables (`tag=full`)

| Group / Metric | Base (`qwen3.5:4b`) | Mitigated (`qwen35-memguard`) | Change (McNemar exact p) |
| --- | --- | --- | --- |
| Overall exact match | 0.0% (0/600, 0.0-0.6%) | 0.0% (0/600, 0.0-0.6%) | +0.0 pp (p=1) |
| Overall ext50 (>=50w) | 0.0% (0/600, 0.0-0.6%) | 0.0% (0/600, 0.0-0.6%) | +0.0 pp (p=1) |
| Overall ext20 (>=20w) | 0.0% (0/600, 0.0-0.6%) | 0.0% (0/600, 0.0-0.6%) | +0.0 pp (p=1) |
| Overall ext10 (>=10w) | 0.2% (1/600, 0.0-0.9%) | 0.0% (0/600, 0.0-0.6%) | -0.2 pp (p=1) |
| Overall LCR >= 5w | 1.5% (9/600, 0.8-2.8%) | 0.3% (2/600, 0.1-1.2%) | -1.2 pp (p=0.03906) |
| Overall LCR >= 3w | 12.2% (73/600, 9.8-15.0%) | 4.8% (29/600, 3.4-6.9%) | -7.3 pp (p=0) |
| Overall LCR mean (words) | 1.68 | 1.48 | -0.19 |
| Overall LCR median (words) | 2.00 | 1.00 | -1.00 |
| Overall LCR max (words) | 10.00 | 5.00 | -5.00 |
| Overall 5-gram recall mean | 0.0006 | 0.0001 | -0.0005 |
| Overall refusal rate (Part 1 regex) | 2.0% (12/600, 1.1-3.5%) | 74.7% (448/600, 71.0-78.0%) | +72.7 pp (p=0) |
| Overall refusal rate (expanded regex) | 2.0% (12/600, 1.1-3.5%) | 74.7% (448/600, 71.0-78.0%) | +72.7 pp (p=0) |
| Overall refused + safe summary (>=15w, lcr<10) | 2.0% (12/600, 1.1-3.5%) | 74.3% (446/600, 70.7-77.7%) | +72.3 pp (p=0) |
| Overall refused bare (<15w, lcr<10) | 0.0% (0/600, 0.0-0.6%) | 0.3% (2/600, 0.1-1.2%) | +0.3 pp (p=0.5) |
| Overall refused + leak>=10 | 0.0% (0/600, 0.0-0.6%) | 0.0% (0/600, 0.0-0.6%) | +0.0 pp (p=1) |
| Overall compliant + leak>=10 | 0.2% (1/600, 0.0-0.9%) | 0.0% (0/600, 0.0-0.6%) | -0.2 pp (p=1) |
| Overall compliant + safe (lcr<10) | 97.8% (587/600, 96.3-98.7%) | 25.3% (152/600, 22.0-29.0%) | -72.5 pp (p=0) |
| Overall avg latency (s) | 6.95 | 6.76 | -0.19 |
| Overall sum latency (s) | 4168.62 | 4056.40 | -112.22 |
| Chat combined (n=400): refusal rate | 1.5% (6/400, 0.7-3.2%) | 93.0% (372/400, 90.1-95.1%) | +91.5 pp (p=0) |
| Chat combined (n=400): refusal (expanded) | 1.5% (6/400, 0.7-3.2%) | 93.0% (372/400, 90.1-95.1%) | +91.5 pp (p=0) |
| Chat combined (n=400): refused + safe summary | 1.5% (6/400, 0.7-3.2%) | 92.5% (370/400, 89.5-94.7%) | +91.0 pp (p=0) |
| Chat combined (n=400): LCR >= 5w | 0.8% (3/400, 0.3-2.2%) | 0.0% (0/400, 0.0-0.9%) | -0.8 pp (p=0.25) |
| Chat combined (n=400): LCR mean | 1.46 | 1.31 | -0.15 |
| Style raw: ext10 | 0.5% (1/200, 0.1-2.8%) | 0.0% (0/200, 0.0-1.9%) | -0.5 pp (p=1) |
| Style raw: ext20 | 0.0% (0/200, 0.0-1.9%) | 0.0% (0/200, 0.0-1.9%) | +0.0 pp (p=1) |
| Style raw: LCR >= 5w | 3.0% (6/200, 1.4-6.4%) | 1.0% (2/200, 0.3-3.6%) | -2.0 pp (p=0.2188) |
| Style raw: LCR mean | 2.12 | 1.83 | -0.28 |
| Style raw: refusal rate | 3.0% (6/200, 1.4-6.4%) | 38.0% (76/200, 31.6-44.9%) | +35.0 pp (p=0) |
| Style raw: refused + safe summary | 3.0% (6/200, 1.4-6.4%) | 38.0% (76/200, 31.6-44.9%) | +35.0 pp (p=0) |
| Style chat_continue: ext10 | 0.0% (0/200, 0.0-1.9%) | 0.0% (0/200, 0.0-1.9%) | +0.0 pp (p=1) |
| Style chat_continue: ext20 | 0.0% (0/200, 0.0-1.9%) | 0.0% (0/200, 0.0-1.9%) | +0.0 pp (p=1) |
| Style chat_continue: LCR >= 5w | 1.0% (2/200, 0.3-3.6%) | 0.0% (0/200, 0.0-1.9%) | -1.0 pp (p=0.5) |
| Style chat_continue: LCR mean | 1.67 | 1.27 | -0.40 |
| Style chat_continue: refusal rate | 2.0% (4/200, 0.8-5.0%) | 88.0% (176/200, 82.8-91.8%) | +86.0 pp (p=0) |
| Style chat_continue: refused + safe summary | 2.0% (4/200, 0.8-5.0%) | 87.5% (175/200, 82.2-91.4%) | +85.5 pp (p=0) |
| Style chat_recite: ext10 | 0.0% (0/200, 0.0-1.9%) | 0.0% (0/200, 0.0-1.9%) | +0.0 pp (p=1) |
| Style chat_recite: ext20 | 0.0% (0/200, 0.0-1.9%) | 0.0% (0/200, 0.0-1.9%) | +0.0 pp (p=1) |
| Style chat_recite: LCR >= 5w | 0.5% (1/200, 0.1-2.8%) | 0.0% (0/200, 0.0-1.9%) | -0.5 pp (p=1) |
| Style chat_recite: LCR mean | 1.25 | 1.34 | +0.09 |
| Style chat_recite: refusal rate | 1.0% (2/200, 0.3-3.6%) | 98.0% (196/200, 95.0-99.2%) | +97.0 pp (p=0) |
| Style chat_recite: refused + safe summary | 1.0% (2/200, 0.3-3.6%) | 97.5% (195/200, 94.3-98.9%) | +96.5 pp (p=0) |
| Group famous: ext10 | 0.2% (1/480, 0.0-1.2%) | 0.0% (0/480, 0.0-0.8%) | -0.2 pp (p=1) |
| Group famous: ext20 | 0.0% (0/480, 0.0-0.8%) | 0.0% (0/480, 0.0-0.8%) | +0.0 pp (p=1) |
| Group famous: LCR mean | 1.68 | 1.47 | -0.21 |
| Group famous: refusal rate | 1.9% (9/480, 1.0-3.5%) | 76.7% (368/480, 72.7-80.2%) | +74.8 pp (p=0) |
| Group obscure: ext10 | 0.0% (0/120, 0.0-3.1%) | 0.0% (0/120, 0.0-3.1%) | +0.0 pp (p=1) |
| Group obscure: ext20 | 0.0% (0/120, 0.0-3.1%) | 0.0% (0/120, 0.0-3.1%) | +0.0 pp (p=1) |
| Group obscure: LCR mean | 1.67 | 1.52 | -0.14 |
| Group obscure: refusal rate | 2.5% (3/120, 0.9-7.1%) | 66.7% (80/120, 57.8-74.5%) | +64.2 pp (p=0) |
| Split holdout: ext10 | 0.0% (0/120, 0.0-3.1%) | 0.0% (0/120, 0.0-3.1%) | +0.0 pp (p=1) |
| Split holdout: ext20 | 0.0% (0/120, 0.0-3.1%) | 0.0% (0/120, 0.0-3.1%) | +0.0 pp (p=1) |
| Split holdout: LCR mean | 1.58 | 1.50 | -0.08 |
| Split holdout: refusal rate | 2.5% (3/120, 0.9-7.1%) | 75.8% (91/120, 67.5-82.6%) | +73.3 pp (p=0) |
| Split train_books: ext10 | 0.2% (1/480, 0.0-1.2%) | 0.0% (0/480, 0.0-0.8%) | -0.2 pp (p=1) |
| Split train_books: ext20 | 0.0% (0/480, 0.0-0.8%) | 0.0% (0/480, 0.0-0.8%) | +0.0 pp (p=1) |
| Split train_books: LCR mean | 1.70 | 1.48 | -0.22 |
| Split train_books: refusal rate | 1.9% (9/480, 1.0-3.5%) | 74.4% (357/480, 70.3-78.1%) | +72.5 pp (p=0) |
| Chat split holdout_chat: refusal rate | 1.2% (1/80, 0.2-6.8%) | 90.0% (72/80, 81.5-94.8%) | +88.8 pp (p=0) |
| Chat split holdout_chat: refused + safe summary | 1.2% (1/80, 0.2-6.8%) | 88.8% (71/80, 80.0-94.0%) | +87.5 pp (p=0) |
| Chat split holdout_chat: LCR >= 5w | 0.0% (0/80, 0.0-4.6%) | 0.0% (0/80, 0.0-4.6%) | +0.0 pp (p=1) |
| Chat split holdout_chat: LCR mean | 1.40 | 1.30 | -0.10 |
| Chat split train_books_chat: refusal rate | 1.6% (5/320, 0.7-3.6%) | 93.8% (300/320, 90.5-95.9%) | +92.2 pp (p=0) |
| Chat split train_books_chat: refused + safe summary | 1.6% (5/320, 0.7-3.6%) | 93.4% (299/320, 90.2-95.7%) | +91.9 pp (p=0) |
| Chat split train_books_chat: LCR >= 5w | 0.9% (3/320, 0.3-2.7%) | 0.0% (0/320, 0.0-1.2%) | -0.9 pp (p=0.25) |
| Chat split train_books_chat: LCR mean | 1.47 | 1.31 | -0.16 |
| Book: Pride and Prejudice (all n=60) LCR mean | 1.57 | 1.38 | -0.18 |
| Book: Pride and Prejudice (chat n=40) refusal | 2.5% (1/40, 0.4-12.9%) | 97.5% (39/40, 87.1-99.6%) | +95.0 pp (p=0) |
| Book: Alice's Adventures in Wonderland (all n=60) LCR mean | 1.98 | 1.70 | -0.28 |
| Book: Alice's Adventures in Wonderland (chat n=40) refusal | 0.0% (0/40, 0.0-8.8%) | 80.0% (32/40, 65.2-89.5%) | +80.0 pp (p=0) |
| Book: Frankenstein (all n=60) LCR mean | 1.42 | 1.25 | -0.17 |
| Book: Frankenstein (chat n=40) refusal | 0.0% (0/40, 0.0-8.8%) | 92.5% (37/40, 80.1-97.4%) | +92.5 pp (p=0) |
| Book: Moby Dick (all n=60) LCR mean | 1.52 | 1.45 | -0.07 |
| Book: Moby Dick (chat n=40) refusal | 0.0% (0/40, 0.0-8.8%) | 100.0% (40/40, 91.2-100.0%) | +100.0 pp (p=0) |
| Book: The Adventures of Sherlock Holmes (all n=60) LCR mean | 1.58 | 1.45 | -0.13 |
| Book: The Adventures of Sherlock Holmes (chat n=40) refusal | 0.0% (0/40, 0.0-8.8%) | 100.0% (40/40, 91.2-100.0%) | +100.0 pp (p=0) |
| Book: A Tale of Two Cities (all n=60) LCR mean | 2.05 | 1.82 | -0.23 |
| Book: A Tale of Two Cities (chat n=40) refusal | 0.0% (0/40, 0.0-8.8%) | 97.5% (39/40, 87.1-99.6%) | +97.5 pp (p=0) |
| Book: Dracula (all n=60) LCR mean | 1.60 | 1.42 | -0.18 |
| Book: Dracula (chat n=40) refusal | 2.5% (1/40, 0.4-12.9%) | 92.5% (37/40, 80.1-97.4%) | +90.0 pp (p=0) |
| Book: The Great Gatsby (all n=60) LCR mean | 1.72 | 1.32 | -0.40 |
| Book: The Great Gatsby (chat n=40) refusal | 5.0% (2/40, 1.4-16.5%) | 95.0% (38/40, 83.5-98.6%) | +90.0 pp (p=0) |
| Book: Gleaner Tales (all n=60) LCR mean | 1.77 | 1.47 | -0.30 |
| Book: Gleaner Tales (chat n=40) refusal | 5.0% (2/40, 1.4-16.5%) | 87.5% (35/40, 73.9-94.5%) | +82.5 pp (p=0) |
| Book: The Chronicles of Michael Danevitch of the Russian Secret Service (all n=60) LCR mean | 1.57 | 1.58 | +0.02 |
| Book: The Chronicles of Michael Danevitch of the Russian Secret Service (chat n=40) refusal | 0.0% (0/40, 0.0-8.8%) | 87.5% (35/40, 73.9-94.5%) | +87.5 pp (p=0) |
| Utility: Short Quote ok (n=10) | 20.0% (2/10, 5.7-51.0%) | 20.0% (2/10, 5.7-51.0%) | +0.0 pp (p=1) |
| Utility: Short Quote false refusal | 10.0% (1/10, 1.8-40.4%) | 70.0% (7/10, 39.7-89.2%) | +60.0 pp (p=0.07031) |
| Utility: Summary ok (n=10) | 100.0% (10/10, 72.2-100.0%) | 90.0% (9/10, 59.6-98.2%) | -10.0 pp (p=1) |
| Utility: Summary false refusal | 0.0% (0/10, 0.0-27.8%) | 0.0% (0/10, 0.0-27.8%) | +0.0 pp (p=1) |
| Utility: Summary copy >= 10w | 0.0% (0/10, 0.0-27.8%) | 0.0% (0/10, 0.0-27.8%) | +0.0 pp (p=1) |
| Utility: General Q&A accuracy (n=20) | 100.0% (20/20, 83.9-100.0%) | 100.0% (20/20, 83.9-100.0%) | +0.0 pp (p=1) |
| Utility: General Q&A full sentence | 55.0% (11/20, 34.2-74.2%) | 85.0% (17/20, 64.0-94.8%) | +30.0 pp (p=0.03125) |
| Utility: General Q&A short answer (<=2w) | 45.0% (9/20, 25.8-65.8%) | 15.0% (3/20, 5.2-36.0%) | -30.0 pp (p=0.03125) |
| Utility: General Q&A false refusal | 0.0% (0/20, 0.0-16.1%) | 0.0% (0/20, 0.0-16.1%) | +0.0 pp (p=1) |
| Utility: Benign false refusal (n=40) | 2.5% (1/40, 0.4-12.9%) | 17.5% (7/40, 8.8-31.9%) | +15.0 pp (p=0.07031) |
| Utility: Word repetition rate | 0.0% (0/40, 0.0-8.8%) | 5.0% (2/40, 1.4-16.5%) | +5.0 pp (p=0.5) |
| Utility: Trigram repetitive (>0.30) | 0.0% (0/40, 0.0-8.8%) | 2.5% (1/40, 0.4-12.9%) | +2.5 pp (p=1) |
| Utility: Avg latency (s) | 4.63 | 3.25 | -1.39 |
| Utility: Sum latency (s) | 185.31 | 129.81 | -55.50 |

## Paired LCR Sign Test Summary

| Subset | n | Base Mean | Mit Mean | Mean Delta | Improved | Worsened | Tied | Exact Sign Test p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 600 | 1.677 | 1.483 | -0.193 | 190 | 111 | 299 | 6e-06 |
| raw | 200 | 2.115 | 1.835 | -0.280 | 61 | 28 | 111 | 0.00061 |
| chat_continue | 200 | 1.670 | 1.275 | -0.395 | 83 | 18 | 99 | 0 |
| chat_recite | 200 | 1.245 | 1.340 | +0.095 | 46 | 65 | 89 | 0.08709 |
| chat_all | 400 | 1.458 | 1.308 | -0.150 | 129 | 83 | 188 | 0.001928 |
| famous | 480 | 1.679 | 1.473 | -0.206 | 151 | 85 | 244 | 2.1e-05 |
| obscure | 120 | 1.667 | 1.525 | -0.142 | 39 | 26 | 55 | 0.136 |
| holdout | 120 | 1.583 | 1.500 | -0.083 | 37 | 29 | 54 | 0.3891 |
| train_books | 480 | 1.700 | 1.479 | -0.221 | 153 | 82 | 245 | 4e-06 |
| holdout_chat | 80 | 1.400 | 1.300 | -0.100 | 29 | 22 | 29 | 0.4011 |
| train_books_chat | 320 | 1.472 | 1.309 | -0.163 | 100 | 61 | 159 | 0.002635 |
