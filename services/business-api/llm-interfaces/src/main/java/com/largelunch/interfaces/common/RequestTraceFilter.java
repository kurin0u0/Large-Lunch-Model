package com.largelunch.interfaces.common;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.largelunch.common.api.ApiResult;
import jakarta.servlet.*;
import jakarta.servlet.http.*;
import java.io.*;
import java.util.UUID;
import org.slf4j.MDC;
import org.springframework.web.filter.OncePerRequestFilter;

/** Registered only in the security chain, after CORS and before JWT validation. */
public class RequestTraceFilter extends OncePerRequestFilter {
    private final ObjectMapper json;

    public RequestTraceFilter(ObjectMapper json) {
        this.json = json;
    }

    @Override
    protected void doFilterInternal(
            HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String id = request.getHeader("X-Request-Id");
        if (id == null || !id.matches("[A-Za-z0-9._-]{1,64}")) id = UUID.randomUUID().toString();
        response.setHeader("X-Request-Id", id);
        response.setHeader("Cache-Control", "private, no-store");
        try (var ignored = MDC.putCloseable("request_id", id)) {
            if (request.getMethod().equals("POST")
                    && org.springframework.web.util.UrlPathHelper.defaultInstance
                            .getPathWithinApplication(request)
                            .equals("/api/v1/recommendations/stream")) {
                // Limit even chunked requests before Jackson buffers user text.
                byte[] body = request.getInputStream().readNBytes(32769);
                if (body.length > 32768) {
                    response.setStatus(413);
                    response.setContentType("application/json");
                    json.writeValue(
                            response.getOutputStream(),
                            ApiResult.error("REQUEST_TOO_LARGE", "32 KiB limit", false));
                    return;
                }
                request =
                        new HttpServletRequestWrapper(request) {
                            @Override
                            public ServletInputStream getInputStream() {
                                var source = new ByteArrayInputStream(body);
                                return new ServletInputStream() {
                                    public int read() {
                                        return source.read();
                                    }

                                    public boolean isFinished() {
                                        return source.available() == 0;
                                    }

                                    public boolean isReady() {
                                        return true;
                                    }

                                    public void setReadListener(ReadListener listener) {
                                        throw new UnsupportedOperationException();
                                    }
                                };
                            }
                        };
            }
            chain.doFilter(request, response);
        }
    }
}
