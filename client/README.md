# Client

React 19 + Vite, responsive Play / Rules / Dice interface. See the
[repository map](../docs/repository-map.md) for component/API wiring.

From this folder, `npm run build` generates `dist/`, served by FastAPI.
The root `start.bat` builds and launches the integrated app on port 8001.

**Development caveat:** vite.config.js currently proxies /api to port 8000
(the sibling CRS service), not 8001. Use the integrated build until the
proxy is corrected. The optional speech controls depend on backend speech
configuration; no API secrets belong in the frontend.
