import ipaddress
import re
from urllib.parse import urlsplit

import idna
from tldextract import TLDExtract

from app.modules.detection.contract import DetectionContext, DetectionResult

_LABEL = r"[^\W_](?:[^\W_]|-)*"
_HOST = rf"(?:{_LABEL}(?:[.。．｡]{_LABEL})+|\[[0-9a-f:.]+\])"
_URL = re.compile(
    rf"(?<![\w.@/\\-])(?:https?://[^\s<>\"']+|{_HOST}(?::\d+)?(?:[/?#][^\s<>\"']*)?)",
    re.IGNORECASE,
)
_BARE_SUFFIX = re.compile(r"(?:[a-z]{2,}|xn--[a-z0-9-]+)$")
_LABEL_VALID = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_PUBLIC_SUFFIX = TLDExtract(cache_dir=None, suffix_list_urls=())


def normalize_domain(value: str) -> str:
    value = value.strip().rstrip(".").lower()
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        pass
    try:
        value = idna.encode(value, uts46=True).decode("ascii").rstrip(".")
    except idna.IDNAError:
        return ""
    labels = value.split(".")
    if (
        len(value) > 253
        or len(labels) < 2
        or not all(map(_LABEL_VALID.fullmatch, labels))
    ):
        return ""
    if not _BARE_SUFFIX.fullmatch(labels[-1]):
        return ""
    return value


def normalize_url(value: str) -> str:
    value = value.strip()
    if (
        not value
        or any(char.isspace() or ord(char) < 32 for char in value)
        or "\\" in value
    ):
        return ""
    if "://" not in value:
        value = "https://" + value
    try:
        parsed = urlsplit(value)
        port = parsed.port
        host = normalize_domain(parsed.hostname or "")
    except ValueError:
        return ""
    if parsed.scheme not in {"http", "https"} or not host:
        return ""
    if parsed.username is not None or parsed.password is not None:
        return ""
    authority = f"[{host}]" if ":" in host else host
    if port is not None and port != (443 if parsed.scheme == "https" else 80):
        authority += f":{port}"
    # A slash can identify a different resource. Preserve it, the query and the fragment.
    return parsed._replace(netloc=authority, path=parsed.path or "/").geturl()


def extract_urls(message: str) -> list[str]:
    urls = []
    for match in _URL.finditer(message):
        candidate = match.group().rstrip(".,;!?")
        for opening, closing in (("(", ")"), ("[", "]"), ("{", "}")):
            while candidate.endswith(closing) and candidate.count(
                closing
            ) > candidate.count(opening):
                candidate = candidate[:-1]
        if match.end() < len(message) and message[match.end()] in "@_-":
            continue
        normalized = normalize_url(candidate)
        explicit = candidate.lower().startswith(("http://", "https://", "www."))
        if normalized:
            if not explicit:
                host = urlsplit(normalized).hostname or ""
                host_parts = _PUBLIC_SUFFIX(host)
                ip_literal = ":" in host or host[-1:].isdigit()
                if not ip_literal and not (host_parts.domain and host_parts.suffix):
                    continue
            urls.append(candidate)
        elif candidate.lower().startswith(("http://", "https://")):
            # A deceptive userinfo URL remains a link, but can never match the allowlist.
            try:
                parsed = urlsplit(candidate)
                if parsed.username is not None and normalize_domain(
                    parsed.hostname or ""
                ):
                    urls.append(candidate)
            except ValueError:
                pass
    return list(dict.fromkeys(urls))


def is_allowed(
    raw_url: str, allowed_domains: tuple[str, ...], allowed_urls: tuple[str, ...]
) -> bool:
    url = normalize_url(raw_url)
    if not url:
        return False
    host = urlsplit(url).hostname
    return host in {normalize_domain(value) for value in allowed_domains} or url in {
        normalize_url(value) for value in allowed_urls
    }


class UnauthorizedLinkDetector:
    async def detect(self, context: DetectionContext) -> DetectionResult:
        unauthorized = [
            url
            for url in extract_urls(context.message_content)
            if not is_allowed(url, context.allowed_domains, context.allowed_urls)
        ]
        return DetectionResult(
            rule_id=1,
            detected=bool(unauthorized),
            evidence={"urls": unauthorized},
            detected_by="DETERMINISTIC",
        )
