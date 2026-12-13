package com.largelunch;

import java.time.Clock;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication(
        exclude =
                org.springframework.boot.autoconfigure.security.servlet
                        .UserDetailsServiceAutoConfiguration.class)
@EnableScheduling
public class LargeLunchApplication {
    public static void main(String[] args) {
        if (args.length == 1 && args[0].equals("migrate")) {
            SchemaMigration.run();
            return;
        }
        SpringApplication.run(LargeLunchApplication.class, args);
    }

    @Bean
    Clock clock() {
        return Clock.systemUTC();
    }
}
