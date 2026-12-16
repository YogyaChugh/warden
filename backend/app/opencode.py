"""Free models through the user's own OpenCode login, for models that only OpenCode may call.

Starts a private OpenCode server, uses an agent that has no tools, and deletes each session
afterwards. It never sees the login itself. A reply that cost anything stops everything.
"""
import asyncio
import atexit
import os
import secrets
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import settings
from app.llm import ModelLimit, ModelRefused, Raw

FOLDER = Path(__file__).resolve().parents[2] / "opencode"


class Server:
    def __init__(self) -> None:
        self.client: httpx.AsyncClient | None = None
        self.process: subprocess.Popen[bytes] | None = None
        self._lock = asyncio.Lock()

    async def get(self) -> httpx.AsyncClient:
        async with self._lock:
            if self.client is None or (self.process and self.process.poll() is not None):
                await self._start()
        assert self.client
        return self.client

    async def _start(self) -> None:
        binary = shutil.which(settings().opencode_bin)
        if not binary:
            raise ModelRefused("OpenCode is not installed, or OPENCODE_BIN does not point at it")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        password = secrets.token_urlsafe(24)
        self.process = subprocess.Popen(
            [binary, "serve", "--hostname", "127.0.0.1", "--port", str(port)], cwd=FOLDER, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=os.environ | {"OPENCODE_SERVER_PASSWORD": password,
                              "PATH": f"{Path(binary).resolve().parent}:{Path(binary).parent}:{os.environ['PATH']}"})
        atexit.register(self.process.terminate)
        self.client = httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", auth=("opencode", password), timeout=settings().opencode_timeout)
        for _ in range(120):
            try:
                if (await self.client.get("/api/info")).status_code == 200:
                    return
            except httpx.TransportError:
                pass
            await asyncio.sleep(0.5)
        raise RuntimeError("the private OpenCode server did not start")


server = Server()


class OpenCode:
    def __init__(self, model: str) -> None:
        self.model = {"providerID": "opencode-go", "id": model.split(":", 1)[1]}

    async def complete(self, system: str, messages: list[dict[str, str]], schema: type[BaseModel]) -> Raw:
        text = "\n\n".join([system, *(m["content"] for m in messages)])
        for attempt in range(4):
            reply = await self._once(text)
            if not (err := reply.get("error")):
                break
            why = f"{err.get('type', '')} {err.get('message', err)}"[:300]
            if any(w in why.lower() for w in ("usagelimit", "usage limit", "usage_limit", "quota", "daily")):
                raise ModelLimit(why)
            if err.get("status") in (400, 401, 402, 403) or attempt == 3:
                raise ModelRefused(why)
            await asyncio.sleep(5 * 2**attempt)
        if reply.get("cost"):
            raise ModelRefused(f"{self.model['id']} was billed ${reply['cost']}; expected a free model")
        t = reply["tokens"]
        cached = t["cache"]["read"]
        return Raw("".join(p["text"] for p in reply["content"] if p["type"] == "text"),
                   t["input"] + cached + t["cache"]["write"], t["output"] + t.get("reasoning", 0), cached, t["cache"]["write"])

    async def _once(self, text: str) -> dict[str, Any]:
        c = await server.get()
        made = await c.post("/api/session", json={"title": "warden", "agent": "warden", "model": self.model,
                                                  "location": {"directory": str(FOLDER)}})
        made.raise_for_status()
        sid = made.json()["data"]["id"]
        try:
            (await c.post(f"/api/session/{sid}/prompt", json={"text": text})).raise_for_status()
            (await c.post(f"/api/experimental/session/{sid}/wait")).raise_for_status()
            found = (await c.get(f"/api/session/{sid}/message")).json()["data"]
            for m in found:
                if m["type"] == "assistant":
                    return m
            return {"error": next((m.get("error") for m in found if m.get("error")), {"message": f"no reply: {str(found)[:200]}"})}
        except httpx.TimeoutException:
            await c.post(f"/api/session/{sid}/interrupt")
            return {"error": {"message": "timed out"}}
        finally:
            await c.delete(f"/api/session/{sid}")
