package com.largelunch.app.auth;

import com.largelunch.infra.auth.ChallengeClient;
import org.springframework.stereotype.Service;

@Service
public class TurnstileService {
    private final ChallengeClient client;

    public TurnstileService(ChallengeClient client) {
        this.client = client;
    }

    public void verify(String token, String action) {
        client.verify(token, action);
    }
}
