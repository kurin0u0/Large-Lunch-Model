package com.largelunch.interfaces.common;

import com.largelunch.common.api.ApiResult;
import com.largelunch.common.error.BizException;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.ConstraintViolationException;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.transaction.TransactionException;
import org.springframework.validation.BindException;
import org.springframework.web.ErrorResponse;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.context.request.async.AsyncRequestNotUsableException;
import org.springframework.web.context.request.async.AsyncRequestTimeoutException;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

@RestControllerAdvice
public class GlobalExceptionHandler {
    @ExceptionHandler(Exception.class)
    public ResponseEntity<ApiResult<Void>> handle(
            Exception ex, HttpServletResponse servletResponse) {
        // Once SSE headers are committed, a second JSON response corrupts the stream.
        if (servletResponse.isCommitted() || ex instanceof AsyncRequestNotUsableException)
            return null;
        Long retryAfter = null;
        int status = 500;
        String code = "INTERNAL_ERROR";
        String message = "Request failed";
        if (ex instanceof BizException b) {
            status = b.status();
            code = b.code();
            message = b.getMessage();
            retryAfter = b.retryAfterSeconds();
        } else if (ex instanceof AsyncRequestTimeoutException) {
            status = 503;
            code = "PROVIDER_TIMEOUT";
            message = "Request timed out. Check the existing request before retrying.";
        } else if (ex instanceof AccessDeniedException) {
            status = 403;
            code = "FORBIDDEN";
        } else if (ex instanceof BindException
                || ex instanceof MethodArgumentTypeMismatchException
                || ex instanceof ConstraintViolationException
                || ex instanceof HttpMessageNotReadableException) {
            status = 400;
            code = "VALIDATION_ERROR";
        } else if (ex instanceof ErrorResponse r) {
            status = r.getStatusCode().value();
            code =
                    switch (status) {
                        case 404 -> "NOT_FOUND";
                        case 405 -> "METHOD_NOT_ALLOWED";
                        case 413 -> "REQUEST_TOO_LARGE";
                        case 415 -> "UNSUPPORTED_MEDIA_TYPE";
                        case 503 -> "SERVICE_UNAVAILABLE";
                        default -> "VALIDATION_ERROR";
                    };
        } else if (ex instanceof DataAccessException || ex instanceof TransactionException) {
            status = 503;
            code = "SERVICE_UNAVAILABLE";
        }
        if (status >= 500) {
            // SQL, HTTP and validation exception messages can include PII or credentials.
            LoggerFactory.getLogger(getClass())
                    .error(
                            "failure code={} class={} at={}",
                            code,
                            ex.getClass().getName(),
                            ex.getStackTrace().length == 0 ? "unknown" : ex.getStackTrace()[0]);
        }
        var response =
                ResponseEntity.status(status)
                        .contentType(org.springframework.http.MediaType.APPLICATION_JSON);
        boolean retryable = status == 503 && !"PROVIDER_TIMEOUT".equals(code);
        if (status == 429 && "USER_DAILY_QUOTA_EXCEEDED".equals(code)) {
            var now = Instant.now();
            retryAfter =
                    now.truncatedTo(ChronoUnit.DAYS).plus(1, ChronoUnit.DAYS).getEpochSecond()
                            - now.getEpochSecond();
        } else if (status == 429 && "USER_RATE_LIMITED".equals(code)) {
            retryAfter = 60L;
            retryable = true;
        }
        if (retryAfter != null) response.header("Retry-After", retryAfter.toString());
        return response.body(ApiResult.error(code, message, retryable));
    }
}
