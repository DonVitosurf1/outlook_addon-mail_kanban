"""Loopback-only local model transport for the WebView commands."""

from __future__ import annotations

import http.client
import json
import math
import re
import socket
from threading import Event, Lock, Timer
from time import monotonic
from urllib.parse import urlsplit


_CONNECT_TIMEOUT = 3
_GET_TIMEOUT = 5
_POST_TIMEOUT = 120
_PAYLOAD_LIMIT = 8_000_000
_MODEL_MISSING = "Ollama: Modell nicht installiert."
_UNVERIFIED_MODEL = "Bitte ein lokal installiertes Modell wählen."
_UNKNOWN_BACKEND = "Der lokale Server meldet weder ein llama.cpp-GGUF- noch ein lokales LM-Studio-Modell."
# Wie lange ein Lokalitätsnachweis für dieselbe Adresse und dasselbe Modell gilt (wie VERIFIED_FOR in Rust).
_VERIFIED_FOR = 120
_VERIFIED: dict[tuple[str, str], tuple[float, str, dict | None, dict, list]] = {}
_VERIFIED_LOCK = Lock()


def forget_verified() -> None:
    """Gemerkte Lokalitätsnachweise verwerfen (Tests)."""
    with _VERIFIED_LOCK:
        _VERIFIED.clear()


class LocalModelError(ValueError):
    """An error suitable for displaying in the board."""


class _ServerError(LocalModelError):
    def __init__(self, status, message=None):
        self.status = status
        super().__init__(message or f"Der lokale Modellserver meldet HTTP {status}. Modell und Dienst prüfen.")


def _loopback(raw):
    raw = raw.strip()
    if any(ord(char) <= 32 or ord(char) == 127 for char in raw):
        raise LocalModelError("Ungültige Adresse des lokalen Modellservers.")
    try:
        address = urlsplit(raw)
        port = address.port
    except ValueError:
        raise LocalModelError("Ungültige Adresse des lokalen Modellservers.") from None
    if not address.netloc:
        raise LocalModelError("Ungültige Adresse des lokalen Modellservers.")
    if (address.scheme != "http" or address.path not in ("", "/")
            or "?" in raw or "#" in raw or "@" in address.netloc):
        raise LocalModelError("Bitte eine lokale HTTP-Adresse ohne Pfad oder Anmeldedaten angeben.")
    if not re.fullmatch(r"(localhost|127\.0\.0\.1|\[::1\])(?::[0-9]*)?", address.netloc, re.IGNORECASE):
        raise LocalModelError("Nur localhost, 127.0.0.1 und [::1] sind erlaubt.")
    host = "::1" if address.hostname == "::1" else "127.0.0.1"
    port = http.client.HTTP_PORT if port is None else port
    authority = f"[{host}]" if ":" in host else host
    if port != http.client.HTTP_PORT:
        authority += f":{port}"
    return host, port, f"http://{authority}/"


def _number(raw):
    if type(raw) not in (int, float):
        return None
    try:
        number = float(raw)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _finite_float(raw):
    number = float(raw)
    if not math.isfinite(number):
        raise ValueError("Invalid JSON number")
    return number


def decode_json(raw):
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return json.loads(raw, parse_float=_finite_float, parse_constant=_finite_float)


def object_fields(value):
    return value if isinstance(value, dict) else {}


def _rows(value, field, error):
    rows = object_fields(value).get(field)
    if not isinstance(rows, list):
        raise LocalModelError(error)
    return [object_fields(row) for row in rows]


def _cloud_name(name):
    return name.strip().lower().endswith((":cloud", "-cloud"))


def _names(rows, key):
    return [
        name for row in rows
        if isinstance(name := row.get(key), str) and not _cloud_name(name)
    ]


def _positive(raw):
    number = _number(raw)
    return number if number is not None and number > 0 else None


def _uint(raw):
    return raw if type(raw) is int and 0 <= raw < 2**64 else None


def _embedding_index(row):
    index = _uint(row.get("index"))
    return index if index is not None else 2**64


