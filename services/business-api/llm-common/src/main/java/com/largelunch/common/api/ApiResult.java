package com.largelunch.common.api;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.time.Instant;
import org.slf4j.MDC;

public record ApiResult<T>(
        String code,
        @JsonProperty("biz_code") String bizCode,
        String message,
        T data,
        @JsonProperty("request_id") String requestId,
        boolean retryable,
        Instant timestamp) {
    public static <T> ApiResult<T> ok(T data) {
        return new ApiResult<>(
                "OK", "00000", "OK", data, MDC.get("request_id"), false, Instant.now());
    }

    public static <T> ApiResult<T> error(String code, String message, boolean retryable) {
        String family =
                switch (code) {
                    case "VALIDATION_ERROR",
                            "REQUEST_TOO_LARGE",
                            "METHOD_NOT_ALLOWED",
                            "UNSUPPORTED_MEDIA_TYPE" ->
                            "A0100";
                    case "REFRESH_RETRY",
                            "INVALID_CREDENTIALS",
                            "AUTH_REQUIRED",
                            "SESSION_REVOKED",
                            "INVALID_VERIFICATION_CODE",
                            "WEAK_PASSWORD",
                            "VERIFICATION_CODE_EXPIRED",
                            "EMAIL_ALREADY_REGISTERED" ->
                            "A0200";
                    case "SEPARATION_OF_DUTIES",
                            "FORBIDDEN",
                            "NOT_FOUND",
                            "ACCOUNT_DISABLED",
                            "EMAIL_VERIFICATION_REQUIRED",
                            "BOT_VERIFICATION_FAILED" ->
                            "A0300";
                    case "NO_CANDIDATES", "SOURCE_NOT_PERMITTED" -> "A0400";
                    case "PROVIDER_TIMEOUT",
                            "INVALID_MODEL_OUTPUT",
                            "AI_TEMPORARILY_UNAVAILABLE",
                            "BOT_VERIFICATION_UNAVAILABLE",
                            "EMAIL_DELIVERY_UNAVAILABLE" ->
                            "C0100";
                    case "DATA_CHANGED",
                            "INTERNAL_ERROR",
                            "SERVICE_UNAVAILABLE",
                            "AI_CAPACITY_EXHAUSTED" ->
                            "B0100";
                    default -> "A0500";
                };
        return new ApiResult<>(
                code, family, message, null, MDC.get("request_id"), retryable, Instant.now());
    }
}
