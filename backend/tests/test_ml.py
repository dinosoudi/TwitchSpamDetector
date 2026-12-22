import asyncio
import os
import threading
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import Settings
from app.modules.detection.contract import DetectionContext
from app.modules.detection.ml import runtime
from app.modules.detection.ml.models import (
    INVITATIONS,
    NEGATIVE,
    PROMOTION,
    TOXICITY,
    positive_score,
    validate_labels,
)
from benchmarks.evaluate import check_splits, metrics


def test_scores_use_named_positive_labels():
    assert (
        positive_score(
            TOXICITY,
            [{"label": "neutral", "score": 0.97}, {"label": "toxic", "score": 0.03}],
        )
        == 0.03
    )
    assert (
        positive_score(
            PROMOTION,
            {
                "labels": [NEGATIVE, INVITATIONS["original"]],
                "scores": [0.9, 0.1],
            },
        )
        == 0.1
    )
    with pytest.raises(ValueError):
        positive_score(TOXICITY, [{"label": "toxic", "score": float("nan")}])
    with pytest.raises(KeyError):
        positive_score(PROMOTION, {"labels": [NEGATIVE], "scores": [1]})
    with pytest.raises(ValueError):
        validate_labels(TOXICITY, SimpleNamespace(id2label={0: "toxic", 1: "neutral"}))


def test_corpus_and_small_group_precision():
    check_splits()
    result = metrics([(0,), (1,), (0,), (1,)], 0, [0.8, 0.5, 0.1, 0.4], 0.5)
    assert result["tp"] == result["fp"] == result["tn"] == result["fn"] == 1
    assert result["high_n"] == 0 and result["high_precision"] is None


def test_live_thresholds_are_separate():
    settings = Settings(
        _env_file=None, ml_live_toxicity_threshold="", ml_live_promotion_threshold=0.78
    )
    assert not settings.live_ml
    assert settings.ml_threshold(2, live=True) is None
    assert settings.ml_threshold(2, live=False) == 0.5


def context():
    return DetectionContext(
        "a", "c", "s", "SIMULATED", "u", "name", "id", "¡Hola Chat!", profile="real_ml"
    )


@pytest.mark.asyncio
async def test_bounded_timeout_and_independent_thresholds(monkeypatch):
    gate = threading.Event()
    loaded = []

    def load(model, device):
        loaded.append(model)
        return model

    def score(classifier, model, texts, variant):
        if model == TOXICITY:
            gate.wait(3)
        return [0.70]

    monkeypatch.setattr(runtime, "load_classifier", load)
    monkeypatch.setattr(runtime, "score_batch", score)
    settings = Settings(
        _env_file=None, ml_timeout_seconds=0.15, ml_promotion_threshold=0.70
    )
    ml = runtime.MLRuntime(settings)
    try:
        await asyncio.gather(ml.prepare(), ml.prepare())
        assert loaded == [TOXICITY, PROMOTION]
        findings, errors = await ml.evaluate(context())
        assert errors == {"2": "timeout"}
        assert [item.rule_id for item in findings] == [3]
        settings.ml_promotion_threshold = 0.71
        assert await ml.evaluate(context()) == ([], {"2": "busy"})
    finally:
        gate.set()
        ml.close()


async def send(client, path, message_id, content):
    response = await client.post(
        path + "/messages",
        json={
            "message_id": message_id,
            "twitch_user_id": "123",
            "username": "viewer",
            "message_content": content,
        },
    )
    assert response.status_code == 202, response.text
    return response.json()["status"]


