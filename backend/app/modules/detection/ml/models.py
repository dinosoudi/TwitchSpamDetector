"""Pinned, local-only classifiers. Importing the API does not import PyTorch."""

from dataclasses import dataclass
from math import isfinite
from typing import Any, Literal

Device = Literal["auto", "cpu", "cuda"]
Profile = Literal["deterministic", "stub_ml", "real_ml"]
Variant = Literal["original", "specific"]
INVITATIONS = {
    "original": "invites viewers to visit, follow or subscribe to another channel",
    "specific": "directly asks the audience to go watch, follow or subscribe to a different stream or channel",
}
NEGATIVE = "is a chat message without an invitation to another channel"
TEMPLATE = "This message {}."


@dataclass(frozen=True)
class Model:
    rule_id: int
    name: str
    revision: str
    task: Literal["text-classification", "zero-shot-classification"]
    labels: tuple[str, str]


TOXICITY = Model(
    2,
    "textdetox/xlmr-large-toxicity-classifier-v2",
    "38ab1b77bd3ff7779777cfa5cda203d9912b14b9",
    "text-classification",
    ("neutral", "toxic"),
)
PROMOTION = Model(
    3,
    "Horizon-Labs/multilingual-zeroshot-base",
    "8582927c912ea4256368afe4b4762e402d1ca53d",
    "zero-shot-classification",
    ("not_entailment", "entailment"),
)
MODELS = (TOXICITY, PROMOTION)


def validate_labels(model: Model, config: Any) -> None:
    expected = dict(enumerate(model.labels))
    if config.id2label != expected or config.label2id != {
        v: k for k, v in expected.items()
    }:
        raise ValueError(f"Unexpected label mapping for {model.name}")


def positive_score(model: Model, result: Any, variant: Variant = "original") -> float:
    if model == TOXICITY:
        scores = {entry["label"]: entry["score"] for entry in result}
        positive = "toxic"
    else:
        scores = dict(zip(result["labels"], result["scores"], strict=True))
        positive = INVITATIONS[variant]
    score = float(scores[positive])
    if not isfinite(score) or not 0 <= score <= 1:
        raise ValueError("Invalid classifier score")
    return score


def load_classifier(model: Model, device: Device):
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline

    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable")
    directory = snapshot_download(
        model.name, revision=model.revision, local_files_only=True
    )
    tokenizer = AutoTokenizer.from_pretrained(
        directory, local_files_only=True, trust_remote_code=False
    )
    network = AutoModelForSequenceClassification.from_pretrained(
        directory,
        local_files_only=True,
        trust_remote_code=False,
        use_safetensors=True,
    )
    validate_labels(model, network.config)
    network.eval()
    return pipeline(
        model.task,
        model=network,
        tokenizer=tokenizer,
        device=device,
        trust_remote_code=False,
    )


def score_batch(
    classifier, model: Model, texts: list[str], variant: Variant = "original"
) -> list[float]:
    import torch

    with torch.inference_mode():
        if model == TOXICITY:
            results = classifier(
                texts, top_k=None, truncation=True, max_length=512, batch_size=4
            )
        else:
            results = classifier(
                texts,
                candidate_labels=[INVITATIONS[variant], NEGATIVE],
                hypothesis_template=TEMPLATE,
                multi_label=False,
                batch_size=4,
            )
    if len(results) != len(texts):
        raise ValueError("Classifier returned an incomplete batch")
    return [positive_score(model, result, variant) for result in results]


def download() -> None:
    from huggingface_hub import snapshot_download

    for model in MODELS:
        snapshot_download(
            model.name,
            revision=model.revision,
            allow_patterns=[
                "config.json",
                "model.safetensors",
                "tokenizer*.json",
                "special_tokens_map.json",
                "sentencepiece.bpe.model",
            ],
        )
        print(f"{model.name}@{model.revision}")


if __name__ == "__main__":
    download()
