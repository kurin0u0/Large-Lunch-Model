# Local Compose builds from source without installing a host JDK.
FROM maven:3.9.11-eclipse-temurin-21-alpine AS compile
WORKDIR /build
COPY . .
RUN --mount=type=cache,target=/root/.m2 mvn -B -ntp -Dmaven.test.skip=true clean package

FROM eclipse-temurin:21-jre-alpine AS runtime
WORKDIR /opt/lunch
USER 10001:10001
ENV SERVER_ADDRESS=0.0.0.0
EXPOSE 8080
HEALTHCHECK --interval=5s --timeout=3s --start-period=40s --retries=10 \
    CMD wget --quiet --spider http://127.0.0.1:8080/actuator/health/readiness || exit 1
ENTRYPOINT ["java","-XX:MaxRAMPercentage=70","-Duser.timezone=UTC","-jar","app.jar"]

FROM runtime AS development
COPY --from=compile /build/llm-bootstrap/target/business-api.jar /opt/lunch/app.jar

# BuildKit skips the compile stage for CI and release. Promote the verified JAR.
FROM runtime AS release
COPY llm-bootstrap/target/business-api.jar /opt/lunch/app.jar