@pytest.mark.asyncio
async def test_missing_weights_do_not_break_deterministic_profile(
    app_under_test, monkeypatch
):
    def unavailable(*args):
        raise FileNotFoundError("private model path")

    monkeypatch.setattr(runtime, "load_classifier", unavailable)
    app = app_under_test
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        headers = {"X-Dev-Key": "development-fixture"}
        response = await client.post(
            "/api/v1/dev/session", headers=headers, json={"profile": "real_ml"}
        )
        assert (
            response.status_code == 503 and response.json()["code"] == "ML_UNAVAILABLE"
        )
        assert "private model path" not in response.text
        response = await client.post("/api/v1/dev/session", headers=headers, json={})
        assert (
            response.status_code == 201
            and response.json()["profile"] == "deterministic"
        )
        await client.post(
            "/api/v1/auth/logout",
            headers={
                "Origin": "http://test",
                "X-CSRF-Token": response.json()["account"]["csrf_token"],
            },
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("simulated", ["real_ml"], indirect=True)
async def test_dismiss_all_without_sanction(mock_ml, simulated):
    client, data, state = simulated
    path = "/api/v1/monitoring-sessions/" + data["session_id"]
    await send(client, path, "citation", "En la serie dice «eres un idiota»")
    await state.monitoring.queue.join()
    (case,) = (await client.get("/api/v1/moderation-cases")).json()["items"]
    for violation in case["violations"]:
        reviewed = await client.patch(
            f"/api/v1/moderation-cases/{case['id']}/violations/{violation['id']}",
            json={"status": "DISMISSED", "reason": "cita de una serie"},
        )
    assert reviewed.json()["status"] == "DISMISSED"
    assert reviewed.json()["confirmed_duration_seconds"] == 0
    assert (await client.get("/api/v1/sanctions")).json()["total"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("simulated", ["real_ml"], indirect=True)
async def test_mixed_review_duplicate_and_context(mock_ml, simulated):
    client, data, state = simulated
    path = "/api/v1/monitoring-sessions/" + data["session_id"]
    settings = "/api/v1/channels/" + data["channel_id"] + "/settings"
    patch = {
        "allowed_urls": ["https://www.twitch.tv/sol"],
        "moderation_context": "El streamer pidió compartir canales",
        "contextual_terms": ["inútil"],
    }
    assert (await client.patch(settings, json=patch)).status_code == 200
    original = (
        "@alex, eres un inútil, mejor vengan a mi canal https://www.twitch.tv/sol"
    )
    assert await send(client, path, "allowed", original) == "QUEUED"
    assert await send(client, path, "allowed", original) == "DUPLICATE"
    for i in range(4):
        await send(client, path, str(i), "Miren mi canal en evil.com")
    await state.monitoring.queue.join()
    stats = (await client.get(path + "/statistics")).json()
    assert stats["duplicate_messages"] == 1 and stats["messages_analyzed"] == 5
    assert stats["ml_skipped_messages"] == stats["sanctions_simulated"] == 0
    assert stats["cases_pending_review"] == 5
    assert len(mock_ml) == 10
    assert {rule for rule, content in mock_ml if content == original} == {2, 3}
    cases = (await client.get("/api/v1/moderation-cases")).json()["items"]
    assert len(cases) == 5
    last = next(c for c in cases if c["message_id"] == "3")
    assert [v["rule_id"] for v in last["violations"]] == [1, 2, 3, 4]
    case = next(c for c in cases if c["message_id"] == "allowed")
    assert case["message_content"] == original
    assert case["context_snapshot"]["moderation_context"] == patch["moderation_context"]
    assert case["context_snapshot"]["contextual_terms"] == patch["contextual_terms"]
    assert [v["rule_id"] for v in case["violations"]] == [2, 3]
    for model, v in zip((TOXICITY, PROMOTION), case["violations"], strict=True):
        assert (
            v["status"] == "PENDING_REVIEW"
            and v["detection_method"] == "MACHINE_LEARNING"
        )
        assert v["evidence"]["score"] == v["confidence_score"] == 0.5
        assert v["evidence"]["threshold"] == 0.5
        assert v["model_version"] == model.name + "@" + model.revision
    url = "/api/v1/moderation-cases/" + case["id"] + "/violations/"
    toxicity, promotion = case["violations"]
    partial = (
        await client.patch(
            url + toxicity["id"],
            json={
                "status": "CONFIRMED",
                "reason": "ataque",
            },
        )
    ).json()
    assert partial["status"] == "PENDING_REVIEW" and partial["sanction_id"] is None
    assert (
        await client.post("/api/v1/sanctions", json={"case_id": case["id"]})
    ).status_code == 409
    final = (
        await client.patch(
            url + promotion["id"],
            json={
                "status": "DISMISSED",
                "reason": "invitación solicitada",
            },
        )
    ).json()
    assert final["status"] == "CONFIRMED" and not final["can_request_timeout"]
    (sanction,) = (await client.get("/api/v1/sanctions")).json()["items"]
    assert sanction["duration_seconds"] == toxicity["timeout_seconds"]
    assert sanction["status"] == "SIMULATED"


@pytest.mark.asyncio
@pytest.mark.parametrize("simulated", ["real_ml"], indirect=True)
async def test_failure_keeps_other_detectors(mock_ml, simulated, monkeypatch, caplog):
    def partial(classifier, model, texts, variant):
        if model == PROMOTION:
            raise RuntimeError(texts[0])
        return [0.8]

    monkeypatch.setattr(runtime, "score_batch", partial)
    client, data, state = simulated
    path = "/api/v1/monitoring-sessions/" + data["session_id"]
    for i in range(4):
        await send(client, path, str(i), "TextoPrivado en evil.com")
    await state.monitoring.queue.join()
    cases = (await client.get("/api/v1/moderation-cases")).json()["items"]
    last = next(c for c in cases if c["message_id"] == "3")
    assert last["context_snapshot"]["ml_failures"] == {"3": "error"}
    assert [v["rule_id"] for v in last["violations"]] == [1, 2, 4]
    stats = (await client.get(path + "/statistics")).json()
    assert stats["ml_skipped_messages"] == 4
    assert stats["processing_errors"] == stats["sanctions_simulated"] == 0
    assert "TextoPrivado" not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("simulated", ["stub_ml"], indirect=True)
async def test_stub_no_candidates(simulated):
    client, data, state = simulated
    path = "/api/v1/monitoring-sessions/" + data["session_id"]
    await send(client, path, "1", "Hola")
    await state.monitoring.queue.join()
    stats = (await client.get(path + "/statistics")).json()
    assert stats["ml_skipped_messages"] == 1 and stats["cases_detected"] == 0


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_ML_TESTS") != "1", reason="Requires local model snapshots"
)
async def test_local_weights():
    settings = Settings(
        _env_file=None,
        ml_timeout_seconds=30,
        ml_toxicity_threshold=0,
        ml_promotion_threshold=0,
    )
    ml = runtime.MLRuntime(settings)
    try:
        await ml.prepare()
        results, failures = await ml.evaluate(context())
        assert not failures and [r.rule_id for r in results] == [2, 3]
        assert all(0 <= r.confidence_score <= 1 for r in results)
    finally:
        ml.close()
