"""A stand-in Langfuse server: enough of the public API for the real SDK to talk to, and a record of what it sent."""
import gzip
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

NOW = "2026-01-01T00:00:00.000Z"


class Stub:
    def __init__(self) -> None:
        self.datasets: dict[str, dict[str, Any]] = {}
        self.items: dict[str, dict[str, Any]] = {}
        self.scores: list[dict[str, Any]] = []
        self.spans: list[dict[str, Any]] = []
        self.unknown: list[str] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def reply(self, body: Any, status: int = 200) -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:
                url = urlparse(self.path)
                q = {k: v[0] for k, v in parse_qs(url.query).items()}
                if url.path.startswith("/api/public/v2/datasets/"):
                    name = unquote(url.path.rsplit("/", 1)[1])
                    return self.reply(stub.datasets[name]) if name in stub.datasets else self.reply({"message": "not found"}, 404)
                if url.path == "/api/public/dataset-items":
                    rows = [i for i in stub.items.values() if i["datasetName"] == q.get("datasetName")]
                    page, limit = int(q.get("page", 1)), int(q.get("limit", 50))
                    return self.reply({"data": rows[(page - 1) * limit:page * limit],
                                       "meta": {"page": page, "limit": limit, "totalItems": len(rows), "totalPages": max(1, -(-len(rows) // limit))}})
                if url.path == "/api/public/projects":
                    return self.reply({"data": [{"id": "proj", "name": "test", "metadata": {}, "organization": {"id": "org", "name": "test"}}]})
                stub.unknown.append(f"GET {url.path}")
                self.reply({"message": "not found"}, 404)

            def do_POST(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if self.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                path = urlparse(self.path).path
                if path == "/api/public/otel/v1/traces":
                    stub.take_spans(raw)
                    return self.reply({})
                body = json.loads(raw or b"{}")
                if path == "/api/public/v2/datasets":
                    d = stub.datasets.setdefault(body["name"], {"id": f"ds-{body['name']}", "projectId": "proj", "createdAt": NOW, "updatedAt": NOW})
                    d |= {"name": body["name"], "description": body.get("description"), "metadata": body.get("metadata")}
                    return self.reply(d)
                if path == "/api/public/dataset-items":
                    name = body["datasetName"]
                    item = {"id": body.get("id") or f"item-{len(stub.items)}", "status": "ACTIVE", "input": body.get("input"),
                            "expectedOutput": body.get("expectedOutput"), "metadata": body.get("metadata"),
                            "sourceTraceId": body.get("sourceTraceId"), "sourceObservationId": None, "mediaReferences": [],
                            "datasetId": f"ds-{name}", "datasetName": name, "createdAt": NOW, "updatedAt": NOW}
                    stub.items[item["id"]] = item
                    return self.reply(item)
                if path == "/api/public/scores":
                    stub.scores.extend(body)
                    return self.reply({"message": "Accepted"}, 202)
                if path == "/api/public/ingestion":
                    for e in body["batch"]:
                        if e["type"] == "score-create":
                            stub.scores.append(e["body"])
                    return self.reply({"successes": [{"id": e["id"], "status": 201} for e in body["batch"]], "errors": []}, 207)
                stub.unknown.append(f"POST {path}")
                self.reply({"message": "not found"}, 404)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def take_spans(self, raw: bytes) -> None:
        from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
            ExportTraceServiceRequest,
        )

        req = ExportTraceServiceRequest()
        req.ParseFromString(raw)
        for rs in req.resource_spans:
            for ss in rs.scope_spans:
                for s in ss.spans:
                    self.spans.append({"name": s.name, "trace_id": s.trace_id.hex(),
                                       **{a.key: a.value.string_value or a.value.int_value for a in s.attributes}})

    def close(self) -> None:
        self.server.shutdown()
