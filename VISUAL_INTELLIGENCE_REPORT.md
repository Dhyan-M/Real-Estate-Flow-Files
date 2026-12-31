# FlowFiles V3 visual search evaluation

## Finding and remedy

A read-only inspection located the uploaded photograph in the active preview's database, separate from the default launcher library. SHA-256 matched the supplied original byte for byte. The image was one of 101 searchable photos. Its job was indexed, it had a client and an upload locality, its landmark was blank and it had no confirmed parcel. The index contained a finite 512-dimensional vector, four regional vectors and an upper-left DETR car box. The stored model score was 0.99409 and the box covered 1.74% of the image. The old central RGB vote produced no majority colour. Scene hints were muddy ground, construction site and an unsupported excavator. OCR returned no text. No fence, neighbouring building or vacancy label was stored.

Replaying the preview source on a database backup gave two clauses for the failed search. The location preposition did not create a geographic filter, the property noun was dropped as filler, and the boundary remained a free-text clue without a detector class. The first clause scored 0.15948, rank 25, below the 0.18 semantic floor. The second scored 0.18306, rank 1 by multiview similarity, but failed agreement with the frame winner. Neither gained structured support. The all-clauses requirement rejected the photo at raw rank 21. No primary thumbnail reached the UI. This reproduced independently of old context, missing parcel, voice transport or stale cache. The preview source differed from main for some upload phrases, while the primary failure also reproduced on the supplied main commit.

The new pipeline retains the previous frame and crop comparisons. It adds padded views, colour-connected regions, object crops, 2D relations and regional scene hypotheses. Search weighs the strength and coverage of each clue, image and region agreement, patch rarity and conflicts. A partial result can appear with its missing attributes explicitly identified. The mixed-intent route resolves recorded client, date and area constraints before image ranking. Open-client and map controls expose recorded links. See [implementation and recovery](docs/VISUAL_INTELLIGENCE.md).

## Reference results

The old column gives displayed rank, then unrestricted ordering in parentheses. A dash means absent from the primary list. The new column is the actual displayed rank. The browser trial excluded the upload from the starting gallery and used the same 100 other image IDs, landmarks and client associations. A new fictional client was created through the form. Browser geolocation was simulated. The first seven rows were also checked by image ID, client and successful thumbnail decoding in Chrome. Neither location nor client was supplied to these seven searches. No similarity value is a probability.

| Query | Old | New | Evidence | Uncertainty | Render and target |
|---|---:|---:|---|---|---|
| Blue car near site with green boundary | — (21) | 1 | Car box, blue cluster, left mesh hypothesis | Patch colour and physical proximity | Decoded, pass top 3 |
| Vacant plot with green fencing | — (4) | 1 | Vacant land and mesh hypotheses | Use of land and colour binding | Decoded, pass top 5 |
| Blue car beside an empty plot | — (25) | 2 | Blue car and possible vacant land | Beside unverified | Decoded, pass top 5 |
| Plot with green netting on the left | — (7) | 1 | Left mesh window with teal pixels | Material and shade | Decoded, pass top 5 |
| Blue vehicle with green fencing and exposed soil | — (26) | 1 | Vehicle box and mesh window | Soil unverified | Decoded, pass top 1 |
| Teal mesh beside a navy vehicle | — (8) | 1 | Mesh, blue car | Navy and beside | Decoded, exploratory |
| Open land with turquoise netting | — (11) | 1 | Teal region, mesh and land hypotheses | Material | Decoded, exploratory |
| Car on the left with dirt | — (3) | 4 | Left car | Soil | API only |
| A blue car | — (25) | 1 | Car and colour | Small box | API only |
| Fencing | — (2) | — (45) | Multiple possible materials | Very ambiguous | Miss |
| Find me the photo I uploaded with a blue car in it | — (35) | 1 | Upload and car | Colour inferred | API, upload filter |
| Which client did we show the plot with green fencing? | — (66) | 2 | Visual candidates and recorded links | No completed visit established by the photo | API only |
| Show me that plot with a green net on the left | — (1) | 1 | Left mesh region | Exact hue | API only |

The fresh image generated 15 regional vectors in addition to its global vector. The detected car contained 43.09% blue pixels under the local palette. The left colour patch was teal. Brown pixels dominated a lower crop. Possible regional labels included houses, vacant land, brick wall, concrete wall, mesh fence and utility pole. Competing labels included parking lot, wooden fence, construction and sand. The model did not establish marking strings, specific pole stripes, occlusion, vehicle orientation, exact floor count or exposed soil reliably. OCR read no usable lines. The three colour samples and scene labels are estimates. They cannot verify ownership, distance or residential zoning.

## Generalization and reliability

The existing fixed splits each contain 13 positive and 11 negative queries. Development uses eight images, including four previously held-out property photos. Test uses six public images. The test split had been evaluated previously and was replayed here, so this is a regression comparison. Labels came from the existing benchmark. No 200-query independently reviewed property corpus was available.

| Split | Recall@1 | R@3 | R@5 | R@10 | P@1 | P@5 | MRR | nDCG@10 | Miss rate | Negative queries returning images | Incorrect zero |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Dev before | .808 | .846 | .846 | .846 | .846 | .185 | .846 | .846 | .154 | 0/11 | 1/13 |
| Dev after | .885 | .923 | .923 | .923 | .923 | .200 | .923 | .923 | .077 | 2/11 | 0/13 |
| Test before | .808 | .846 | .846 | .846 | .846 | .185 | .846 | .846 | .154 | 1/11 | 2/13 |
| Test after | .885 | .923 | .923 | .923 | .923 | .200 | .923 | .923 | .077 | 0/11 | 1/13 |

