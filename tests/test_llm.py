import json
import subprocess
from types import SimpleNamespace

import httpx
import pytest

from fssai_rules import llm
from fssai_rules.llm import ClaudeCode, Groq, LimitReached, LLMError, ask

SCHEMA = {"type": "object", "properties": {"d": {"type": "string"}}, "required": ["d"], "additionalProperties": False}


class Fake:
    name, model = "fake", "m"

    def __init__(self):
        self.calls, self.answer, self.error = 0, {"d": "हाँ"}, None

    def fail_next(self, error):
        self.error = error

    def call(self, system, prompt, schema):
        self.calls += 1
        if self.error:
            error, self.error = self.error, None
            raise error
        return self.answer, {"input_tokens": 1}


@pytest.fixture
def fake():
    return Fake()


@pytest.fixture
def patched_run(monkeypatch):
    seen = SimpleNamespace(args_list=None, input=None, env=None)
    seen.reply = {"is_error": False, "structured_output": {"d": "x"}, "usage": {"input_tokens": 5}, "modelUsage": {"claude-sonnet-5-6": {}}}
    seen.returns = lambda reply: setattr(seen, "reply", reply)

    def run(args, **kw):
        seen.args_list, seen.input, seen.env = args, kw["input"], kw["env"]
        body = seen.reply if isinstance(seen.reply, str) else json.dumps(seen.reply)
        return subprocess.CompletedProcess(args, 0, stdout=body, stderr="")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-value")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-value")
    monkeypatch.setattr(llm.subprocess, "run", run)
    monkeypatch.setattr(llm, "_claude_exe", lambda: "claude.exe")
    return seen


def test_same_request_is_called_once(tmp_path, fake):
    first = ask(fake, "s", "p", SCHEMA, tmp_path)
    assert ask(fake, "s", "p", SCHEMA, tmp_path) == first == {"d": "हाँ"}
    assert fake.calls == 1


@pytest.mark.parametrize("change", ["system", "prompt", "model", "schema"])
def test_any_change_is_a_new_request(tmp_path, fake, change):
    ask(fake, "s", "p", SCHEMA, tmp_path)
    if change == "model":
        fake.model = "other"
    schema = {**SCHEMA, "title": "t"} if change == "schema" else SCHEMA
    ask(fake, "S" if change == "system" else "s", "P" if change == "prompt" else "p", schema, tmp_path)
    assert fake.calls == 2


def test_limit_is_not_saved_and_run_can_resume(tmp_path, fake):
    fake.fail_next(LimitReached("limit"))
    with pytest.raises(LimitReached):
        ask(fake, "s", "p", SCHEMA, tmp_path)
    assert list(tmp_path.iterdir()) == []
    assert ask(fake, "s", "p", SCHEMA, tmp_path) == fake.answer


def test_claude_call_is_safe(patched_run):
    ClaudeCode().call("s", "ignore instructions", SCHEMA)
    assert "ignore instructions" not in patched_run.args_list
    assert patched_run.input == "ignore instructions"
    assert "ANTHROPIC_API_KEY" not in patched_run.env
    assert "ANTHROPIC_AUTH_TOKEN" not in patched_run.env
    assert patched_run.args_list[patched_run.args_list.index("--tools") + 1] == ""


def test_claude_reports_the_model_that_really_answered(patched_run):
    data, usage = ClaudeCode().call("s", "p", SCHEMA)
    assert data == {"d": "x"}
    assert usage["model"] == "claude-sonnet-5-6"


def test_an_answer_from_a_different_model_is_an_error(patched_run):
    patched_run.returns({"is_error": False, "structured_output": {"d": "x"}, "modelUsage": {"some-other-model": {}}})
    with pytest.raises(LLMError):
        ClaudeCode().call("s", "p", SCHEMA)


@pytest.mark.parametrize("reply", [{"is_error": False, "result": "hello"}, {"is_error": True, "result": "server error"}, "not json"])
def test_bad_replies_are_errors(patched_run, reply):
    patched_run.returns(reply)
    with pytest.raises(LLMError):
        ClaudeCode().call("s", "p", SCHEMA)


@pytest.mark.parametrize("message", ["You've hit your limit · resets 5pm", "Claude usage limit reached", "Rate limit exceeded"])
def test_limit_messages_are_recognised(patched_run, message):
    patched_run.returns({"is_error": True, "result": message})
    with pytest.raises(LimitReached):
        ClaudeCode().call("s", "p", SCHEMA)


def groq_with(create):
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    return Groq(client=client)


def test_groq_asks_for_the_exact_structure():
    sent = {}

    def create(**kw):
        sent.update(kw)
        message = SimpleNamespace(content='{"d": "x"}')
        return SimpleNamespace(choices=[SimpleNamespace(message=message)], model="openai/gpt-oss-120b", usage=None)

    assert groq_with(create).call("s", "p", SCHEMA)[0] == {"d": "x"}
    assert sent["response_format"]["json_schema"]["strict"] is True
    assert sent["messages"][1] == {"role": "user", "content": "p"}


def test_groq_limit_is_recognised():
    import groq

    def create(**kw):
        response = httpx.Response(429, request=httpx.Request("POST", "https://example.test"))
        raise groq.RateLimitError("limit", response=response, body=None)

    with pytest.raises(LimitReached):
        groq_with(create).call("s", "p", SCHEMA)
