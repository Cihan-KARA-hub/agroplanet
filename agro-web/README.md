# agro-web

Spring Boot REST API for field reports. It serves the results the [agro-engine](../agro-engine-1) Python worker
writes to the database (weather, satellite, radar, water balance, recommendations) to the web site;
it manages users, fields, seasons, irrigations and field events.

```
Python worker (cron) ──► PostgreSQL + PostGIS ◄── agro-web (Spring Boot) ◄── web site
                         app schema:    written by agro-web, read by the worker
                         engine schema: written by the worker, read by agro-web
```

## Requirements

- JDK 21 (`JAVA_HOME` must point to it; `mvnw` finds Java from there)
- Docker Desktop

## Running

```
docker compose up -d          # PostGIS; roles, schemas and grants are set up on first start
.\mvnw spring-boot:run        # Flyway creates the tables on startup
```

Health check: http://localhost:8080/actuator/health

To reset the database: `docker compose down -v` (data is deleted, the next `up` runs the bootstrap from scratch).

## API

All endpoints are under `/api`, JSON. There is no authentication yet: the user is temporarily chosen with the
`X-User-Id` header (see `common/security/HeaderCurrentUser`). Examples are in `http/api.http`;
development seed data is in `http/seed.http` (IntelliJ HTTP Client, environment `dev`).

| Resource | Endpoints |
| --- | --- |
| User | `POST /users` · `GET /users/me` · `PUT /users/me` |
| Field | `GET /fields?includeArchived=` · `POST /fields` · `GET /fields/{id}` · `PATCH /fields/{id}` · `DELETE /fields/{id}` (archives) |
| Season | `GET /fields/{id}/seasons` · `POST /fields/{id}/seasons` · `GET /seasons/{id}` · `PUT /seasons/{id}` · `DELETE /seasons/{id}` |
| Irrigation | `GET /seasons/{id}/irrigations` · `POST /seasons/{id}/irrigations` · `PUT /irrigations/{id}` · `DELETE /irrigations/{id}` |
| Field event | `GET /fields/{id}/events?from=&to=` · `POST /fields/{id}/events` · `PUT /events/{id}` · `DELETE /events/{id}` |

Rules:
- The field boundary is a GeoJSON `Polygon` / `MultiPolygon` ([longitude, latitude]); an invalid polygon gives 400. Area and centre are computed in the database.
- Fields are not deleted, they are archived (analysis history is kept).
- Seasons on the same field cannot overlap (409). A season without a harvest date is open.
- An irrigation must fall within the season; if no `seasonId` is given, a field event is attached to the season covering that day.
- Someone else's record returns 404 (its existence is not leaked).
- Errors are RFC 9457 problem details: `{"status", "title", "detail", "errors": {field: message}}`.

## Code structure

Feature-based packages; each contains an entity, repository, service, controller and record DTOs:

```
com.agro.web
  common/error      ProblemDetail error handling, field exceptions
  common/enums      CodedEnum: the same code in the database and JSON (e.g. "kumlu_tin")
  common/geo        GeoJSON <-> JTS
  common/security   CurrentUser (identity abstraction)
  config            Clock (Europe/Istanbul)
  user · field · season · irrigation · fieldevent
```

- Ownership checks are in one place: `FieldAccess`, `SeasonAccess`.
- Business rules live in the entities (e.g. `Season.reschedule`, `Season.covers`); services manage the flow.
- References between aggregates are by id (no JPA relationships): each table is loaded on its own.

## Tests

```
docker compose up -d
.\mvnw test
```

`ApiIntegrationTests` runs end to end against a real PostGIS; each test is rolled back at the end.

## Database

| File | When, who |
| --- | --- |
| `docker/initdb/01-bootstrap.sql` | On first start, as admin: PostGIS, btree_gist, roles, `app` / `engine` schemas, default grants |
| `docker/initdb/02-passwords.sh` | On first start: role passwords (development defaults are in `compose.yaml`) |
| `src/main/resources/db/migration/V*.sql` | Flyway on Spring startup, with the `agro_owner` role |

Roles:

| Role | Used by | `app` | `engine` |
| --- | --- | --- | --- |
| `agro_owner` | Flyway | table owner | table owner |
| `agro_app` | this application | read / write | read |
| `agro_engine` | Python worker | read | read / write |

All migrations (for both schemas) are here. Changes to the `engine` tables are designed
on the agro-engine side and added here as a new `V<n>__...sql` file.
Hibernate does not change the schema (`ddl-auto: validate`).

The development passwords (`*_dev`) are for local use only; on a server they are provided through environment variables:
`AGRO_DB_URL`, `AGRO_OWNER_PASSWORD`, `AGRO_APP_PASSWORD`, `AGRO_ENGINE_PASSWORD`, `POSTGRES_PASSWORD`.
