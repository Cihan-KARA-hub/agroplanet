package com.agro.web;

import static org.hamcrest.Matchers.hasSize;
import static org.hamcrest.Matchers.is;
import static org.hamcrest.Matchers.nullValue;
import static org.hamcrest.Matchers.startsWith;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;

/**
 * Season analysis endpoint: the rows the worker will write are inserted with the agro_engine role (with real privileges).
 * Since the worker is a separate connection the test transaction cannot be rolled back; the data is deleted at the end.
 */
@SpringBootTest
@AutoConfigureMockMvc
class AnalysisApiTests {

    private static final Path ASSETS;

    static {
        try {
            ASSETS = Files.createTempDirectory("agro-assets");
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    @DynamicPropertySource
    static void assetDir(DynamicPropertyRegistry r) {
        r.add("agro.assets.dir", ASSETS::toString);
    }

    @Autowired
    private MockMvc mvc;

    @Autowired
    private JdbcTemplate app;   // agro_app

    private JdbcTemplate engine;
    private long user;
    private long field;
    private long season;

    @BeforeEach
    void setUp() throws Exception {
        DriverManagerDataSource ds = new DriverManagerDataSource("jdbc:postgresql://localhost:5432/agro",
                "agro_engine", System.getenv().getOrDefault("AGRO_ENGINE_PASSWORD", "agro_engine_dev"));
        engine = new JdbcTemplate(ds);
        user = idOf(mvc.perform(post("/api/users").contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"analiz-" + System.nanoTime() + "@example.com\", \"fullName\": \"T\"}")));
        field = idOf(mvc.perform(post("/api/fields").header("X-User-Id", user).contentType(MediaType.APPLICATION_JSON)
                .content("""
                        {"name": "Analiz", "irrigationMethod": "salma", "geometry": {"type": "Polygon",
                         "coordinates": [[[35.48, 40.76], [35.482, 40.76], [35.482, 40.762], [35.48, 40.762], [35.48, 40.76]]]}}""")));
        season = idOf(mvc.perform(post("/api/fields/" + field + "/seasons").header("X-User-Id", user)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"crop\": \"bugday\", \"plantingDate\": \"2025-10-25\", \"harvestDate\": \"2026-06-27\"}")));
    }

    @AfterEach
    void cleanUp() {
        for (String t : new String[]{"optical_obs", "detection", "asset", "run_field", "weather_daily", "forecast_daily"}) {
            engine.update("DELETE FROM engine." + t + " WHERE field_id = ?", field);
        }
        for (String t : new String[]{"water_balance_daily", "season_summary", "disease_risk_daily", "recommendation",
                "assessment"}) {
            engine.update("DELETE FROM engine." + t + " WHERE season_id = ?", season);
        }
        app.update("DELETE FROM app.season WHERE id = ?", season);
        app.update("DELETE FROM app.field WHERE id = ?", field);
        app.update("DELETE FROM app.app_user WHERE id = ?", user);
    }

    @Test
    void emptyBeforeWorkerRuns() throws Exception {
        analysis(user).andExpect(status().isOk())
                .andExpect(jsonPath("$.fieldName", is("Analiz")))
                .andExpect(jsonPath("$.window.from", is("2025-09-25")))
                .andExpect(jsonPath("$.window.to", is("2026-07-17")))
                .andExpect(jsonPath("$.summary", nullValue()))
                .andExpect(jsonPath("$.optical", hasSize(0)))
                .andExpect(jsonPath("$.forecast", nullValue()))
                .andExpect(jsonPath("$.lastRun", nullValue()));
    }

