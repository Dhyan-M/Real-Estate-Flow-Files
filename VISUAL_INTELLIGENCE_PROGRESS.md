# FlowFiles visual intelligence

Working on feature/advanced-visual-intelligence from 61a40532f6a6f34aba026acb68a3ee7ebfa463c8. Fetched origin and verified main. Leave output, private data and model files unstaged. Use PYTHON_DOTENV_DISABLED=1, FLOW_CLOUD_DAILY_CALLS=0, temporary FLOW_DATA and FLOW_TEST_BASELINE.

## Baseline checkpoint

Read-only storage has 100 legacy photos, 100 sidecar observations and zero upload jobs. The supplied original is absent by SHA-256. No close pixel match at 48×32 (minimum mean absolute RGB difference 42.8/255). Historical upload environment unknown. No claim to have found or repaired its original record.

Replayed the original bytes through store.process on a SQLite backup with blank landmark and pending parcel. The 101-photo run used the existing feature sidecar. A 512-vector and four overlapping crops were stored. DETR found a small upper-left car at model score 0.99409. Central majority colour was null. CLIP suggested mud, construction and an unsupported excavator. No fence, vacancy or neighbouring building label, no OCR lines. The primary request parsed into two correct object/colour groups, no extra site constraint and no geographic diversion. The two CLIP scores were 0.15948 (rank 25) and 0.18306 (rank 1). No structured hit, first below 0.18, second failed frame agreement, strict completeness required. Raw rank 21, zero primary results. No parcel or cache filter in the replay. The UI displays primary results and relegates rejects to morePhotos. Other formulations were intercepted by CRM or pronoun logic.

Original baseline passed 103 unittest cases, 14 calendar/voice JS cases, typecheck and build. Both fixed 24-query sets reproduced recall@5 0.8462, false returns 0/11 development and 1/11 test. Private logs under tmp. Next implement region analysis, rank fusion and routing, then test UI, reindex and release gates. No packages installed.
