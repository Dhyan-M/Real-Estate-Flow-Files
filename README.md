# Real Estate Property Workspace

A local workspace for exploring parcels, managing clients and visits, reviewing property photographs, and asking questions about the records. The React map and assistant use a Python API and local data. The demo records are fictional; map pins and image matches are review aids, not proof of ownership or parcel boundaries.

## What you can do

- Explore colour-coded parcels on the map and inspect status, area, clients, and linked evidence.
- Manage client interests, site visits, follow-ups, and calendar events.
- Upload or capture photographs, review their location, and search by landmarks, objects, colours, text, and spatial clues.
- Ask typed or spoken questions about current records. The assistant shows supporting records and asks for confirmation before changes.
- Compare properties and review analytics. Cloud AI and Google Calendar are optional integrations.

The latest visual-search work adds region-level colour evidence, multiple image views, constrained retrieval, and resumable indexing. See the [visual intelligence guide](docs/VISUAL_INTELLIGENCE.md) and [implementation report](VISUAL_INTELLIGENCE_REPORT.md) for its behaviour and limits.

## Run the local demo on Windows

**Prerequisites:** Python 3.11 (64-bit), Node.js 24, npm, and Chrome or Edge. The full photo gallery, private data, and some model weights are intentionally excluded from Git. If you have the authorized local asset package, restore its `test-data/`, model files, and other runtime assets before seeding the demo. A clean Git clone can run the repository checks below, but cannot reproduce the full photo demo from source alone.

Open **Command Prompt** in the repository root and run:

```bat
call D-env.cmd
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
npm run build
.venv\Scripts\python.exe store.py
.venv\Scripts\python.exe launch.py
```

Open **http://127.0.0.1:8777/** if the browser does not open automatically. Keep the terminal running; press **Ctrl+C** to stop. On later runs, double-click **Start FlowFiles.cmd**. That launcher expects `.venv`, `dist/`, and a seeded `storage/flow.db` to exist.

Select **Explore demo account** on the welcome screen. The demo email is `demo@flowfiles.local` and the password is `demo`. This sign-in is for the local demonstration; it does not protect the API. Run the server on loopback with fictional or authorized data.

To seed a separate demo, set `FLOW_DATA` to a new local directory before running `store.py` and `launch.py`. Do not run two servers against the same writable data directory.

## Verify a clean checkout

The frontend checks do not require the private gallery:

```bat
npm ci
npm test
npm run typecheck
npm run build
```

`npm test` runs the portable calendar and voice unit tests. `npm run test:smoke` is the full browser smoke test; it needs the installed Python environment, seeded demo data, and a local browser. The backend suite is `python -m unittest discover -s tests -v` after Python dependencies and the relevant runtime assets are installed. GitHub Actions runs the frontend checks and backend unit tests on pushes and pull requests.

## Using the workspace

1. Choose a locality or parcel on the map. Coloured outlines show demo status; open a parcel to inspect its record.
2. Use the top search field for a client, property ID, or question. The microphone needs browser permission and a compatible browser.
3. Choose **Add photograph** or **Upload folder** to add evidence. For a fresh device pin, enable **Auto update location** and allow location access. Review the pin, warnings, and client link before **Save & index**. A camera image does not contain trusted parcel GPS merely because it was captured in the browser.
4. Open **Calendar** to review visits. Confirm any proposed appointment or record change before saving it.

The interface needs internet access for live map tiles. Photo search and local record answers can work without cloud AI after their local assets are installed. Optional provider setup is documented in [map providers](docs/MAP_PROVIDERS.md), [voice setup](docs/VOICE_SETUP.md), and [operations](docs/OPERATIONS.md).

## Data, integrations, and deployment

- Local records and uploaded photos are stored under `storage/` by default. `.env`, private media, model assets, temporary files, and generated indexes should stay out of Git.
- Copy `.env.example` to `.env` for optional server-side settings. Keep secrets out of frontend `VITE_` variables. Cloud requests are opt-in and have a configurable daily limit.
- Google Calendar requires your own OAuth project and an authorized test account. Configure its public client ID in `.env` and register the exact local browser origin with Google.
- The included Android project is a client only; it does not bundle the Python API or models. A public deployment needs a secured HTTPS backend, authorized map tiles, and an authentication review. The local demo launcher is for loopback use.
- Photo observations, OCR, locations, and assistant responses can be wrong. Review original evidence before using it for a real property decision.

For deeper implementation notes, start with the [geospatial architecture](docs/GEOSPATIAL_ARCHITECTURE.md), [visual intelligence guide](docs/VISUAL_INTELLIGENCE.md), [voice architecture](docs/VOICE_ARCHITECTURE.md), and [evaluation protocol](docs/EVALUATION.md).
