import asyncio
import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from math import isfinite
from typing import Any

from app.core.config import Settings
from app.modules.detection.contract import DetectionContext, DetectionResult
from app.modules.detection.ml.models import (
    INVITATIONS,
    MODELS,
    NEGATIVE,
    PROMOTION,
    TEMPLATE,
    Model,
    load_classifier,
    score_batch,
)

logger = logging.getLogger(__name__)
Evaluation = tuple[list[DetectionResult], dict[str, str]]


class MLDetector:
    def __init__(self, model: Model, settings: Settings, executor: ThreadPoolExecutor):
        self.model = model
        self.settings = settings
        self.executor = executor
        self.classifier: Any = None
        self.running: asyncio.Future | None = None

    def load(self) -> None:
        if self.classifier is None:
            self.classifier = load_classifier(self.model, self.settings.ml_device)

    def predict_batch(self, texts: list[str]) -> list[float]:
        self.load()
        return score_batch(
            self.classifier, self.model, texts, self.settings.ml_promotion_variant
        )

    async def detect_batch(self, texts: list[str], live: bool) -> list[DetectionResult]:
        threshold = self.settings.ml_threshold(self.model.rule_id, live=live)
        if threshold is None:
            raise ValueError("Live ML requires explicit thresholds")
        if self.running is not None and not self.running.done():
            raise BlockingIOError("Classifier busy")
        future = asyncio.get_running_loop().run_in_executor(
            self.executor,
            self.predict_batch,
            texts,
        )
        self.running = future
        # A timed-out native inference still occupies its slot until the thread exits.
        future.add_done_callback(_consume_exception)
        scores = await asyncio.wait_for(
            asyncio.shield(future), self.settings.ml_timeout_seconds
        )
        if len(scores) != len(texts):
            raise ValueError("Incomplete classifier batch")
        return [self.result(score, threshold) for score in scores]

    def result(self, score: float, threshold: float) -> DetectionResult:
        if not isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Invalid classifier score")
        evidence = {
            "model": self.model.name,
            "revision": self.model.revision,
            "threshold": threshold,
            "score": score,
        }
        if self.model == PROMOTION:
            evidence.update(
                positive=INVITATIONS[self.settings.ml_promotion_variant],
                negative=NEGATIVE,
                hypothesis_template=TEMPLATE,
                multi_label=False,
            )
        else:
            evidence["positive"] = "toxic"
        return DetectionResult(
            self.model.rule_id,
            score >= threshold,
            evidence,
            "MACHINE_LEARNING",
            score,
            f"{self.model.name}@{self.model.revision}",
        )


def _consume_exception(future: asyncio.Future) -> None:
    if not future.cancelled():
        future.exception()


class MLRuntime:
    def __init__(self, settings: Settings):
        self.batch_sizes: Counter[int] = Counter()
        self.batch_size = settings.ml_batch_size
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="local-ml")
        self.detectors = tuple(
            MLDetector(model, settings, self.executor) for model in MODELS
        )
        self.preparation: asyncio.Task[None] | None = None

    async def prepare(self) -> None:
        # A disconnected caller must not start a second copy of the same weights.
        if self.preparation is None or (
            self.preparation.done() and self.preparation.exception() is not None
        ):
            self.preparation = asyncio.create_task(self._load())
            self.preparation.add_done_callback(_consume_exception)
        await asyncio.shield(self.preparation)

    async def _load(self) -> None:
        loop = asyncio.get_running_loop()
        for detector in self.detectors:
            await loop.run_in_executor(self.executor, detector.load)

    async def evaluate(self, context: DetectionContext) -> Evaluation:
        if context.profile == "stub_ml":
            # Exercise the two worker slots without inventing a detection.
            loop = asyncio.get_running_loop()
            await asyncio.gather(
                *(
                    loop.run_in_executor(self.executor, len, context.message_content)
                    for _ in self.detectors
                )
            )
            return [], {}
        return (await self.evaluate_batch([context]))[0]

    async def evaluate_batch(
        self, contexts: list[DetectionContext]
    ) -> list[Evaluation]:
        if not 1 <= len(contexts) <= self.batch_size:
            raise ValueError("Invalid ML batch size")
        first = contexts[0]
        if not all(first.can_batch_with(ctx) for ctx in contexts):
            raise ValueError("Incompatible ML contexts")
        self.batch_sizes[len(contexts)] += 1
        texts = [ctx.message_content for ctx in contexts]
        results = await asyncio.gather(
            *(
                detector.detect_batch(texts, first.source == "TWITCH")
                for detector in self.detectors
            ),
            return_exceptions=True,
        )
        evaluations: list[Evaluation] = [([], {}) for _ in contexts]
        for detector, result in zip(self.detectors, results, strict=True):
            if isinstance(result, asyncio.CancelledError):
                raise result
            if isinstance(result, BaseException):
                if isinstance(result, TimeoutError):
                    reason = "timeout"
                elif isinstance(result, BlockingIOError):
                    reason = "busy"
                else:
                    reason = "error"
                for _, failures in evaluations:
                    failures[str(detector.model.rule_id)] = reason
                logger.warning(
                    "ML %s (rule %s, session %s)",
                    reason,
                    detector.model.rule_id,
                    first.session_id,
                )
            else:
                for (findings, _), finding in zip(evaluations, result, strict=True):
                    if finding.detected:
                        findings.append(finding)
        return evaluations

    def close(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)