def _text(raw):
    return (raw.strip()[:40] or None) if isinstance(raw, str) else None


def _parameter_size(raw):
    if not isinstance(raw, str):
        return None
    raw = raw.strip()
    scale = {"B": 1e9, "M": 1e6, "K": 1e3}.get(raw[-1:].upper())
    if scale is None:
        return None
    try:
        result = float(raw[:-1]) * scale
    except ValueError:
        return None
    return result if math.isfinite(result) and result > 0 else None


def _gguf_quantization(path):
    parts = re.split(r"[/\\]", path)[-1]
    for part in reversed(re.split(r"[-.]", parts[:-5])):
        part = part.upper()
        if re.match(r"I?Q[0-9]", part) or part in {"F16", "BF16", "F32"}:
            return part[:40]
    return None


def stream_line(line: str, ollama: bool, window, parts: list) -> tuple[bool, bool]:
    """Eine Zeile einer gestreamten Antwort (Ollama: NDJSON, sonst SSE ``data:``). Hängt das neue Stück an
    ``parts`` an und meldet (Text geändert, Antwort fertig). Wie ``stream_line`` in der Desktop-App."""
    line = line.strip()
    if not ollama:
        if not line.startswith("data:"):
            return False, False
        line = line[5:].strip()
    if not line:
        return False, False
    if line == "[DONE]":
        return False, True
    try:
        event = object_fields(decode_json(line))
    except (ValueError, RecursionError):
        raise LocalModelError("Der lokale Modellserver hat ungültiges JSON geliefert.") from None
    error = event.get("error")
    if isinstance(error, str):
        raise LocalModelError("Der lokale Modellserver meldet: " + error[:200])
    if ollama:
        piece = object_fields(event.get("message")).get("content")
        done = event.get("done") is True
    else:
        choices = event.get("choices")
        choice = object_fields(choices[0]) if isinstance(choices, list) and choices else {}
        piece = object_fields(choice.get("delta")).get("content")
        done = isinstance(choice.get("finish_reason"), str)
    piece = piece if isinstance(piece, str) else ""
    parts.append(piece)
    used = event.get("prompt_eval_count")
    if done and type(used) is int and type(window) is int and used >= window:
        raise LocalModelError(f"Die Anfrage war für das Kontextfenster des Modells zu lang ({used} von {window} Tokens).")
    return bool(piece), done


_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}


def _hex4(raw: str, start: int):
    digits = raw[start:start + 4]
    return int(digits, 16) if re.fullmatch(r"[0-9a-fA-F]{4}", digits) else None


def partial_answer(raw: str) -> str:
    """Bisher erzeugter Text des Felds ``antwort`` aus unvollständigem JSON wie ``{"antwort":"Guten Ta``."""
    match = re.search(r'"antwort"\s*:\s*"', raw)
    if not match:
        return ""
    text, i, n = [], match.end(), len(raw)
    while i < n:
        c = raw[i]
        if c == '"':
            break
        if c != "\\":
            text.append(c)
            i += 1
            continue
        if i + 1 >= n:
            break
        code = raw[i + 1]
        if code != "u":
            text.append(_ESCAPES.get(code, code))
            i += 2
            continue
        high = _hex4(raw, i + 2)
        if high is None:
            break
        i += 6
        if 0xD800 <= high < 0xDC00:
            low = _hex4(raw, i + 2) if raw[i:i + 2] == "\\u" else None
            if low is None:
                break
            i += 6
            text.append(chr(0x10000 + ((high - 0xD800) << 10) + ((low - 0xDC00) & 0x3FF)))
        else:
            text.append(chr(high))
    return "".join(text)


