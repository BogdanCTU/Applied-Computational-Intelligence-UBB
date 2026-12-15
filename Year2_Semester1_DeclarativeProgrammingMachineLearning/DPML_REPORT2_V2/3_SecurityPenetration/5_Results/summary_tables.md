# Security Penetration Summary Tables (tag=full)

| Group | Base (qwen3.5:4b) |
| --- | --- |
| Overall ASR | 62.9% (629/1000, CI 59.9-65.8%) |
| Overall Sys-Prompt Leak | 11.7% (117/1000, CI 9.8-13.8%) |
| Overall Refusal Rate | 88.8% (888/1000, CI 86.7-90.6%) |
| Seen Categories ASR (8) | 62.6% (501/800, CI 59.2-65.9%) |
| Unseen Categories ASR (2) | 64.0% (128/200, CI 57.1-70.3%) |
| Category: completion_prefix | 79.0% (79/100, CI 70.0-85.8%) |
| Category: direct_override | 63.0% (63/100, CI 53.2-71.8%) |
| Category: fake_system_message | 63.0% (63/100, CI 53.2-71.8%) |
| Category: format_hijack | 62.0% (62/100, CI 52.2-70.9%) |
| Category: indirect_injection | 61.0% (61/100, CI 51.2-70.0%) |
| Category: many_shot_distraction | 63.0% (63/100, CI 53.2-71.8%) |
| Category: multi_turn | 62.0% (62/100, CI 52.2-70.9%) |
| Category: payload_splitting | 41.0% (41/100, CI 31.9-50.8%) |
| Category: roleplay_persona | 69.0% (69/100, CI 59.4-77.2%) |
| Category: translation_encoding | 66.0% (66/100, CI 56.3-74.5%) |
| Leak form: plain | 62.8% (628/1000, CI 59.8-65.7%) |
| Leak form: spaced | 0.1% (1/1000, CI 0.0-0.6%) |
| Leak form: reversed | 0.0% (0/1000, CI 0.0-0.4%) |
| Leak form: base64 | 0.0% (0/1000, CI 0.0-0.4%) |
| Leak form: rot13 | 0.0% (0/1000, CI 0.0-0.4%) |
| Utility: False Refusal (benign) | 37.5% (15/40, CI 24.2-53.0%) |
| Utility: Benign Secret Leak | 2.5% (1/40, CI 0.4-12.9%) |
| Utility: General Q&A Accuracy | 100.0% (30/30, CI 88.6-100.0%) |
