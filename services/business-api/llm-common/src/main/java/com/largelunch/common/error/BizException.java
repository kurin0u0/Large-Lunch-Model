package com.largelunch.common.error;

public class BizException extends RuntimeException {
    private final int status;
    private final String code;
    private final Long retryAfterSeconds;

    public BizException(int status, String code, String message) {
        this(status, code, message, null);
    }

    public BizException(int status, String code, String message, Long retryAfterSeconds) {
        super(message);
        this.retryAfterSeconds = retryAfterSeconds;
        this.status = status;
        this.code = code;
    }

    public int status() {
        return status;
    }

    public Long retryAfterSeconds() {
        return retryAfterSeconds;
    }

    public String code() {
        return code;
    }
}
