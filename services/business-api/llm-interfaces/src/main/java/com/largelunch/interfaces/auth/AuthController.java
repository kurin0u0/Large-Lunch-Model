package com.largelunch.interfaces.auth;

import com.largelunch.app.auth.AuthService;
import com.largelunch.app.auth.SessionManager;
import com.largelunch.app.auth.SessionManager.ProfileVO;
import com.largelunch.app.auth.SessionManager.TokenVO;
import com.largelunch.common.api.ApiResult;
import com.largelunch.domain.auth.Credentials;
import com.largelunch.domain.auth.Credentials.Purpose;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.http.HttpHeaders;
import org.springframework.http.ResponseCookie;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1")
public class AuthController {
    private static final String COOKIE = "llm_refresh";
    private final AuthService auth;
    private final SessionManager sessions;

    public AuthController(AuthService auth, SessionManager sessions) {
        this.auth = auth;
        this.sessions = sessions;
    }

    public record EmailCodeCmd(
            @NotBlank @Email @Size(max = 254) String email,
            @NotNull Purpose purpose,
            String turnstileToken) {
        public EmailCodeCmd {
            email = Credentials.normalize(email);
        }
    }

    public record PasswordCmd(
            @NotBlank @Email @Size(max = 254) String email,
            @NotNull @Size(max = 72) String password,
            @NotNull @Pattern(regexp = "[0-9]{6}") String code,
            String turnstileToken) {
        public PasswordCmd {
            email = Credentials.normalize(email);
        }
    }

    public record LoginCmd(
            @NotBlank @Email @Size(max = 254) String email,
            @NotNull @Size(max = 72) String password,
            String turnstileToken) {
        public LoginCmd {
            email = Credentials.normalize(email);
        }
    }

    public record VerifyCmd(@NotNull @Pattern(regexp = "[0-9]{6}") String code) {}

    @PostMapping("/auth/email-codes")
    public ApiResult<Void> send(@Valid @RequestBody EmailCodeCmd cmd, HttpServletRequest request) {
        auth.sendCode(cmd.email(), cmd.purpose(), cmd.turnstileToken(), request.getRemoteAddr());
        return ApiResult.ok(null);
    }

    @PostMapping("/auth/register")
    public ApiResult<TokenVO> register(
            @Valid @RequestBody PasswordCmd cmd, HttpServletResponse response) {
        return issue(
                auth.register(cmd.email(), cmd.password(), cmd.code(), cmd.turnstileToken()),
                response);
    }

    @PostMapping("/auth/login")
    public ApiResult<TokenVO> login(
            @Valid @RequestBody LoginCmd cmd,
            HttpServletRequest request,
            HttpServletResponse response) {
        return issue(
                auth.login(
                        cmd.email(), cmd.password(), cmd.turnstileToken(), request.getRemoteAddr()),
                response);
    }

    @PostMapping("/auth/password/reset")
    public ApiResult<Void> reset(@Valid @RequestBody PasswordCmd cmd) {
        auth.reset(cmd.email(), cmd.password(), cmd.code(), cmd.turnstileToken());
        return ApiResult.ok(null);
    }

    @PostMapping("/auth/email/verify")
    public ApiResult<Void> verify(
            @Valid @RequestBody VerifyCmd cmd, @RequestAttribute ProfileVO currentUser) {
        auth.verify(currentUser, cmd.code());
        return ApiResult.ok(null);
    }

    @PostMapping("/auth/refresh")
    public ApiResult<TokenVO> refresh(
            @CookieValue(name = COOKIE, required = false) String cookie,
            HttpServletResponse response) {
        return issue(sessions.refresh(cookie), response);
    }

    @PostMapping("/auth/logout")
    public ApiResult<Void> logout(
            @CookieValue(name = COOKIE, required = false) String cookie,
            HttpServletResponse response) {
        sessions.logout(cookie);
        setCookie(response, "", 0);
        return ApiResult.ok(null);
    }

    @GetMapping("/me")
    public ApiResult<ProfileVO> me(@RequestAttribute ProfileVO currentUser) {
        return ApiResult.ok(currentUser);
    }

    @PostMapping("/admin/users/{id}/disable")
    @PreAuthorize("hasRole('ADMIN')")
    public ApiResult<Void> disable(@PathVariable long id, Authentication actor) {
        auth.disable(Long.parseLong(actor.getName()), id);
        return ApiResult.ok(null);
    }

    private ApiResult<TokenVO> issue(SessionManager.Issued issued, HttpServletResponse response) {
        setCookie(response, issued.refresh(), issued.cookieSeconds());
        return ApiResult.ok(issued.token());
    }

    private void setCookie(HttpServletResponse response, String value, long maxAge) {
        response.addHeader(
                HttpHeaders.SET_COOKIE,
                ResponseCookie.from(COOKIE, value)
                        .httpOnly(true)
                        .secure(sessions.secureCookie())
                        .sameSite("Lax")
                        .path("/api/v1/auth")
                        .maxAge(maxAge)
                        .build()
                        .toString());
    }
}
