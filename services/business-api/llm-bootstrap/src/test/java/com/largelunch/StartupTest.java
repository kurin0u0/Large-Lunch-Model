package com.largelunch;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;

class StartupTest extends IntegrationTest {
    @Test
    void migrationsAndReadiness() throws Exception {
        assertThat(
                        jdbc.queryForObject(
                                "SELECT count(*) FROM flyway_schema_history WHERE success",
                                Integer.class))
                .isGreaterThanOrEqualTo(11);
        mvc.perform(get("/actuator/health/readiness")).andExpect(status().isOk());
    }
}