P@5 uses five as denominator even for fewer results. A miss means no labelled positive returned. The development set also gave 8/8 object-presence checks, 2/3 spatial checks and 1/2 OCR substring checks. These are small checks, not detector mAP or calibrated attribute accuracy. Two development requests returned unsupported suggestions. The test set missed a sky description.

A more demanding test used all 70 existing landmark descriptions as queries, withholding all notes from the ranker. The gallery contained 101 photos. This measures recovery of the single annotated source. There may be other relevant images. The source labels are incomplete and no independent review of every distractor was available. These are development probes.

| Source recovery | R@1 | R@3 | R@5 | R@10 | MRR | nDCG@10 | No results |
|---|---:|---:|---:|---:|---:|---:|---:|
| Previous | .086 | .086 | .086 | .086 | .086 | .086 | .843 |
| New | .329 | .543 | .571 | .571 | .436 | .471 | .071 |

The top-five target remains unmet. The original gates lost many reasonable neighbours. An initial adaptive-only attempt recovered 8 of 70 sources at five. Agreement on the complete description between classic and new views improved that to 40 of 70. This comparison informed ranking changes and needs independent replication. A single generic clue still often returns many similar plots.

## Performance, verification and boundaries

Measured on Ryzen 5 5500U with 16.46 GB usable RAM, Radeon integrated graphics reporting 512 MiB dedicated memory, about 133.6 GB free disk and CPU ONNX Runtime 1.32.0. No GPU inference. At initial inspection about 1.42 GB RAM was available. Concurrent model and browser runs exhausted allocation headroom twice. Serial reruns succeeded. Keep one indexing worker. The 100-image run took 362.85 s plus 5.55 s to recompute regional labels. One interruption during the independent 101-image run invalidated wall-time measurement. Resume completed the single remaining item in 7.89 s. The six-image test averaged 4.19 s per image and 505 MB peak Python working set. Python consumed 44.17 CPU seconds across 25.14 seconds indexing, about 1.76 cores. OCR subprocess memory is excluded. The 101-image assistant took 1.68 s on first query, 0.41 s median on subsequent typed descriptions and 0.28 s on repeated transcripts. Large-library latency and memory are untested. JSON and an in-process cache will need reevaluation for thousands of images.

Chrome desktop and mobile verified the upload count increment, no duplicate increment, original bytes, decoded thumbnails, random client, automatic device locality, empty landmark, simulated voice, a mixed area request and restart. All 13 transcript ranks agreed with typed input including one shared miss. Piper-generated English speech went through local Whisper. Word joins and a dropped adjective occurred, and the transcript editor remains important. The recognized speech ranked the reference for the five descriptions 1, 2, 2, 1 and 1 respectively. No physical microphone or native-speaker assessment was performed.

Every original, preview and thumbnail in the 101-image snapshot passed byte checks. All 16 non-photo tables matched the original backup. Client, parcel, notes, landmarks, geographic revisions and other non-derived photo fields matched. New submissions have a separate upload timestamp. The legacy reference has no explicit submission date. The existing preview and default database were left in place. Use the verified upgraded library independently and avoid divergent edits across copies.

The production path has no reference-specific hash, name, property ID, location, desired count or query override. Only local models were used. No new dependencies, credentials, private photos, database or generated vectors belong in this release. Cloud operation remains optional and was disabled during evaluation. Remote review would expose chosen image contents and may cost money. Review licenses and data permissions before deployment.

## Engineering assessment

These are engineering judgements out of ten based on the above checks, with no external certification.

| Area | Rating | Evidence |
|---|---:|---|
| Computer vision | 6 | Strong small-object example, noisy scene hypotheses |
| Visual retrieval | 6 | 40/70 source recovery at five |
| NLP | 7 | Mixed constraints and 698 intent checks, limited multilingual vocabulary |
| Multimodal intelligence | 7 | Grounded links, spatial and regional evidence, uncertain materials |
| Voice | 6 | Transcript consistency, real ASR errors, no microphone validation |
| Technical depth | 8 | Local detection, embeddings, versioning, recovery and UI integration |
| Innovation | 6 | Practical composition of established methods |
| Application readiness | 6 | Functional desktop and mobile pilot, substantial generalization gap |
| Showcase potential | 7 | Reproducible end-to-end demonstration with measurable limitations |

For personal verification, try the first five descriptions above, then ask for photos in a recorded locality, ask for the uploaded photo with a vehicle, select a single result, ask who is linked to the photo and ask for similar photographs. Compare typed and spoken results and inspect the evidence before relying on a match.

## Regression record

110 backend tests, 10 calendar and 4 voice JavaScript tests, 698 intent checks, geographic acceptance, additional unseen uploads, assistant and mocked transport checks, TypeScript and production build passed. Browser automation passed the main CRM and camera flow, assistant, responsive workspace, permission denial and retry, manual and device upload, multi-file location, and reference test. An older test targeted both buttons on the indexing summary. It now checks the feature action and clicks the named dismiss action. Bundle-size and third-party directive warnings remain.

The progress log identifies checkpoints. Git records the release commit. The separate upgraded library uses a local-only launcher and is intentionally excluded from Git.
