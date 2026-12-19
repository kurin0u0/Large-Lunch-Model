package com.largelunch.interfaces.recommendation;

import com.largelunch.app.recommendation.RecommendationService;
import com.largelunch.app.recommendation.RecommendationService.Dispatch;
import com.largelunch.common.error.BizException;
import jakarta.annotation.PreDestroy;
import java.io.IOException;
import java.util.Map;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import org.slf4j.MDC;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

@Component
public class StreamDispatcher {
    private final ThreadPoolExecutor workers =
            new ThreadPoolExecutor(
                    2,
                    12,
                    30,
                    TimeUnit.SECONDS,
                    new SynchronousQueue<>(),
                    Thread.ofPlatform().name("ai-stream-", 0).factory());
    private final ScheduledThreadPoolExecutor timers =
            new ScheduledThreadPoolExecutor(
                    2, Thread.ofPlatform().name("ai-heartbeat-", 0).factory());
    private final ExecutorService cancellations = Executors.newVirtualThreadPerTaskExecutor();
    private final RecommendationService service;

    public StreamDispatcher(RecommendationService service) {
        this.service = service;
        timers.setRemoveOnCancelPolicy(true);
    }

    @PreDestroy
    void shutdown() {
        workers.shutdown();
        timers.shutdown();
        cancellations.shutdown();
    }

    public SseEmitter start(Dispatch job) {
        var emitter = new SseEmitter(90000L);
        var seq = new AtomicInteger();
        var cancelled = new AtomicBoolean();
        var heartbeat = new AtomicReference<ScheduledFuture<?>>();
        Runnable cancel =
                () -> {
                    if (!cancelled.compareAndSet(false, true)) return;
                    var beat = heartbeat.get();
                    if (beat != null) beat.cancel(false);
                    if (!job.replay() && !job.candidates().isEmpty())
                        cancellations.execute(() -> service.cancel(job.actor().userId(), job.id()));
                };
        emitter.onTimeout(cancel);
        emitter.onError(ignored -> cancel.run());
        var requestId = MDC.get("request_id");
        Runnable stream =
                () -> {
                    var beat =
                            timers.scheduleAtFixedRate(
                                    () -> {
                                        try {
                                            emitter.send(SseEmitter.event().comment("heartbeat"));
                                        } catch (IOException | IllegalStateException gone) {
                                            cancel.run();
                                        }
                                    },
                                    15,
                                    15,
                                    TimeUnit.SECONDS);
                    heartbeat.set(beat);
                    if (cancelled.get()) {
                        beat.cancel(false);
                        return;
                    }
                    try (var ignored = MDC.putCloseable("request_id", requestId)) {
                        if (!job.replay())
                            send(
                                    emitter,
                                    job.id(),
                                    seq,
                                    "status",
                                    Map.of(
                                            "state",
                                            job.candidates().isEmpty() ? "COMPLETED" : "ADMITTED"));
                        var status =
                                service.execute(
                                        job,
                                        text ->
                                                send(
                                                        emitter,
                                                        job.id(),
                                                        seq,
                                                        "delta",
                                                        Map.of("text", text)));
                        if (job.replay())
                            send(
                                    emitter,
                                    job.id(),
                                    seq,
                                    "status",
                                    Map.of("state", status.state(), "replay", true));
                        if (status.result() != null)
                            send(emitter, job.id(), seq, "result", status.result());
                        else if (status.errorCode() != null)
                            send(
                                    emitter,
                                    job.id(),
                                    seq,
                                    "error",
                                    Map.of("code", status.errorCode()));
                        send(emitter, job.id(), seq, "done", Map.of("state", status.state()));
                        emitter.complete();
                    } catch (RuntimeException failure) {
                        try {
                            cancel.run();
                        } finally {
                            emitter.completeWithError(failure);
                        }
                    } finally {
                        beat.cancel(false);
                    }
                };
        if (job.replay() || job.candidates().isEmpty()) {
            stream.run();
        } else {
            try {
                workers.execute(stream);
            } catch (RejectedExecutionException busy) {
                cancel.run();
                throw new BizException(503, "AI_CAPACITY_EXHAUSTED", "No stream worker available");
            }
        }
        return emitter;
    }

    private void send(SseEmitter emitter, String id, AtomicInteger seq, String event, Object data) {
        try {
            emitter.send(
                    SseEmitter.event()
                            .name(event)
                            .data(
                                    Map.of(
                                            "request_id",
                                            id,
                                            "seq",
                                            seq.incrementAndGet(),
                                            "data",
                                            data)));
        } catch (IOException disconnected) {
            throw new IllegalStateException(disconnected);
        }
    }
}
