package com.largelunch.interfaces.auth;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.largelunch.app.auth.SessionManager;
import com.largelunch.common.api.ApiResult;
import com.largelunch.common.error.BizException;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.net.URI;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.springframework.dao.DataAccessException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;

final class JwtAuthenticationFilter extends OncePerRequestFilter {
    private final SessionManager sessions;
    private final ObjectMapper json;

    JwtAuthenticationFilter(SessionManager sessions, ObjectMapper json) {
        this.sessions = sessions;
        this.json = json;
    }

    @Override
    protected void doFilterInternal(
            HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String path =
                org.springframework.web.util.UrlPathHelper.defaultInstance.getPathWithinApplication(
                        request);
        boolean cookieRoute =
                path.equals("/api/v1/auth/refresh") || path.equals("/api/v1/auth/logout");
        if (cookieRoute && request.getMethod().equals("POST") && !allowedOrigin(request)) {
            fail(response, 403, "FORBIDDEN", "Untrusted request origin");
            return;
        }
        String header = request.getHeader("Authorization");
        if (!cookieRoute && header != null) {
            try {
                if (!header.startsWith("Bearer "))
                    throw new BizException(401, "AUTH_REQUIRED", "Bearer token required");
                String raw = header.substring(7);
                if (path.startsWith("/internal/")) {
                    if (!sessions.internal(raw))
                        throw new BizException(401, "AUTH_REQUIRED", "Service token required");
                    setAuthentication("ai", null, List.of("AI_CALLBACK"));
                } else {
                    var principal = sessions.authenticate(raw);
                    request.setAttribute("currentUser", principal.user());
                    setAuthentication(
                            Long.toString(principal.user().id()),
                            principal.sessionId(),
                            authorities(principal.user().roles()));
                }
            } catch (BizException e) {
                fail(response, e.status(), e.code(), e.getMessage());
                return;
            } catch (DataAccessException e) {
                fail(response, 503, "SERVICE_UNAVAILABLE", "Session verification unavailable");
                return;
            }
        }
        chain.doFilter(request, response);
    }

    private boolean allowedOrigin(HttpServletRequest request) {
        String origin = request.getHeader("Origin");
        if (origin != null) return sessions.origins().contains(origin);
        String referer = request.getHeader("Referer");
        if (referer == null) return false;
        try {
            URI uri = URI.create(referer);
            return uri.getHost() != null
                    && uri.getUserInfo() == null
                    && sessions.origins().contains(uri.getScheme() + "://" + uri.getRawAuthority());
        } catch (IllegalArgumentException ex) {
            return false;
        }
    }

    private List<String> authorities(List<String> roles) {
        var result = new HashSet<>(roles);
        if (roles.contains("ROLE_OPERATOR") || roles.contains("ROLE_ADMIN"))
            result.addAll(Set.of("catalog:manage", "catalog:source:manage", "catalog:import"));
        if (roles.contains("ROLE_REVIEWER") || roles.contains("ROLE_ADMIN"))
            result.add("catalog:review");
        if (roles.contains("ROLE_PUBLISHER") || roles.contains("ROLE_ADMIN"))
            result.add("catalog:publish");
        return List.copyOf(result);
    }

    private void setAuthentication(String name, String sid, List<String> roles) {
        var auth =
                UsernamePasswordAuthenticationToken.authenticated(
                        name, null, roles.stream().map(SimpleGrantedAuthority::new).toList());
        auth.setDetails(sid);
        var context = SecurityContextHolder.createEmptyContext();
        context.setAuthentication(auth);
        SecurityContextHolder.setContext(context);
    }

    void fail(HttpServletResponse response, int status, String code, String message)
            throws IOException {
        response.setStatus(status);
        response.setContentType("application/json");
        json.writeValue(response.getOutputStream(), ApiResult.error(code, message, status == 503));
    }
}
