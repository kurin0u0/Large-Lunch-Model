package com.largelunch.interfaces.common;

import com.largelunch.common.api.ApiResult;
import com.largelunch.common.error.BizException;
import jakarta.validation.ConstraintViolationException;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.transaction.TransactionException;
import org.springframework.validation.BindException;
import org.springframework.web.ErrorResponse;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

@RestControllerAdvice
public class GlobalExceptionHandler {
    @ExceptionHandler(Exception.class)
    public ResponseEntity<ApiResult<Void>> handle(Exception ex) {
        int status = 500;
        String code = "INTERNAL_ERROR";
        String message = "Request failed";
        if (ex instanceof BizException b) {
            status = b.status();
            code = b.code();
            message = b.getMessage();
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
                        case 415 -> "UNSUPPORTED_MEDIA_TYPE";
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
        if (status == 429 || status == 503) response.header("Retry-After", "60");
        return response.body(ApiResult.error(code, message, status == 429 || status == 503));
    }
}
