package com.agro.web;

import static org.hamcrest.Matchers.closeTo;
import static org.hamcrest.Matchers.hasSize;
import static org.hamcrest.Matchers.is;
import static org.hamcrest.Matchers.nullValue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.transaction.annotation.Transactional;

/**
 * End-to-end API tests: against a real PostgreSQL + PostGIS (docker compose up -d).
 * Each test runs in its own transaction and is rolled back at the end; it leaves no trace in the database.
 */
@SpringBootTest
@AutoConfigureMockMvc
@Transactional
class ApiIntegrationTests {

    /** The wheat 2 field: ~75,400 m². */
    private static final String FIELD = """
            {"name": "Buğday 2", "irrigationMethod": "salma", "geometry": {"type": "Polygon", "coordinates":
             [[[35.4950478, 40.7556371], [35.4974082, 40.7547034], [35.4962018, 40.7534517], [35.4953625, 40.7526636],
               [35.495074, 40.7524517], [35.4946981, 40.7527365], [35.4944359, 40.7527762], [35.4941211, 40.7528623],
               [35.4937889, 40.7527961], [35.4934829, 40.75271], [35.4931158, 40.7527232], [35.4925825, 40.7527034],
               [35.4922415, 40.7527762], [35.4950478, 40.7556371]]]}}""";

    @Autowired
    private MockMvc mvc;

    private long user;

    @BeforeEach
    void createUser() throws Exception {
        user = newUser("cihan@example.com");
    }

    // ---------------------------------------------------------------- tarla

    @Test
    void createsFieldWithAreaComputedByDatabase() throws Exception {
        long id = createField(user);
        mvc.perform(get("/api/fields/" + id).header("X-User-Id", user))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.name", is("Buğday 2")))
                .andExpect(jsonPath("$.areaM2", closeTo(75393, 50)))
                .andExpect(jsonPath("$.areaDonum", closeTo(75.4, 0.1)))
                .andExpect(jsonPath("$.irrigationMethod", is("salma")))
                .andExpect(jsonPath("$.geometry.type", is("MultiPolygon")))
                .andExpect(jsonPath("$.centroid.type", is("Point")));
    }