    @Test
    void returnsWorkerResultsWithinSeasonWindow() throws Exception {
        engine.update("""
                INSERT INTO engine.optical_obs(field_id, day, valid_frac, ndvi, ndre, hazy, engine_version)
                VALUES (?, '2026-05-07', 1, 0.94, 0.76, false, 't'), (?, '2026-05-12', 1, NULL, NULL, true, 't'),
                       (?, '2027-05-01', 1, 0.5, 0.3, false, 't')""", field, field, field);   // the last one is outside the window
        engine.update("""
                INSERT INTO engine.detection(field_id, season_id, kind, subtype, day_from, day_to, magnitude, engine_version)
                VALUES (?, ?, 'ndvi_drop', 'hasat', '2026-06-18', '2026-06-26', 0.27, 't')""", field, season);
        engine.update("""
                INSERT INTO engine.water_balance_daily(season_id, day, dap, kc, kc_source, zr_m, et0_mm, etc_mm,
                       etc_adj_mm, p_eff_mm, irrigation_mm, dp_mm, dr_mm, raw_mm, taw_mm, ks,
                       kcb, ke, evap_mm, de_mm, tew_mm, in_season, engine_version)
                VALUES (?, '2026-06-01', 219, 1.15, 'uydu', 1.5, 4.8, 5.5, 5.5, 3.1, 0, 0, 28.5, 103.2, 195, 1,
                        1.05, 0.1, 0.48, 12, 19, true, 't')""", season);
        engine.update("""
                INSERT INTO engine.disease_risk_daily(season_id, disease, day, favourable, level)
                VALUES (?, 'basak_yanikligi', '2026-05-20', true, 'yuksek'), (?, 'sari_pas', '2026-04-01', false, 'dusuk')""",
                season, season);
        engine.update("""
                INSERT INTO engine.season_summary(season_id, senescence, green_days, engine_version)
                VALUES (?, '2026-06-18', 135, 't')""", season);
        engine.update("""
                INSERT INTO engine.weather_daily(field_id, day, tmin_c, tmax_c, precip_mm, et0_mm)
                VALUES (?, '2026-06-01', 12.5, 27.1, 3.4, 4.8)""", field);
        engine.update("""
                INSERT INTO engine.forecast_daily(field_id, issued_on, day, precip_mm, et0_mm)
                VALUES (?, '2026-05-30', '2026-05-30', 9, 3), (?, '2026-05-31', '2026-05-31', 0, 5),
                       (?, '2026-05-31', '2026-06-01', 2, 4)""", field, field, field);   // latest publication: 31 May
        engine.update("UPDATE engine.optical_obs SET lai = 3.2, cab = 41.5, cw = 0.016 WHERE field_id = ? AND day = '2026-05-07'",
                field);
        engine.update("""
                INSERT INTO engine.assessment(season_id, day, canopy, water, confidence, details, engine_version)
                VALUES (?, '2026-05-07', 'sararma', 'su_stresi', 'orta', '{"cw_anom": -0.2}', 't')""", season);
        engine.update("INSERT INTO engine.run(status, engine_version) VALUES ('ok', 't')");
        long run = engine.queryForObject("SELECT max(id) FROM engine.run", Long.class);
        engine.update("INSERT INTO engine.run_field(run_id, field_id, status, steps, finished_at) VALUES (?, ?, 'ok', '{\"uydu\": \"ok\"}', now())",
                run, field);

        analysis(user).andExpect(status().isOk())
                .andExpect(jsonPath("$.optical", hasSize(2)))
                .andExpect(jsonPath("$.optical[1].hazy", is(true)))
                .andExpect(jsonPath("$.optical[0].lai", is(3.2)))
                .andExpect(jsonPath("$.optical[0].cab", is(41.5)))
                .andExpect(jsonPath("$.assessments[0].canopy", is("sararma")))
                .andExpect(jsonPath("$.assessments[0].details.cw_anom", is(-0.2)))
                .andExpect(jsonPath("$.optical[1].ndvi", nullValue()))
                .andExpect(jsonPath("$.detections[0].subtype", is("hasat")))
                .andExpect(jsonPath("$.waterBalance[0].kcSource", is("uydu")))
                .andExpect(jsonPath("$.waterBalance[0].zrM", is(1.5)))
                .andExpect(jsonPath("$.waterBalance[0].kcb", is(1.05)))
                .andExpect(jsonPath("$.waterBalance[0].inSeason", is(true)))
                .andExpect(jsonPath("$.weather", hasSize(1)))
                .andExpect(jsonPath("$.weather[0].tmaxC", is(27.1)))
                .andExpect(jsonPath("$.forecast.issuedOn", is("2026-05-31")))
                .andExpect(jsonPath("$.forecast.days", hasSize(2)))
                .andExpect(jsonPath("$.disease", hasSize(2)))                           // ikisi de incelendi
                .andExpect(jsonPath("$.disease[0].disease", is("basak_yanikligi")))
                .andExpect(jsonPath("$.disease[0].days", hasSize(1)))
                .andExpect(jsonPath("$.disease[1].days", hasSize(0)))                  // only low risk
                .andExpect(jsonPath("$.summary.senescence", is("2026-06-18")))
                .andExpect(jsonPath("$.lastRun.status", is("ok")))
                .andExpect(jsonPath("$.lastRun.steps.uydu", is("ok")));
        engine.update("DELETE FROM engine.run_field WHERE run_id = ?", run);
        engine.update("DELETE FROM engine.run WHERE id = ?", run);
    }

    @Test
    void servesOwnImagesOnly() throws Exception {
        Path png = ASSETS.resolve("fields/" + field + "/ndvi/2026-05-07.png");
        Files.createDirectories(png.getParent());
        Files.write(png, new byte[]{(byte) 0x89, 'P', 'N', 'G'});
        engine.update("""
                INSERT INTO engine.asset(field_id, day, kind, format, storage_key, bounds, width, height, engine_version)
                VALUES (?, '2026-05-07', 'ndvi_map', 'png', ?,
                        ST_GeomFromText('POLYGON((35.48 40.76, 35.482 40.76, 35.482 40.762, 35.48 40.762, 35.48 40.76))', 4326),
                        8, 8, 't')""", field, "fields/" + field + "/ndvi/2026-05-07.png");
        long asset = engine.queryForObject("SELECT id FROM engine.asset WHERE field_id = ?", Long.class, field);

        analysis(user).andExpect(jsonPath("$.images[0].url", startsWith("/api/assets/")))
                .andExpect(jsonPath("$.images[0].bounds[0][0]", is(40.76)))
                .andExpect(jsonPath("$.images[0].bounds[1][1]", is(35.482)));
        mvc.perform(get("/api/assets/" + asset).header("X-User-Id", user))
                .andExpect(status().isOk())
                .andExpect(content().contentType(MediaType.IMAGE_PNG));
        long stranger = idOf(mvc.perform(post("/api/users").contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\": \"yabanci-" + System.nanoTime() + "@example.com\", \"fullName\": \"Y\"}")));
        mvc.perform(get("/api/assets/" + asset).header("X-User-Id", stranger)).andExpect(status().isNotFound());
        mvc.perform(get("/api/seasons/" + season + "/analysis").header("X-User-Id", stranger))
                .andExpect(status().isNotFound());
        app.update("DELETE FROM app.app_user WHERE id = ?", stranger);
    }

    private ResultActions analysis(long asUser) throws Exception {
        return mvc.perform(get("/api/seasons/" + season + "/analysis").header("X-User-Id", asUser));
    }

    private static final Pattern ID = Pattern.compile("\"id\"\\s*:\\s*(\\d+)");

    private static long idOf(ResultActions r) throws Exception {
        Matcher m = ID.matcher(r.andExpect(status().isCreated()).andReturn().getResponse().getContentAsString());
        if (!m.find()) {
            throw new AssertionError("Cevapta id yok");
        }
        return Long.parseLong(m.group(1));
    }
}
