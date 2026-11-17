# agro-ui

Tarla Takip web UI: React 19 + TypeScript + Vite. It gets its data from the [agro-web](../agro-web) REST
API.

## Running

```
cd ..\agro-web
docker compose up -d
.\mvnw spring-boot:run          # API: http://localhost:8080

cd ..\agro-ui
npm install                     # first time only
npm run dev                     # UI: http://localhost:5173
```

In development, `/api` requests are forwarded by Vite to port 8080 (`vite.config.ts`); CORS is not needed.

| Command | |
| --- | --- |
| `npm run dev` | development server |
| `npm test` | unit and component tests (Vitest) |
| `npm run typecheck` | TypeScript check |
| `npm run lint` | oxlint |
| `npm run build` | production build (`dist/`) |

## Screens

- **Login:** sign in with a user number or create a new user (TEMPORARY: no authentication).
- **My fields:** all fields on a satellite map and a list; click a field for details.
- **New field / edit:** draw the boundary on the map (Leaflet-Geoman), soil and irrigation method.
- **Field details:** seasons (open, edit, close, delete), irrigations per season, field events.

## Code structure

```
src/
  api/          client.ts (fetch, X-User-Id, RFC 9457 errors) · endpoints.ts · types.ts
  auth/         the user in the session (temporary)
  hooks/        useResource (load / reload) · useSubmit (form submission)
  components/   BaseMap (satellite/map) · FieldsLayer · BoundaryEditor · ui (Card, ErrorBox, Select...)
  features/     auth · fields · seasons · events (screens and their sections)
  labels.ts     Turkish equivalents of the codes, date/number formatting
  geo.ts · forms.ts
```

- Components do not know `fetch`; they only use `api/endpoints.ts`.
- Server codes (`kumlu_tin`, `aycicegi`) do not change; they are shown in Turkish on screen through `labels.ts`.
- Maps: Esri World Imagery for satellite, OpenStreetMap for streets. The tile usage terms must be
  reviewed before the product is sold.
