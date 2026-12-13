package com.largelunch.infra.catalog;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.github.benmanes.caffeine.cache.Cache;
import com.github.benmanes.caffeine.cache.Caffeine;
import com.largelunch.domain.catalog.CatalogData.Venue;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.ThreadLocalRandom;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.DataAccessException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;

@Component
public class VenueCacheManager {
    private final Cache<String, List<Venue>> local =
            Caffeine.newBuilder().expireAfterWrite(Duration.ofSeconds(20)).maximumSize(4).build();
    private final StringRedisTemplate redis;
    private final ObjectMapper json;
    private final CatalogMapper mapper;
    private final String prefix;

    public VenueCacheManager(
            StringRedisTemplate redis,
            ObjectMapper json,
            CatalogMapper mapper,
            @Value("${spring.profiles.active:default}") String env) {
        this.redis = redis;
        this.json = json;
        this.mapper = mapper;
        this.prefix = "llm:" + env + ":catalog:v";
    }

    // The caller checks the live MySQL policy and pointer even on L1 hits. No private data is
    // cached.
    public List<Venue> venues(CatalogMapper.State state) {
        String key = prefix + state.revision() + ":venues:" + state.releaseId();
        return local.get(key, ignored -> load(key, state.releaseId()));
    }

    private List<Venue> load(String key, String releaseId) {
        try {
            String raw = redis.opsForValue().get(key);
            if (raw != null) return json.readValue(raw, new TypeReference<List<Venue>>() {});
        } catch (DataAccessException | JsonProcessingException ignored) {
            // A failed cache or incompatible cache document falls through to the database.
        }
        List<Venue> values =
                mapper.profiles(releaseId).stream()
                        .map(
                                raw -> {
                                    try {
                                        return json.readValue(raw, Venue.class);
                                    } catch (JsonProcessingException e) {
                                        throw new IllegalStateException(
                                                "Invalid catalog profile", e);
                                    }
                                })
                        .toList();
        try {
            redis.opsForValue()
                    .set(
                            key,
                            json.writeValueAsString(values),
                            Duration.ofSeconds(ThreadLocalRandom.current().nextLong(90, 121)));
        } catch (DataAccessException | JsonProcessingException ignored) {
            // The read model is reconstructible.
        }
        return values;
    }
}
