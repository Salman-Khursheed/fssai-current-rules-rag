"""One way to ask an LLM a question, whichever provider answers.

ClaudeCode is for the author's own runs on his own laptop, using his own plan.
Anything shown to other people must use Groq.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import MODEL

_LIMIT = re.compile(r"(usage|rate|session|weekly|hour) limit|hit your .{0,20}limit|limit reached", re.I)


class LLMError(Exception):
    """The LLM did not give a usable answer."""


class LimitReached(Exception):
    """The plan's limit is used up. Run again later to carry on."""


def _claude_exe() -> str:
    found = shutil.which("claude")
    if not found:
        raise LLMError("Claude Code is not installed")
    # claude.cmd can mangle quotes in arguments, so use the program behind it.
    exe = Path(found).parent / "node_modules/@anthropic-ai/claude-code/bin/claude.exe"
    return str(exe) if exe.exists() else found


class ClaudeCode:
    name = "claude-code-medium"

    def __init__(self, model: str = MODEL):
        self.model = model

    def call(self, system: str, prompt: str, schema: dict) -> tuple[dict, dict]:
        args = [
            _claude_exe(), "-p", "--model", self.model, "--effort", "medium", "--system-prompt", system,
            "--safe-mode", "--strict-mcp-config", "--tools", "", "--no-session-persistence",
            "--output-format", "json", "--json-schema", json.dumps(schema),
        ]
        # Without these the run uses the plan's sign-in and can never be billed to an API account.
        env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        try:
            done = subprocess.run(args, input=prompt, env=env, cwd=tempfile.gettempdir(), capture_output=True,
                                  text=True, encoding="utf-8", timeout=600)
            reply = json.loads(done.stdout)
        except subprocess.TimeoutExpired as error:
            raise LLMError("no answer within 10 minutes") from error
        except json.JSONDecodeError as error:
            message = f"{done.stdout} {done.stderr}".strip()[:500]
            raise (LimitReached if _LIMIT.search(message) else LLMError)(message) from error
        if reply.get("is_error"):
            message = str(reply.get("result"))[:500]
            raise (LimitReached if _LIMIT.search(message) else LLMError)(message)
        if not isinstance(reply.get("structured_output"), dict):
            raise LLMError("the reply had no structured answer")
        models = list(reply.get("modelUsage", {}))
        if models != [self.model]:
            raise LLMError(f"answered by {models}, not {self.model}")
        return reply["structured_output"], {**reply.get("usage", {}), "model": models[0]}


class Groq:
    name = "groq"

    def __init__(self, model: str = "openai/gpt-oss-120b", client=None):
        self.model = model
        self._client = client

    def call(self, system: str, prompt: str, schema: dict) -> tuple[dict, dict]:
        import groq

        client = self._client or groq.Groq()  # reads GROQ_API_KEY
        try:
            reply = client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                response_format={"type": "json_schema",
                                 "json_schema": {"name": "answer", "strict": True, "schema": schema}},
            )
            data = json.loads(reply.choices[0].message.content)
        except groq.RateLimitError as error:
            raise LimitReached(str(error)) from error
        except (groq.GroqError, TypeError, json.JSONDecodeError) as error:
            raise LLMError(str(error)) from error
        usage = reply.usage.model_dump() if reply.usage else {}
        return data, {**usage, "model": reply.model}


def ask(provider, system: str, prompt: str, schema: dict, cache_dir: Path) -> dict:
    """Answer from the saved copy if this exact request was made before."""
    request = json.dumps([provider.name, provider.model, system, schema, prompt], ensure_ascii=False, sort_keys=True)
    path = Path(cache_dir) / f"{hashlib.sha256(request.encode()).hexdigest()}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["data"]
    data, usage = provider.call(system, prompt, schema)
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_suffix(".tmp")
    unfinished.write_text(json.dumps({"data": data, "usage": usage}, ensure_ascii=False), encoding="utf-8")
    unfinished.replace(path)
    return data
