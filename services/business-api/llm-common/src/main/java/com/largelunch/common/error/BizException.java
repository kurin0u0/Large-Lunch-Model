package com.largelunch.common.error;

public class BizException extends RuntimeException {
    private final int status;
    private final String code;

    public BizException(int status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    public int status() {
        return status;
    }

    public String code() {
        return code;
    }
}
