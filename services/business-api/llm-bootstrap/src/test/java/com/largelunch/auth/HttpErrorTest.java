package com.largelunch.auth;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

import com.largelunch.common.error.BizException;
import com.largelunch.interfaces.common.GlobalExceptionHandler;
import jakarta.servlet.http.HttpServletResponse;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.context.request.async.AsyncRequestNotUsableException;
import org.springframework.web.context.request.async.AsyncRequestTimeoutException;

class HttpErrorTest {
    @org.springframework.boot.test.context.TestComponent
    @RestController
    static class Errors {
        @GetMapping("/failure/{code}")
        void failure(@PathVariable String code, HttpServletResponse response) throws Exception {
            switch (code) {
                case "timeout" -> throw new AsyncRequestTimeoutException();
                case "committed" -> {
                    response.setContentType("text/event-stream");
                    response.getWriter().write("event:status\n\n");
                    response.flushBuffer();
                    throw new AsyncRequestTimeoutException();
                }
                case "disconnect" -> throw new AsyncRequestNotUsableException("closed");
                default -> throw new BizException(429, code, "wait");
            }
        }
    }

    private final MockMvc mvc =
            MockMvcBuilders.standaloneSetup(new Errors())
                    .setControllerAdvice(new GlobalExceptionHandler())
                    .build();

    @Test
    void quotaAndConcurrencyDoNotPromiseRetriesInSixtySeconds() throws Exception {
        mvc.perform(get("/failure/USER_DAILY_QUOTA_EXCEEDED"))
                .andExpect(status().isTooManyRequests())
                .andExpect(jsonPath("$.retryable").value(false))
                .andExpect(header().exists("Retry-After"));
        mvc.perform(get("/failure/USER_CONCURRENCY_LIMITED"))
                .andExpect(status().isTooManyRequests())
                .andExpect(jsonPath("$.retryable").value(false))
                .andExpect(header().doesNotExist("Retry-After"));
        mvc.perform(get("/failure/USER_RATE_LIMITED"))
                .andExpect(status().isTooManyRequests())
                .andExpect(jsonPath("$.retryable").value(true))
                .andExpect(header().string("Retry-After", "60"));
    }

    @Test
    void timeoutsAreNotValidationErrorsAndClosedStreamsNeverGetJson() throws Exception {
        mvc.perform(get("/failure/timeout"))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.code").value("PROVIDER_TIMEOUT"))
                .andExpect(jsonPath("$.retryable").value(false));
        mvc.perform(get("/failure/committed")).andExpect(content().string("event:status\n\n"));
        mvc.perform(get("/failure/disconnect")).andExpect(content().string(""));
    }
}
