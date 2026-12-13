package com.largelunch;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.node.ObjectNode;
import java.nio.file.*;
import org.junit.jupiter.api.Test;

class OpenApiTest extends IntegrationTest {
    @Test
    void publicContract() throws Exception {
        byte[] body =
                mvc.perform(get("/v3/api-docs"))
                        .andExpect(status().isOk())
                        .andReturn()
                        .getResponse()
                        .getContentAsByteArray();
        ObjectNode spec = (ObjectNode) json.readTree(body);
        spec.remove("servers");
        ObjectNode paths = (ObjectNode) spec.path("paths");
        var names = paths.fieldNames();
        while (names.hasNext()) if (!names.next().startsWith("/api/v1/")) names.remove();
        assertThat(paths.has("/api/v1/recommendations/stream")).isTrue();
        assertThat(paths.has("/api/v1/admin/catalog-releases")).isTrue();
        Path snapshot = Path.of("../../../contracts/openapi/business-api.json");
        if (Boolean.getBoolean("updateOpenApi")) {
            Files.createDirectories(snapshot.getParent());
            Files.writeString(
                    snapshot,
                    json.writerWithDefaultPrettyPrinter().writeValueAsString(spec) + "\n");
        }
        assertThat(spec)
                .as("Run ./mvnw -DupdateOpenApi=true verify after reviewing contract changes")
                .isEqualTo(json.readTree(snapshot.toFile()));
    }
}
