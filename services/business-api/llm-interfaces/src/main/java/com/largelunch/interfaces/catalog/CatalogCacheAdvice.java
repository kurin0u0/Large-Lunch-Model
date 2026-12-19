package com.largelunch.interfaces.catalog;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.largelunch.common.api.ApiResult;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.Set;
import org.springframework.core.MethodParameter;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.converter.HttpMessageConverter;
import org.springframework.http.server.*;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.ServletWebRequest;
import org.springframework.web.servlet.mvc.method.annotation.ResponseBodyAdvice;

/** Only successful public reads can opt out of the private default in RequestTraceFilter. */
@RestControllerAdvice(assignableTypes = CatalogController.class)
public class CatalogCacheAdvice implements ResponseBodyAdvice<Object> {
    private static final Set<String> PRIVATE_FILTERS =
            Set.of("near", "q", "allergens", "excludeProteins", "diet", "excludeRestaurants");
    private final ObjectMapper json;

    public CatalogCacheAdvice(ObjectMapper json) {
        this.json = json;
    }

    @Override
    public boolean supports(
            MethodParameter method, Class<? extends HttpMessageConverter<?>> converter) {
        return method.getContainingClass() == CatalogController.class;
    }

    @Override
    public Object beforeBodyWrite(
            Object body,
            MethodParameter method,
            MediaType media,
            Class<? extends HttpMessageConverter<?>> converter,
            ServerHttpRequest request,
            ServerHttpResponse response) {
        if (!(body instanceof ApiResult<?> result)
                || !"OK".equals(result.code())
                || !(request instanceof ServletServerHttpRequest incoming)
                || !(response instanceof ServletServerHttpResponse outgoing)) return body;
        var req = incoming.getServletRequest();
        var res = outgoing.getServletResponse();
        if (!"GET".equals(req.getMethod())
                || res.getStatus() != 200
                || req.getHeader(HttpHeaders.AUTHORIZATION) != null
                || req.getHeader(HttpHeaders.COOKIE) != null
                || req.getHeader("X-Request-Id") != null
                || res.containsHeader(HttpHeaders.SET_COOKIE)
                || req.getParameterMap().keySet().stream().anyMatch(PRIVATE_FILTERS::contains))
            return body;

        // Dynamic prices, permissions, hours and verification can change independently of
        // publication.
        // Revalidate those representations before reuse. Only static taxonomy can be served
        // offline.
        boolean taxonomy = req.getRequestURI().equals("/api/v1/taxonomy");
        res.setHeader(
                HttpHeaders.CACHE_CONTROL,
                taxonomy ? "public, max-age=60" : "public, no-cache, must-revalidate");
        res.addHeader(HttpHeaders.VARY, "Authorization, Cookie, X-Request-Id");
        String tag = weakTag(result.data());
        res.setHeader(HttpHeaders.ETAG, tag);
        if (new ServletWebRequest(req, res).checkNotModified(tag)) return null;
        return body;
    }

    private String weakTag(Object data) {
        try {
            byte[] digest =
                    MessageDigest.getInstance("SHA-256").digest(json.writeValueAsBytes(data));
            return "W/\"" + HexFormat.of().formatHex(digest) + "\"";
        } catch (JsonProcessingException | NoSuchAlgorithmException e) {
            throw new IllegalStateException("Cannot hash catalog response", e);
        }
    }
}
