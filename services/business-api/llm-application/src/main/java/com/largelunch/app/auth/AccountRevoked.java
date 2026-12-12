package com.largelunch.app.auth;

/** A null sessionId means the whole account was signed out. */
public record AccountRevoked(long userId, String sessionId) {}
