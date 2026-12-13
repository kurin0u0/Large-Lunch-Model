package com.largelunch.interfaces.common;

import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Info;
import io.swagger.v3.oas.models.security.*;
import java.util.Set;
import org.springdoc.core.customizers.OpenApiCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;

@Configuration
@Profile("local")
public class OpenApiConfig {
    @Bean
    OpenAPI publicApi() {
        return new OpenAPI()
                .info(new Info().title("Large Lunch Business API").version("v1"))
                .components(
                        new Components()
                                .addSecuritySchemes(
                                        "accessToken",
                                        new SecurityScheme()
                                                .type(SecurityScheme.Type.HTTP)
                                                .scheme("bearer")
                                                .bearerFormat("JWT"))
                                .addSecuritySchemes(
                                        "refreshCookie",
                                        new SecurityScheme()
                                                .type(SecurityScheme.Type.APIKEY)
                                                .in(SecurityScheme.In.COOKIE)
                                                .name("llm_refresh")));
    }

    @Bean
    OpenApiCustomizer publicSecurity() {
        return api -> {
            api.getPaths().keySet().removeIf(path -> !path.startsWith("/api/v1/"));
            api.getPaths()
                    .forEach(
                            (path, item) -> {
                                String route = path.substring("/api/v1/".length());
                                if (route.startsWith("admin/")
                                        || route.equals("me")
                                        || route.startsWith("me/")
                                        || route.startsWith("conversations")
                                        || route.startsWith("recommendations")
                                        || route.equals("auth/email/verify")) {
                                    item.readOperations()
                                            .forEach(
                                                    op ->
                                                            op.addSecurityItem(
                                                                    new SecurityRequirement()
                                                                            .addList(
                                                                                    "accessToken")));
                                } else if (Set.of("auth/refresh", "auth/logout").contains(route)) {
                                    item.readOperations()
                                            .forEach(
                                                    op ->
                                                            op.addSecurityItem(
                                                                    new SecurityRequirement()
                                                                            .addList(
                                                                                    "refreshCookie")));
                                }
                            });
        };
    }
}
