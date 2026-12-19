package com.largelunch;

import org.flywaydb.core.Flyway;

/** Standalone, non-web entrypoint. Only this one-shot container receives the DDL account. */
final class SchemaMigration {
    private SchemaMigration() {}

    static void run() {
        var url =
                "jdbc:mysql://"
                        + required("DB_HOST")
                        + ":"
                        + System.getenv().getOrDefault("DB_PORT", "3306")
                        + "/"
                        + required("DB_NAME")
                        + "?connectionTimeZone=UTC&forceConnectionTimeZoneToSession=true&sslMode=REQUIRED";
        Flyway.configure()
                .dataSource(url, required("DB_MIGRATION_USER"), required("DB_MIGRATION_PASSWORD"))
                .cleanDisabled(true)
                .validateOnMigrate(true)
                .load()
                .migrate();
    }

    private static String required(String key) {
        var value = System.getenv(key);
        if (value == null || value.isBlank()) throw new IllegalArgumentException("Missing " + key);
        return value;
    }
}
