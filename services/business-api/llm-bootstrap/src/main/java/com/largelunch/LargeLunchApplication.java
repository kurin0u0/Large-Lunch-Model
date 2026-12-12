package com.largelunch;

import java.time.Clock;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication
@EnableScheduling
public class LargeLunchApplication {
    public static void main(String[] args) {
        SpringApplication.run(LargeLunchApplication.class, args);
    }

    @Bean
    Clock clock() { return Clock.systemUTC(); }
}
