package com.largelunch.interfaces.auth;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.largelunch.app.auth.SessionManager;
import com.largelunch.interfaces.common.RequestTraceFilter;
import jakarta.servlet.DispatcherType;
import java.util.List;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;
import org.springframework.web.filter.CorsFilter;

@Configuration
@EnableMethodSecurity
public class SecurityConfig {
    @Bean
    SecurityFilterChain chain(HttpSecurity http, SessionManager sessions, ObjectMapper json)
            throws Exception {
        var cors = new CorsConfiguration();
        cors.setAllowedOrigins(sessions.origins());
        cors.setAllowedMethods(List.of("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"));
        cors.setAllowedHeaders(
                List.of(
                        "Authorization",
                        "If-None-Match",
                        "Content-Type",
                        "Idempotency-Key",
                        "X-Request-Id"));
        cors.setExposedHeaders(List.of("Retry-After", "ETag", "X-Request-Id"));
        cors.setAllowCredentials(true);
        var corsSource = new UrlBasedCorsConfigurationSource();
        corsSource.registerCorsConfiguration("/api/**", cors);
        var auth = new JwtAuthenticationFilter(sessions, json);
        return http.sessionManagement(
                        session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .csrf(
                        AbstractHttpConfigurer
                                ::disable) // Only refresh/logout use cookies. Both enforce Origin
                // explicitly.
                .logout(AbstractHttpConfigurer::disable)
                .requestCache(AbstractHttpConfigurer::disable)
                .cors(c -> c.configurationSource(corsSource))
                // A trusted SPA must see rejection details even when the body or bearer token is
                // invalid.
                .addFilterAfter(new RequestTraceFilter(json), CorsFilter.class)
                .addFilterAfter(auth, RequestTraceFilter.class)
                .authorizeHttpRequests(
                        routes -> {
                            routes.dispatcherTypeMatchers(
                                            DispatcherType.ERROR, DispatcherType.ASYNC)
                                    .permitAll();
                            routes.requestMatchers(
                                            HttpMethod.GET,
                                            "/api/v1/restaurants/**",
                                            "/api/v1/menu-items/**",
                                            "/api/v1/taxonomy",
                                            "/api/v1/agents",
                                            "/actuator/health/**")
                                    .permitAll();
                            if (sessions.local())
                                routes.requestMatchers(
                                                "/v3/api-docs/**",
                                                "/swagger-ui/**",
                                                "/swagger-ui.html")
                                        .permitAll();
                            routes.requestMatchers(
                                            HttpMethod.POST,
                                            "/api/v1/auth/email-codes",
                                            "/api/v1/auth/register",
                                            "/api/v1/auth/login",
                                            "/api/v1/auth/password/reset",
                                            "/api/v1/auth/refresh",
                                            "/api/v1/auth/logout")
                                    .permitAll();
                            routes.requestMatchers(
                                            HttpMethod.POST,
                                            "/internal/v1/ai-requests/*/claim",
                                            "/internal/v1/ai-requests/*/usage")
                                    .hasAuthority("AI_CALLBACK");
                            routes.requestMatchers("/internal/**").denyAll();
                            routes.requestMatchers("/api/v1/admin/**")
                                    .hasAnyRole("ADMIN", "OPERATOR", "REVIEWER", "PUBLISHER");
                            routes.requestMatchers("/api/v1/**").hasRole("USER");
                            routes.requestMatchers("/actuator/**").hasRole("ADMIN");
                            routes.anyRequest().denyAll();
                        })
                .exceptionHandling(
                        e ->
                                e.authenticationEntryPoint(
                                                (req, res, ex) ->
                                                        auth.fail(
                                                                res,
                                                                401,
                                                                "AUTH_REQUIRED",
                                                                "Please sign in"))
                                        .accessDeniedHandler(
                                                (req, res, ex) ->
                                                        auth.fail(
                                                                res,
                                                                403,
                                                                "FORBIDDEN",
                                                                "Access denied")))
                .build();
    }
}
