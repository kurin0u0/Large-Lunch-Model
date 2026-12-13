# The release build consumes exactly the JAR produced by ./mvnw verify.
FROM eclipse-temurin:21-jre-alpine
WORKDIR /opt/lunch
COPY llm-bootstrap/target/business-api.jar /opt/lunch/app.jar
USER 10001:10001
ENV SERVER_ADDRESS=0.0.0.0
EXPOSE 8080
HEALTHCHECK --interval=5s --timeout=3s --start-period=40s --retries=10 \
    CMD wget --quiet --spider http://127.0.0.1:8080/actuator/health/readiness || exit 1
ENTRYPOINT ["java","-XX:MaxRAMPercentage=70","-Duser.timezone=UTC","-jar","app.jar"]