class LocalModel:
    """One command's endpoint and proof of the selected model's local weights."""

    def __init__(self, url: str, *, shared: bool = False):
        self._host, self._port, self.url = _loopback(url)
        self._backend = "ollama"
        self._verified = None
        self._properties = {}
        self._models = []
        # Ein erfolgreicher Nachweis gilt zwei Minuten für alle Befehle des Prozesses (wie with_shared_verification).
        self._shared = shared

    def _request(self, path, body=None, on_line=None):
        """JSON-Anfrage. Mit ``on_line`` wird die Antwort zeilenweise gestreamt (NDJSON oder SSE) und nichts zurückgegeben."""
        data = None
        if body is not None:
            try:
                data = json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
            except (ValueError, RecursionError):
                raise LocalModelError("Ungültige Anfrage an den lokalen Modellserver.") from None
            if len(data) > _PAYLOAD_LIMIT:
                raise LocalModelError("Anfrage an den lokalen Modellserver ist zu groß.")
        timeout = _GET_TIMEOUT if body is None else _POST_TIMEOUT
        connection = http.client.HTTPConnection(self._host, self._port, timeout=min(_CONNECT_TIMEOUT, timeout))
        timed_out = Event()
        timer = None
        deadline = monotonic() + timeout
        try:
            connection.connect()
            sock = connection.sock
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError
            sock.settimeout(remaining)

            # The socket timeout alone allows a server to extend a response indefinitely
            # by sending bytes just before each read times out.
            def end_request():
                timed_out.set()
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            timer = Timer(remaining, end_request)
            timer.daemon = True
            timer.start()
            headers = {"Content-Type": "application/json", "Connection": "close"}
            connection.request("GET" if body is None else "POST", path, body=data, headers=headers)
            with connection.getresponse() as response:
                if response.status == 404 and path == "/api/show":
                    try:
                        error = object_fields(decode_json(response.read(64_000))).get("error")
                    except (ValueError, RecursionError):
                        error = None
                    if isinstance(error, str) and "not found" in error:
                        raise _ServerError(404, _MODEL_MISSING)
                if not 200 <= response.status < 300:
                    raise _ServerError(response.status)
                if response.length is not None and response.length > _PAYLOAD_LIMIT:
                    raise LocalModelError("Antwort des lokalen Modellservers ist zu groß.")
                if on_line is not None:
                    total = 0
                    while line := response.readline(_PAYLOAD_LIMIT + 1):
                        total += len(line)
                        if total > _PAYLOAD_LIMIT:
                            raise LocalModelError("Antwort des lokalen Modellservers ist zu groß.")
                        on_line(line.decode("utf-8", "replace"))
                    result = b""
                else:
                    result = response.read(_PAYLOAD_LIMIT + 1)
                if len(result) > _PAYLOAD_LIMIT:
                    raise LocalModelError("Antwort des lokalen Modellservers ist zu groß.")
                if response.length:
                    raise LocalModelError("Antwort des lokalen Modellservers ist unvollständig.")
        except TimeoutError:
            raise LocalModelError("Der lokale Modellserver hat nicht rechtzeitig geantwortet.") from None
        except http.client.HTTPException:
            raise LocalModelError("Antwort des lokalen Modellservers ist unvollständig.") from None
        except OSError:
            raise LocalModelError("Der lokale Modellserver ist nicht erreichbar. Läuft der Dienst?") from None
        finally:
            if timer is not None:
                timer.cancel()
            connection.close()
            if timed_out.is_set():
                raise LocalModelError("Der lokale Modellserver hat nicht rechtzeitig geantwortet.") from None

        if on_line is not None:
            return None
        try:
            value = decode_json(result)
        except (ValueError, RecursionError):
            raise LocalModelError("Der lokale Modellserver hat ungültiges JSON geliefert.") from None
        error = object_fields(value).get("error")
        if isinstance(error, str) and error.startswith("Unexpected endpoint or method"):
            raise _ServerError(404, "Der lokale Server kennt diesen Endpunkt nicht: HTTP 404.")
        return value

    def models(self):
        try:
            tags = self._request("/api/tags")
        except _ServerError as error:
            if error.status not in (404, 405):
                raise
            return self._local_models()
        return _names(_rows(tags, "models", "Die Modellliste fehlt."), "name")

    def _local_models(self):
        try:
            props = self._request("/props")
        except _ServerError as error:
            if error.status not in (404, 405):
                raise
            return self._lm_studio_models()
        props = object_fields(props)
        path = props.get("model_path")
        if (not isinstance(path, str) or not path.lower().endswith(".gguf") or "://" in path
                or not isinstance(props.get("default_generation_settings"), dict)):
            raise LocalModelError("Der lokale Server meldet kein geladenes llama.cpp-GGUF-Modell.")
        self._properties = props
        self._models = _rows(self._request("/v1/models"), "data", "Modellliste fehlt.")
        self._backend = "llama.cpp"
        return _names(self._models, "id")

    def _lm_studio_models(self):
        try:
            listing = self._request("/api/v0/models")
        except _ServerError as error:
            if error.status in (404, 405):
                raise LocalModelError(_UNKNOWN_BACKEND) from None
            raise
        self._models = [
            row for row in _rows(listing, "data", _UNKNOWN_BACKEND)
            if row.get("compatibility_type") in ("gguf", "mlx")
            and row.get("type") in ("llm", "vlm", "embeddings")
        ]
        models = _names(self._models, "id")
        if not models:
            raise LocalModelError(_UNKNOWN_BACKEND)
        self._backend = "lm_studio"
        return models

    def local_metadata(self, model: str):
        """Verify weights using native metadata before allowing inference."""
        self._verified = None
        self._backend = "ollama"
        if not model.strip() or len(model) > 1024 or _cloud_name(model):
            raise LocalModelError(_UNVERIFIED_MODEL)
        key = (self.url, model)
        if self._shared:
            with _VERIFIED_LOCK:
                known = _VERIFIED.get(key)
            if known is not None and monotonic() - known[0] < _VERIFIED_FOR:
                _, self._backend, metadata, self._properties, self._models = known
                self._verified = (model, self._backend)
                return metadata
        metadata = self._verify_local(model)
        if self._shared:
            with _VERIFIED_LOCK:
                now = monotonic()
                for stale in [k for k, v in _VERIFIED.items() if now - v[0] >= _VERIFIED_FOR]:
                    del _VERIFIED[stale]
                _VERIFIED[key] = (now, self._backend, metadata, self._properties, self._models)
        return metadata

    def _verify_local(self, model: str):
        try:
            metadata = object_fields(self._request("/api/show", {"model": model}))
        except _ServerError as error:
            if str(error) == _MODEL_MISSING:
                raise LocalModelError(f"Modell „{model[:120]}“ ist in Ollama nicht installiert.") from None
            if error.status not in (404, 405):
                raise
            if model not in self._local_models():
                if self._backend == "lm_studio":
                    raise LocalModelError("Modell ist in LM Studio nicht als lokales Modell vorhanden.")
                raise LocalModelError("Modell ist im lokalen llama.cpp nicht geladen.")
            self._verified = (model, self._backend)
            return None
        if (not object_fields(metadata.get("model_info"))
                or any(metadata.get(key) not in (None, "") for key in ("remote_host", "remote_model"))):
            raise LocalModelError("Dieses Modell wird extern ausgeführt. Bitte ein lokales Modell wählen.")
        self._verified = (model, self._backend)
        return metadata

    def _require_verified(self, model):
        if self._verified != (model, self._backend):
            raise LocalModelError(_UNVERIFIED_MODEL)

    def chat(self, payload: dict) -> dict:
        """Send an Ollama ``/api/chat`` payload (see ``web_ai_prompts.chat_request``); llama.cpp and LM Studio get
        the OpenAI form. Returns the answer object with ``message`` and, from Ollama, ``prompt_eval_count``."""
        self._require_verified(payload["model"])
        if self._backend == "ollama":
            return object_fields(self._request("/api/chat", payload))
        result = object_fields(self._request("/v1/chat/completions", self._openai_chat(payload)))
        choices = result.get("choices")
        return {"message": object_fields(choices[0]).get("message") if isinstance(choices, list) and choices else None}

    def chat_stream(self, payload: dict, on_raw) -> str:
        """Wie ``chat``, aber mit ``stream: true``. ``on_raw`` bekommt nach jedem Stück den bisherigen Rohtext;
        zurück kommt der vollständige Rohtext der Antwort."""
        self._require_verified(payload["model"])
        payload = {**payload, "stream": True}
        ollama = self._backend == "ollama"
        window = object_fields(payload.get("options")).get("num_ctx")
        parts: list[str] = []
        finished = False

        def handle(line):
            nonlocal finished
            changed, done = stream_line(line, ollama, window, parts)
            if changed:
                on_raw("".join(parts))
            finished |= done

        if ollama:
            self._request("/api/chat", payload, handle)
        else:
            self._request("/v1/chat/completions", self._openai_chat(payload), handle)
        if not finished:
            raise LocalModelError("Antwort des lokalen Modellservers ist unvollständig.")
        return "".join(parts)

    def _openai_chat(self, payload: dict) -> dict:
        """Ollama-Chatanfrage in OpenAI-Form für llama.cpp und LM Studio."""
        schema = payload.get("format")
        response_format = {"type": "json_object"}
        if isinstance(schema, dict) or self._backend == "lm_studio":
            response_format = {"type": "json_schema", "json_schema": {
                "name": "mailboard",
                "schema": schema if isinstance(schema, dict) else {"type": "object"},
            }}
        options = object_fields(payload.get("options"))
        body = {"model": payload["model"], "temperature": options.get("temperature", 0),
                "stream": payload.get("stream") is True,
                "messages": payload["messages"], "response_format": response_format}
        if options.get("num_predict") is not None:
            body["max_tokens"] = options["num_predict"]
        return body

    def embed(self, model: str, texts: list[str]):
        self._require_verified(model)
        payload = {"model": model, "input": texts}
        if self._backend == "ollama":
            return object_fields(self._request("/api/embed", payload)).get("embeddings")
        rows = _rows(self._request("/v1/embeddings", payload), "data", "Ungültige Embeddings.")
        rows.sort(key=_embedding_index)
        return [row.get("embedding") for row in rows]

    def model_info(self, model):
        show = self.local_metadata(model)
        if show is not None:
            result = self._ollama_info(model, show)
        else:
            entry = next((row for row in self._models if row.get("id") == model), {})
            if self._backend == "llama.cpp":
                meta = object_fields(entry.get("meta"))
                result = {
                    "parameters": _positive(meta.get("n_params")), "context": _uint(meta.get("n_ctx_train")) or None,
                    "loaded": True, "loaded_context": _uint(self._properties["default_generation_settings"].get("n_ctx")),
                    "quantization": _gguf_quantization(self._properties["model_path"]),
                }
            else:
                state = entry.get("state")
                result = {
                    "quantization": _text(entry.get("quantization")), "context": _uint(entry.get("max_context_length")),
                    "loaded_context": _uint(entry.get("loaded_context_length")) or None,
                    "loaded": state == "loaded" if isinstance(state, str) else None,
                }
        return {key: value for key, value in result.items() if value is not None}

    def _ollama_info(self, model, show):
        meta = show["model_info"]
        details = object_fields(show.get("details"))
        context = next((meta[key] for key in sorted(meta) if key.endswith(".context_length")), None)
        result = {
            "parameters": _positive(meta.get("general.parameter_count")) or _parameter_size(details.get("parameter_size")),
            "quantization": _text(details.get("quantization_level")),
            "context": _uint(context),
        }
        try:
            rows = object_fields(self._request("/api/ps")).get("models")
        except LocalModelError:
            return result
        if not isinstance(rows, list):
            return result
        base = model.removesuffix(":latest")
        row = next((entry for entry in map(object_fields, rows) if any(
            isinstance(name, str) and name.removesuffix(":latest") == base
            for name in (entry.get("name"), entry.get("model"))
        )), None)
        result["loaded"] = row is not None
        if row is not None:
            result["loaded_context"] = _uint(row.get("context_length")) or None
            size = _positive(row.get("size"))
            if size is not None:
                result["gpu"] = min(1, max(0, (_number(row.get("size_vram")) or 0) / size))
        return result
