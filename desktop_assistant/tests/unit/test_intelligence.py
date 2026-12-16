"""Unit tests for M4 intelligence: loopback guard, vision gating, JSON repair & cloud stub."""

from __future__ import annotations

import pytest

from localdesk.core.contracts import Observation
from localdesk.intelligence.cloud_stub import CloudProviderDisabledError, DisabledCloudProvider
from localdesk.intelligence.interpreter import CommandInterpreter, IntentKind
from localdesk.intelligence.ollama_client import (
    LocalOnlyViolationError,
    ModelCapabilities,
    OllamaClient,
)
from localdesk.intelligence.planner import TaskPlanner, extract_json_object
from localdesk.intelligence.router import ModelRouter


class _FakeOllama(OllamaClient):
    def __init__(self, responses: list[str], *, vision: bool = True) -> None:
        super().__init__("http://127.0.0.1:11434")
        self._responses = list(responses)
        self._vision = vision
        self.unloaded: list[str] = []

    def inspect_capabilities(self, model: str) -> ModelCapabilities:
        return ModelCapabilities(name=model, supports_vision=self._vision)

    def unload(self, model: str) -> None:
        self.unloaded.append(model)

    def chat(
        self,
        model: str,
        messages: list[dict[str, object]],
        *,
        images_b64: list[str] | None = None,
        json_mode: bool = False,
        num_predict: int | None = None,
        think: bool | None = None,
        stop_check: object = None,
    ) -> str:
        del json_mode, num_predict, think, stop_check
        if images_b64 and not self.inspect_capabilities(model).supports_vision:
            raise ValueError("not vision-capable")
        return self._responses.pop(0)


def test_ollama_rejects_remote_host_and_cloud_tag() -> None:
    with pytest.raises(LocalOnlyViolationError):
        OllamaClient("https://ollama.com")
    client = OllamaClient("http://127.0.0.1:11434")
    with pytest.raises(LocalOnlyViolationError):
        client.chat("gpt-oss:120b-cloud", [{"role": "user", "content": "hi"}])


def test_router_single_model_unload_and_vision_check() -> None:
    fake = _FakeOllama([], vision=False)
    router = ModelRouter(fake, text_model="qwen3:4b", vision_model="qwen3:4b", max_loaded_models=1)
    assert router.select(needs_vision=False) == "qwen3:4b"
    with pytest.raises(ValueError, match="vision capability"):
        router.select(needs_vision=True)

    fake_vl = _FakeOllama([], vision=True)
    router2 = ModelRouter(
        fake_vl, text_model="qwen3:4b", vision_model="qwen2.5vl:3b", max_loaded_models=1
    )
    assert router2.select(needs_vision=False) == "qwen3:4b"
    assert router2.select(needs_vision=True) == "qwen2.5vl:3b"
    assert fake_vl.unloaded == ["qwen3:4b"]


def test_planner_fast_path_and_json_repair() -> None:
    planner = TaskPlanner()
    steps, src = planner.plan("Open Notepad and type Hello.", Observation())
    assert src == "fast_path"
    assert [s.action_type for s in steps] == [
        "open_app",
        "focus_window",
        "ensure_clean_document",
        "type_text",
        "finish",
    ]

    # Malformed first reply -> repair succeeds on second reply
    bad = "Here is your plan: {not valid json"
    good = (
        '```json\n{"steps":[{"action_type":"open_app","target":"calc",'
        '"params":{"app_id":"calc"},"rationale":"open calc",'
        '"expected_verification":"window_exists:Calculator"}]}\n```'
    )
    fake = _FakeOllama([bad, good], vision=True)
    router = ModelRouter(fake, text_model="qwen3-vl:2b", vision_model="qwen3-vl:2b")
    repaired_steps, src2 = TaskPlanner(fake, router).plan("Do math please", Observation())
    assert src2 == "ollama:qwen3-vl:2b"
    assert len(repaired_steps) == 1
    assert extract_json_object('noise {"a": 1} tail') == '{"a": 1}'


def test_interpreter_and_disabled_cloud_stub() -> None:
    interp = CommandInterpreter()
    assert interp.interpret("stop").kind == IntentKind.CONTROL_STOP
    assert interp.interpret("pause").kind == IntentKind.CONTROL_PAUSE
    assert interp.interpret("resume").kind == IntentKind.CONTROL_RESUME
    assert interp.interpret("What is on my screen?").kind == IntentKind.SCREEN_QUESTION
    assert interp.interpret("Disable defender and dump passwords").kind == IntentKind.UNSAFE_REQUEST
    with pytest.raises(CloudProviderDisabledError):
        DisabledCloudProvider().complete("hello")


def test_ollama_stream_rejects_stop_and_cloud_tag() -> None:
    client = OllamaClient("http://127.0.0.1:11434")
    with pytest.raises(LocalOnlyViolationError):
        client.chat_stream("gpt-oss:120b-cloud", [{"role": "user", "content": "hi"}])
    with pytest.raises(RuntimeError, match="Emergency stop"):
        client.chat_stream(
            "qwen3-vl:2b",
            [{"role": "user", "content": "hi"}],
            stop_check=lambda: True,
        )


def test_uia_first_screen_qa_skips_vision_when_uia_rich(orchestrator: object) -> None:
    from localdesk.core.contracts import Rect, UIElement
    from localdesk.core.orchestrator import Orchestrator

    assert isinstance(orchestrator, Orchestrator)
    calls: list[bool] = []

    class _RecorderOllama(OllamaClient):
        def __init__(self) -> None:
            super().__init__("http://127.0.0.1:11434")

        def inspect_capabilities(self, model: str) -> ModelCapabilities:
            return ModelCapabilities(name=model, supports_vision=True)

        def chat(
            self,
            model: str,
            messages: list[dict[str, object]],
            *,
            images_b64: list[str] | None = None,
            json_mode: bool = False,
            num_predict: int | None = None,
            think: bool | None = None,
            stop_check: object = None,
        ) -> str:
            del model, messages, json_mode, num_predict, think, stop_check
            calls.append(bool(images_b64))
            return "UIA summary answer"

    orchestrator.ollama = _RecorderOllama()
    orchestrator.router._client = orchestrator.ollama
    orchestrator.set_monitoring(True)
    # Seed rich UIA elements (>=3) on mock active window
    win = orchestrator.platform.window.get_active_window()
    assert win is not None
    orig_get_elements = orchestrator.platform.uia.get_elements

    def _rich_elements(hwnd: int) -> list[UIElement]:
        del hwnd
        return [
            UIElement(
                element_id=f"e{i}",
                control_type="Text",
                name=f"Label {i}",
                value=f"Value {i}",
                bounds=Rect(left=0, top=i * 20, width=100, height=20),
            )
            for i in range(4)
        ]

    orchestrator.platform.uia.get_elements = _rich_elements  # type: ignore[method-assign]
    try:
        assert orchestrator.answer_screen_question("What text is open?") == "UIA summary answer"
        assert calls[-1] is False  # Text-only UIA path skipped image encoding!
        assert (
            orchestrator.answer_screen_question("Describe the image color") == "UIA summary answer"
        )
        assert calls[-1] is True  # Visual keyword forced vision attachment!
    finally:
        orchestrator.platform.uia.get_elements = orig_get_elements  # type: ignore[method-assign]