    @Test
    void partialUpdateChangesOnlyGivenFields() throws Exception {
        long id = createField(user);
        mvc.perform(patch("/api/fields/" + id).header("X-User-Id", user).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"soilTexture\": \"kumlu_tin\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.soilTexture", is("kumlu_tin")))
                .andExpect(jsonPath("$.name", is("Buğday 2")))
                .andExpect(jsonPath("$.irrigationMethod", is("salma")));
    }

    @Test
    void archivedFieldIsHiddenButKept() throws Exception {
        long id = createField(user);
        mvc.perform(delete("/api/fields/" + id).header("X-User-Id", user)).andExpect(status().isNoContent());
        mvc.perform(get("/api/fields").header("X-User-Id", user)).andExpect(jsonPath("$", hasSize(0)));
        mvc.perform(get("/api/fields?includeArchived=true").header("X-User-Id", user))
                .andExpect(jsonPath("$", hasSize(1)));
    }

    @Test
    void rejectsSelfIntersectingBoundary() throws Exception {
        String bowtie = """
                {"name": "x", "geometry": {"type": "Polygon", "coordinates":
                 [[[35.48, 40.76], [35.49, 40.77], [35.49, 40.76], [35.48, 40.77], [35.48, 40.76]]]}}""";
        mvc.perform(post("/api/fields").header("X-User-Id", user).contentType(MediaType.APPLICATION_JSON).content(bowtie))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.detail").exists());
    }

    @Test
    void rejectsUnknownEnumAndMissingFields() throws Exception {
        mvc.perform(post("/api/fields").header("X-User-Id", user).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"geometry\": null}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.errors.name").exists())
                .andExpect(jsonPath("$.errors.geometry").exists());
        mvc.perform(post("/api/fields").header("X-User-Id", user).contentType(MediaType.APPLICATION_JSON)
                        .content(FIELD.replace("\"salma\"", "\"hortum\"")))
                .andExpect(status().isBadRequest());
    }

    @Test
    void otherUsersCannotSeeField() throws Exception {
        long id = createField(user);
        long stranger = newUser("baska@example.com");
        mvc.perform(get("/api/fields/" + id).header("X-User-Id", stranger)).andExpect(status().isNotFound());
        mvc.perform(get("/api/fields").header("X-User-Id", stranger)).andExpect(jsonPath("$", hasSize(0)));
    }

    @Test
    void requiresUserHeader() throws Exception {
        mvc.perform(get("/api/fields")).andExpect(status().isUnauthorized());
    }

    // ---------------------------------------------------------------- sezon

    @Test
    void overlappingSeasonsAreRejected() throws Exception {
        long field = createField(user);
        createSeason(field, "{\"crop\": \"bugday\", \"plantingDate\": \"2025-10-25\", \"harvestDate\": \"2026-06-27\"}")
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.open", is(false)));
        createSeason(field, "{\"crop\": \"aycicegi\", \"plantingDate\": \"2026-06-01\"}")
                .andExpect(status().isConflict());
        createSeason(field, "{\"crop\": \"aycicegi\", \"plantingDate\": \"2026-06-28\"}")
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.open", is(true)));
        // a new season cannot be opened after an open season
        createSeason(field, "{\"crop\": \"bugday\", \"plantingDate\": \"2026-10-20\"}")
                .andExpect(status().isConflict());
    }

    @Test
    void seasonValidation() throws Exception {
        long field = createField(user);
        createSeason(field, "{\"crop\": \"bugday\", \"plantingDate\": \"2025-10-25\", \"harvestDate\": \"2025-10-01\"}")
                .andExpect(status().isBadRequest());
        createSeason(field, "{\"crop\": \"bugday\", \"plantingDate\": \"2025-10-25\", \"stageDays\": [30, 140]}")
                .andExpect(status().isBadRequest());
        createSeason(field, "{\"crop\": \"kanola\", \"plantingDate\": \"2027-09-15\"}")
                .andExpect(status().isCreated());
        // wrong year: 25.10.2024 → 27.06.2026
        createSeason(field, "{\"crop\": \"bugday\", \"plantingDate\": \"2024-10-25\", \"harvestDate\": \"2026-06-27\"}")
                .andExpect(status().isBadRequest());
    }

    @Test
    void updateRejectsSeasonLongerThanAYear() throws Exception {
        long field = createField(user);
        long season = idOf(createSeason(field, "{\"crop\": \"bugday\", \"plantingDate\": \"2025-10-25\"}"));
        mvc.perform(put("/api/seasons/" + season).header("X-User-Id", user).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"plantingDate\": \"2024-10-25\", \"harvestDate\": \"2026-06-27\"}"))
                .andExpect(status().isBadRequest());
    }

    @Test
    void updatesSeasonAndClosesIt() throws Exception {
        long field = createField(user);
        long season = idOf(createSeason(field, "{\"crop\": \"bugday\", \"plantingDate\": \"2025-10-25\"}"));
        mvc.perform(put("/api/seasons/" + season).header("X-User-Id", user).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"plantingDate\": \"2025-10-25\", \"harvestDate\": \"2026-06-27\", "
                                + "\"stageDays\": [30, 140, 40, 30], \"actualYieldKgDa\": 600}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.open", is(false)))
                .andExpect(jsonPath("$.stageDays", hasSize(4)))
                .andExpect(jsonPath("$.crop", is("bugday")));
    }

    // ---------------------------------------------------------------- irrigation and event

    @Test
    void irrigationMustFallInsideSeason() throws Exception {
        long field = createField(user);
        long season = idOf(createSeason(field,
                "{\"crop\": \"aycicegi\", \"plantingDate\": \"2026-04-04\", \"harvestDate\": \"2026-08-15\"}"));
        irrigate(season, "{\"day\": \"2026-07-01\", \"grossMm\": 150}").andExpect(status().isCreated());
        irrigate(season, "{\"day\": \"2026-09-01\", \"grossMm\": 150}").andExpect(status().isBadRequest());
        irrigate(season, "{\"day\": \"2026-07-30\", \"grossMm\": -5}").andExpect(status().isBadRequest());
        irrigate(season, "{\"day\": \"2026-07-30\", \"grossMm\": 50, \"method\": \"yok\"}").andExpect(status().isBadRequest());
        mvc.perform(get("/api/seasons/" + season + "/irrigations").header("X-User-Id", user))
                .andExpect(jsonPath("$", hasSize(1)));
    }

    @Test
    void seasonWithIrrigationsCannotBeDeleted() throws Exception {
        long field = createField(user);
        long season = idOf(createSeason(field, "{\"crop\": \"aycicegi\", \"plantingDate\": \"2026-04-04\"}"));
        irrigate(season, "{\"day\": \"2026-07-01\", \"grossMm\": 150}");
        mvc.perform(delete("/api/seasons/" + season).header("X-User-Id", user)).andExpect(status().isConflict());
    }

    @Test
    void eventIsLinkedToCoveringSeason() throws Exception {
        long field = createField(user);
        long season = idOf(createSeason(field,
                "{\"crop\": \"bugday\", \"plantingDate\": \"2025-10-25\", \"harvestDate\": \"2026-06-27\"}"));
        event(field, "{\"kind\": \"dolu\", \"day\": \"2026-06-03\", \"severity\": 3}")
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.seasonId", is((int) season)));
        event(field, "{\"kind\": \"surum\", \"day\": \"2026-09-05\"}")
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.seasonId", nullValue()));
        mvc.perform(get("/api/fields/" + field + "/events?from=2026-06-01&to=2026-06-30").header("X-User-Id", user))
                .andExpect(jsonPath("$", hasSize(1)))
                .andExpect(jsonPath("$[0].kind", is("dolu")));
    }

    // ---------------------------------------------------------------- helpers

    private long newUser(String email) throws Exception {
        return idOf(mvc.perform(post("/api/users").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\": \"" + email + "\", \"fullName\": \"Test\"}"))
                .andExpect(status().isCreated()));
    }

    private long createField(long owner) throws Exception {
        return idOf(mvc.perform(post("/api/fields").header("X-User-Id", owner)
                        .contentType(MediaType.APPLICATION_JSON).content(FIELD))
                .andExpect(status().isCreated()));
    }

    private ResultActions createSeason(long field, String body) throws Exception {
        return mvc.perform(post("/api/fields/" + field + "/seasons").header("X-User-Id", user)
                .contentType(MediaType.APPLICATION_JSON).content(body));
    }

    private ResultActions irrigate(long season, String body) throws Exception {
        return mvc.perform(post("/api/seasons/" + season + "/irrigations").header("X-User-Id", user)
                .contentType(MediaType.APPLICATION_JSON).content(body));
    }

    private ResultActions event(long field, String body) throws Exception {
        return mvc.perform(post("/api/fields/" + field + "/events").header("X-User-Id", user)
                .contentType(MediaType.APPLICATION_JSON).content(body));
    }

    private static final Pattern ID = Pattern.compile("\"id\"\\s*:\\s*(\\d+)");

    private static long idOf(ResultActions r) throws Exception {
        Matcher m = ID.matcher(r.andReturn().getResponse().getContentAsString());
        if (!m.find()) {
            throw new AssertionError("Cevapta id yok");
        }
        return Long.parseLong(m.group(1));
    }
}
