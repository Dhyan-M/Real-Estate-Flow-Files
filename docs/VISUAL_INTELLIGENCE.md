# Local visual search

## What an upload does

The server validates the digest and location, records upload time independently of EXIF and queues work in SQLite. The single worker retains staged bytes on failure. Completion follows the photo insert. Retry a failed job from the summary. The same photo ID cannot increment the library twice. Startup recovers interrupted jobs. Keep one server per data directory.

Image analysis runs locally on the oriented original, before FlowFiles creates a footer. The long edge is capped at 2,000 pixels. The centre view and four earlier CLIP crops remain available for agreement checks. A padded frame, two horizontal bands, four padded context crops, up to four detected objects and up to three connected chromatic regions preserve further context. Vectors use 512 dimensions. Four legacy views precede the windows listed in features.regions. features.vectorOffset records the offset. DETR rectangles and OCR coordinates are normalized, relative to the original orientation. A colour window is a sample of pixels and has no object identity.

HSV bins, brightness bands, weighting towards a box interior and multiple colour samples reduce the effect of glazing, shadows and edge spill. Similar colours have a smaller weight than exact matches. Scene labels are locally contrasted CLIP hypotheses, with competing possibilities. The summary is templated. Depth, legal use, ownership, visits, precise orientation, texture and obscured objects cannot be certified. OCR filters likely overlays, timestamps, phone numbers and email addresses. Review original images before sharing. Embedded third-party stamps, plates, faces and other personal detail can still be present.

## Search and interpretation

New visual requests run before general inventory and pronoun handling. Explicit appointments and changes remain in their existing routes. Locality names come from the recorded address or offline place catalogue, with default straight-line radius from FLOW_NEAR_METRES. A pin is approximate and may represent the uploader. Corrected pins and confirmed parcel links come from the live revision projection. Dates on new uploads reflect submission. Missing historic timestamps are left unknown. Recorded upload time, device observation, capture time and extraction time are distinct.

Detected objects, colour affinity, 2D position, regional hints, OCR and optional landmarks supply per-clue evidence. Query embeddings also cover concepts outside the label set. The score combines clue support, coverage, similarity relative to the current candidates, conflicts and geometry. Patch rarity discounts common colour distractions. Scores order the list, with no probability interpretation. Weak characteristics can remain missing while other evidence supports a review result. Explicit exclusions and hard record scopes still apply. Lower-ranked records are accessible by deliberate expansion. Review each image before attributing a CRM relationship.

Speech and typing share the assistant endpoint. The local voice path adds number normalization and limited recovery of merged nouns and spatial words. There is vocabulary support for mixed languages. It is limited by the English image encoder and speech recognizer.

## Reindexing and rollback

1. Stop writes to the source for the snapshot. Use an independent directory with a SQLite backup named flow.db and byte copies of the originals and thumbnails. Keep an untouched backup. Never point reindexing at a directory currently served.
2. Run `.venv\Scripts\python.exe scripts/reindex_photos.py COPY`. Resume with the same command. Successful photos commit individually in the copy. A mismatched original or loss of working OCR blocks a complete migration.
3. Test the copy offline with FLOW_DATA set to that directory, PYTHON_DOTENV_DISABLED=1 and FLOW_CLOUD_DAILY_CALLS=0. Verify original hashes and review counts, geo history and CRM links. For a custom data root switch to the verified copy before new writes. Keep the prior directory untouched. Do not run two writable versions of one library.
4. For the default storage directory only, add `--publish-features` after acceptance. This validates all IDs, digests, non-derived metadata and embedding shapes before replacing visual-index/active.json atomically. Restart. The bundle contains private derived data, including OCR. Keep it out of source control. `scripts/reindex_photos.py --rollback` restores the preceding bundle or retires the first one, leaving the original database in place. Restart after rollback.

## Evaluation

Use scripts/visual_probe.py with a gallery copy below tmp, an original path and a local text file with one query per line. It checks the byte digest and blank landmark, compares typed and voice transcripts and reports the unrestricted rank separately. Output contains private observations. tests/visual_upload.mjs accepts an isolated source below tmp excluding the image, the original file and a private JSON file with cases (query and maximum rank pairs), position (mock browser latitude, longitude and accuracy) and combined (a mixed locality query). It copies the source, uses a random client, blocks external requests, decodes thumbnails and restarts the server.

Use scripts/phase1_eval.py with the existing split manifests for labelled regressions. scripts/visual_recall.py uses existing annotations only as queries, strips them from all candidates, and reports recovery of each known source. It cannot grade other plausible photographs. Never use this metric as exhaustive relevance judgement.

## Models and deployment

The existing [CLIP ONNX model card](https://huggingface.co/Xenova/clip-vit-base-patch32) lists MIT. The [DETR base model](https://huggingface.co/facebook/detr-resnet-50) and [Tesseract.js](https://github.com/naptha/tesseract.js) list Apache 2.0. Retain notices and review exact weight provenance, OCR language assets and training data terms before commercial distribution. The inherited export lacks full upstream revision provenance. No new model downloads or remote inference are required.

OpenCLIP and SigLIP would need compatible text and image representations plus a new calibration set. DINOv2 alone would need a language bridge. Florence, open-vocabulary grounding and segmentation could help with small objects and colour isolation, but require additional memory, timing and licence checks. YOLO variants also require a weight-specific licence review. These alternatives have not been benchmarked here. Optional existing cloud review requires explicit opt-in, authorization, a configured daily budget and permission to send the selected content. The local workflow works with all cloud settings off.
