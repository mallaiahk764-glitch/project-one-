"""Central Orchestrator wiring Vision, Security, Control, AI, Voice, Tasks, Memory & DB."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from PIL import Image

from localdesk.control.executor import ActionExecutor
from localdesk.control.takeover import DoubleEscDetector, TakeoverGuard
from localdesk.core.config import AppConfig, OllamaSettings, ensure_data_dirs
from localdesk.core.contracts import AppStateSnapshot, HealthSnapshot, ProposedAction, TaskStatus
from localdesk.core.events import EventBus
from localdesk.core.health import collect_health
from localdesk.core.state import AppState
from localdesk.intelligence.cloud_provider import OpenAICompatibleCloudProvider
from localdesk.intelligence.interpreter import CommandInterpreter, IntentKind
from localdesk.intelligence.ollama_client import OllamaClient
from localdesk.intelligence.planner import TaskPlanner
from localdesk.intelligence.prompts import QA_SYSTEM_PROMPT
from localdesk.intelligence.router import ModelRouter
from localdesk.memory.checkpoint import RecoveryCheckpointer
from localdesk.memory.history import HistoryService
from localdesk.memory.preferences import PreferenceStore
from localdesk.memory.working import WorkingMemory
from localdesk.platform.factory import build_platform
from localdesk.platform.interfaces import PlatformBundle
from localdesk.security.approvals import ApprovalManager, ApprovalRequest
from localdesk.security.audit import AuditLogger
from localdesk.security.emergency import EmergencyStop
from localdesk.security.policy import PermissionPolicy
from localdesk.security.privacy import PrivacyGuard
from localdesk.storage.database import Database
from localdesk.storage.repositories import (
    AuditRepo,
    MessageRepo,
    PreferenceRepo,
    SettingsRepo,
    TaskRepo,
)
from localdesk.tasks.engine import ApprovalCallback, TaskEngine, TaskReport
from localdesk.vision.manager import ObservationBundle, ObservationManager
from localdesk.vision.ocr import OCRPort, RapidOCREngine, WindowsMediaOCREngine
from localdesk.vision.redactor import FrameRedactor
from localdesk.vision.vlm import encode_frame_for_vlm, format_untrusted_observation
from localdesk.voice.audio_io import MicrophoneRecorder, sounddevice_status
from localdesk.voice.commands import VoiceControlCommand
from localdesk.voice.controller import VoiceController
from localdesk.voice.stt import (
    FasterWhisperSTT,
    OnnxAsrSTT,
    STTPort,
    WindowsSapiSTT,
    pcm_stats,
)
from localdesk.voice.tts import EspeakNGFallbackTTS, KokoroTTS, TTSPort, WindowsSapiTTS
from localdesk.voice.vad import EnergyVAD

log = logging.getLogger(__name__)


class Orchestrator:
    """Owns all LocalDesk subsystem lifecycles and provides a clean facade to the UI."""

    def __init__(
        self,
        config: AppConfig,
        *,
        ocr_engine: OCRPort | None = None,
        stt_engine: STTPort | None = None,
        tts_engine: TTSPort | None = None,
        mic_recorder: MicrophoneRecorder | None = None,
        ollama_client: OllamaClient | None = None,
        approval_callback: ApprovalCallback | None = None,
    ) -> None:
        self.config = config
        self.dirs = ensure_data_dirs(config.data_dir)
        self.event_bus = EventBus()
        self.state = AppState(
            self.event_bus,
            monitoring_enabled=config.app.monitoring_on_startup,
        )
        self.db = Database(self.dirs["data"] / "localdesk.db")
        self.settings_repo = SettingsRepo(self.db)
        self.task_repo = TaskRepo(self.db)
        self.audit_repo = AuditRepo(self.db)
        self.message_repo = MessageRepo(self.db)
        self.preference_repo = PreferenceRepo(self.db)

        self.audit = AuditLogger(self.audit_repo)
        self.history = HistoryService(self.db, self.task_repo, self.message_repo)
        self.preferences = PreferenceStore(self.preference_repo)
        self.working_memory = WorkingMemory()
        self.checkpointer = RecoveryCheckpointer(self.db)

        self.platform: PlatformBundle = build_platform(config.app.platform_mode)

        # Security
        self.policy = PermissionPolicy.load_default(
            user_override_path=config.data_dir / "permissions.toml"
        )
        self.privacy = PrivacyGuard(
            window_title_substrings=self.policy.blocked_window_substrings,
            block_private_browser_windows=self.policy.block_private_browser_windows,
            mask_password_fields=config.privacy.mask_password_fields,
            save_screenshots=config.privacy.save_screenshots,
            retention_days=config.privacy.retention_days,
        )
        self.approvals = ApprovalManager(
            self.db, default_ttl_seconds=self.policy.approval_ttl_seconds
        )
        self.stop_controller = EmergencyStop(self.state, self.event_bus)
        self.stop_controller.register_abort_callback(self.platform.input.release_all_modifiers)
        self.stop_controller.register_abort_callback(self.platform.audio.stop_playback)

        # Vision (auto-fallback to built-in Windows.Media.Ocr when RapidOCR unavailable)
        if ocr_engine is not None:
            chosen_ocr: OCRPort = ocr_engine
        else:
            rapid = RapidOCREngine()
            rapid_ok, _rapid_detail = rapid.is_available()
            if rapid_ok:
                chosen_ocr = rapid
            else:
                win_ocr = WindowsMediaOCREngine()
                win_ok, win_detail = win_ocr.is_available()
                if win_ok:
                    log.info("Using built-in Windows.Media.Ocr (%s)", win_detail)
                    chosen_ocr = win_ocr
                else:
                    chosen_ocr = rapid
        self.ocr: OCRPort = chosen_ocr
        self.redactor = FrameRedactor(self.privacy)
        self.observer = ObservationManager(self.platform, self.state, self.redactor, self.ocr)

        # Intelligence (local Ollama default + optional OFF-by-default BYO cloud brain)
        self.ollama = ollama_client or OllamaClient(
            base_url=config.ollama.base_url,
            timeout_seconds=config.ollama.timeout_seconds,
            num_ctx=config.ollama.num_ctx,
            keep_alive=config.ollama.keep_alive,
            allow_cloud_models=config.ollama.allow_cloud_models,
        )
        self.cloud_provider = OpenAICompatibleCloudProvider(
            enabled=config.cloud.enabled,
            base_url=config.cloud.base_url,
            model=config.cloud.model,
            timeout_seconds=config.cloud.timeout_seconds,
        )
        self.router = ModelRouter(
            self.ollama,
            text_model=config.ollama.active_model,
            vision_model=config.ollama.vision_model,
            max_loaded_models=config.ollama.max_loaded_models,
        )
        self.interpreter = CommandInterpreter()
        self.planner = TaskPlanner(self.ollama, self.router)

        # Skydive-style human takeover yield & Double-Esc stop detector
        self.double_esc = DoubleEscDetector()
        self.takeover = TakeoverGuard(on_yield=self._on_human_takeover)
        self.stop_controller.register_abort_callback(self.takeover.end_task)

        # Control & Task Engine
        self.executor = ActionExecutor(
            self.platform,
            self.state,
            self.approvals,
            self.stop_controller,
            on_highlight=self._emit_highlight,
            on_agent_move=self.takeover.note_agent_move,
        )
        self._approval_cb = approval_callback
        self.task_engine = TaskEngine(
            db=self.db,
            task_repo=self.task_repo,
            state=self.state,
            event_bus=self.event_bus,
            platform=self.platform,
            observer=self.observer,
            policy=self.policy,
            approvals=self.approvals,
            emergency_stop=self.stop_controller,
            executor=self.executor,
            planner=self.planner,
            audit=self.audit,
            memory=self.working_memory,
            checkpointer=self.checkpointer,
            interpreter=self.interpreter,
            approval_callback=self._dispatch_approval,
            max_steps=config.memory_budget.max_task_steps,
        )

        # Voice (push-to-talk only; prefer offline onnx-asr -> faster-whisper -> Windows SAPI)
        if stt_engine is not None:
            chosen_stt: STTPort = stt_engine
        else:
            onnx_stt = OnnxAsrSTT("whisper-base", quantization="int8")
            onnx_ok, onnx_detail = onnx_stt.is_available()
            if onnx_ok:
                log.info("Using offline ONNX ASR STT: %s", onnx_detail)
                chosen_stt = onnx_stt
            else:
                whisper = FasterWhisperSTT(config.voice.stt_model)
                whisper_ok, whisper_detail = whisper.is_available()
                if whisper_ok:
                    chosen_stt = whisper
                else:
                    sapi = WindowsSapiSTT()
                    sapi_ok, sapi_detail = sapi.is_available()
                    if sapi_ok:
                        log.info(
                            "Using Windows Speech STT fallback (onnx-asr: %s; whisper: %s)",
                            onnx_detail,
                            whisper_detail,
                        )
                        chosen_stt = sapi
                    else:
                        log.info(
                            "No local STT active (%s; %s; %s)",
                            onnx_detail,
                            whisper_detail,
                            sapi_detail,
                        )
                        chosen_stt = onnx_stt
        if tts_engine is not None:
            chosen_tts: TTSPort = tts_engine
        elif config.voice.tts_engine == "espeak-ng":
            chosen_tts = EspeakNGFallbackTTS(config.voice.espeak_path)
        else:
            chosen_tts = KokoroTTS()
        self.mic_recorder = mic_recorder or MicrophoneRecorder()
        self.speak_replies_enabled = False
        self._fallback_tts = EspeakNGFallbackTTS(config.voice.espeak_path)
        self._sapi_tts = WindowsSapiTTS()
        self.voice = VoiceController(
            chosen_stt,
            chosen_tts,
            vad=EnergyVAD(threshold_rms=0.0025, min_ratio=0.02),
            on_stop=self.emergency_stop,
            on_pause=self.pause,
            on_resume=self.resume,
        )
        self.stop_controller.register_abort_callback(self.mic_recorder.abort)
        self.stop_controller.register_abort_callback(self.voice.stop_speaking)
        self.stop_controller.register_abort_callback(self._fallback_tts.stop)
        self.stop_controller.register_abort_callback(self._sapi_tts.stop)

        self._started = False
        self._last_health: HealthSnapshot | None = None

    def set_approval_callback(self, callback: ApprovalCallback | None) -> None:
        self._approval_cb = callback

    def brain_mode_label(self) -> tuple[str, bool]:
        if self.cloud_provider.is_ready():
            return f"CLOUD · {self.cloud_provider.model}", True
        return "LOCAL", False

    def handle_esc_press(self) -> bool:
        """Record an Escape press; triggers Emergency Stop on double-tap within 1.0s."""
        if self.double_esc.register_press():
            self.emergency_stop("double_esc")
            return True
        return False

    def _on_human_takeover(self, reason: str) -> None:
        self.pause()
        msg = f"Paused — yielded to you ({reason}). Click Resume when ready."
        self.event_bus.publish("chat.reply", role="assistant", content=msg)
        self.event_bus.publish("voice.status", message=msg, recording=False)

    def _emit_highlight(
        self, x: int, y: int, w: int, h: int, label: str = "", color: str = "#10b981"
    ) -> None:
        self.event_bus.publish(
            "ui.highlight_rect", x=x, y=y, w=w, h=h, label=label, color=color
        )

    def _dispatch_approval(self, req: ApprovalRequest) -> bool:
        params = req.action.params
        if "x" in params and "y" in params:
            self._emit_highlight(
                int(params["x"]) - 28,
                int(params["y"]) - 28,
                56,
                56,
                f"APPROVE? {req.action.action_type}",
                "#f59e0b",
            )
        if self._approval_cb is None:
            return False
        return bool(self._approval_cb(req))

    @property
    def is_started(self) -> bool:
        return self._started

    @property
    def last_health(self) -> HealthSnapshot | None:
        return self._last_health

    def start(self) -> HealthSnapshot:
        if self._started:
            return self.refresh_health()
        self.db.initialize()

        # Clear ephemeral tmp & expired screenshots on startup
        self.privacy.wipe_directory(self.dirs["tmp"])
        self.privacy.purge_expired_screenshots(self.dirs["cache"] / "screenshots")

        saved_fps = self.settings_repo.get("app.preview_fps")
        if isinstance(saved_fps, (int, float)) and 0.2 <= float(saved_fps) <= 5.0:
            self.config = self.config.model_copy(
                update={"app": self.config.app.model_copy(update={"preview_fps": float(saved_fps)})}
            )
        for bool_key in ("start_in_background", "hide_to_icon_on_close"):
            saved_flag = self.settings_repo.get(f"app.{bool_key}")
            if isinstance(saved_flag, bool):
                self.config = self.config.model_copy(
                    update={"app": self.config.app.model_copy(update={bool_key: saved_flag})}
                )
        saved_model = self.settings_repo.get("ollama.active_model")
        if isinstance(saved_model, str) and saved_model.strip():
            try:
                updated_ollama = self.config.ollama.model_copy(
                    update={
                        "active_model": saved_model.strip(),
                        "vision_model": saved_model.strip(),
                    }
                )
                validated = OllamaSettings.model_validate(updated_ollama.model_dump())
                self.config = self.config.model_copy(update={"ollama": validated})
                self.router.text_model = validated.active_model
                self.router.vision_model = validated.vision_model
            except ValueError:
                log.warning("Ignored invalid persisted ollama.active_model=%r", saved_model)

        saved_ctx = self.settings_repo.get("ollama.num_ctx")
        if isinstance(saved_ctx, int) and 512 <= saved_ctx <= 32768:
            self.config = self.config.model_copy(
                update={"ollama": self.config.ollama.model_copy(update={"num_ctx": saved_ctx})}
            )
            self.ollama.num_ctx = saved_ctx

        # Register global emergency stop hotkey + Ctrl+Alt+Space Push-to-Talk toggle
        self.platform.hotkey.register(
            self.config.app.emergency_stop_hotkey,
            lambda: self.emergency_stop("global_hotkey"),
        )
        self.platform.hotkey.register_extra(
            "Ctrl+Alt+Space",
            self.toggle_voice_recording,
        )

        self.audit.record(
            "app.started",
            actor="system",
            payload={
                "platform_adapter": self.platform.name,
                "monitoring_enabled": self.state.monitoring_enabled,
                "active_model": self.config.ollama.active_model,
            },
        )
        self._started = True
        warmup_stt = getattr(self.voice.stt, "warmup_async", None)
        if callable(warmup_stt):
            warmup_stt()
        health = self.refresh_health()
        log.info(
            "LocalDesk started (adapter=%s, monitoring=%s)",
            self.platform.name,
            self.state.monitoring_enabled,
        )
        return health

    def refresh_health(self) -> HealthSnapshot:
        ok, detail = self.db.integrity_check()
        audio_ok, audio_detail = sounddevice_status()
        if not audio_ok:
            # Surface mock status clearly when running headless
            _, mock_detail = self.platform.audio.status()
            if self.platform.name.startswith("mock"):
                audio_detail = mock_detail
        else:
            stt_ok, stt_detail = self.voice.stt.is_available()
            tag = "STT ready" if stt_ok else "STT unavailable"
            audio_detail = f"{audio_detail} | {tag}: {stt_detail}"
        ocr_ok, ocr_detail = self.ocr.is_available()
        snap = collect_health(
            self.config,
            platform_adapter=self.platform.name,
            storage_ok=ok,
            storage_detail=f"SQLite WAL OK ({detail}) — {self.db.path.name}",
            audio_available=audio_ok,
            audio_detail=audio_detail,
        )
        snap = snap.model_copy(
            update={
                "ocr": snap.ocr.model_copy(
                    update={
                        "ok": ocr_ok,
                        "status": "ready" if ocr_ok else "optional_missing",
                        "detail": ocr_detail,
                    }
                )
            }
        )
        self._last_health = snap
        self.event_bus.publish("health.updated", health=snap.model_dump())
        return snap

    def capture_preview(self) -> ObservationBundle | None:
        """Capture one redacted in-memory frame ONLY while monitoring is ON."""
        if not self.state.monitoring_enabled:
            self.observer.clear()
            return None
        return self.observer.observe(run_ocr=False)

    def submit_command(self, text: str) -> TaskReport:
        """Handle a text or transcribed voice command through the full cycle."""
        clean = text.strip()
        if not clean:
            return TaskReport(
                task_id="",
                goal="",
                status=TaskStatus.CANCELLED,
                summary="Empty command ignored.",
            )
        self.message_repo.append("user", clean)
        self.working_memory.add_turn("user", clean)

        intent = self.interpreter.interpret(clean)
        if intent.kind == IntentKind.SCREEN_QUESTION:
            stream_id = uuid.uuid4().hex[:10]
            answer = self.answer_screen_question(clean, stream_id=stream_id)
            self.message_repo.append("assistant", answer)
            self.working_memory.add_turn("assistant", answer)
            self.event_bus.publish(
                "chat.reply", role="assistant", content=answer, stream_id=stream_id
            )
            self._maybe_speak_reply(answer)
            return TaskReport(
                task_id=self.task_repo.create(clean, status=TaskStatus.COMPLETED.value),
                goal=clean,
                status=TaskStatus.COMPLETED,
                planner_source="screen_qa",
                summary=answer,
            )

        self.takeover.begin_task()
        try:
            report = self.task_engine.run_task(clean)
        finally:
            self.takeover.end_task()
        self.message_repo.append("assistant", report.summary, task_id=report.task_id)
        self.working_memory.add_turn("assistant", report.summary)
        self.event_bus.publish(
            "chat.reply", role="assistant", content=report.summary, task_id=report.task_id
        )
        self._maybe_speak_reply(report.summary)
        return report

    def set_speak_replies(self, enabled: bool) -> None:
        self.speak_replies_enabled = bool(enabled)
        if not self.speak_replies_enabled:
            self.voice.stop_speaking()
            self._fallback_tts.stop()
            self._sapi_tts.stop()

    def _maybe_speak_reply(self, text: str) -> None:
        if not self.speak_replies_enabled or not text.strip():
            return

        def _speak() -> None:
            # Try each TTS backend independently so a blocked DLL falls through to SAPI!
            for label, check_fn, speak_fn in (
                (self.voice.tts.name, self.voice.tts.is_available, self.voice.speak),
                (
                    self._fallback_tts.name,
                    self._fallback_tts.is_available,
                    self._fallback_tts.speak,
                ),
                (self._sapi_tts.name, self._sapi_tts.is_available, self._sapi_tts.speak),
            ):
                try:
                    ok, _detail = check_fn()
                    if ok and speak_fn(text):
                        return
                except Exception as exc:
                    log.warning("TTS backend %s failed; trying next fallback: %s", label, exc)

        threading.Thread(target=_speak, name="tts-worker", daemon=True).start()

    def start_voice_recording(self) -> tuple[bool, str]:
        """Begin in-memory Push-to-Talk capture (stops any active TTS for barge-in)."""
        if self.stop_controller.is_triggered:
            msg = "Emergency Stop is active. Click 'Reset Stop' before using voice."
            self.event_bus.publish("voice.status", message=msg, recording=False)
            return False, msg
        stt_ok, stt_detail = self.voice.stt.is_available()
        if not stt_ok:
            # Retry built-in Windows Speech if primary became unavailable later
            sapi = WindowsSapiSTT()
            sapi_ok, sapi_detail = sapi.is_available()
            if sapi_ok:
                self.voice.stt = sapi
                stt_ok, stt_detail = True, sapi_detail
            else:
                self.event_bus.publish("voice.status", message=stt_detail, recording=False)
                return False, stt_detail
        self.voice.stop_speaking()
        self._fallback_tts.stop()
        self._sapi_tts.stop()
        try:
            self.mic_recorder.start()
        except Exception as exc:
            msg = f"Microphone unavailable: {exc}"
            self.event_bus.publish("voice.status", message=msg, recording=False)
            return False, msg
        msg = "Listening (in-memory only, max 30s)... Click 'Stop & Send' when done."
        self.event_bus.publish("voice.status", message=msg, recording=True)
        return True, msg

    def stop_voice_recording_and_submit(self) -> tuple[str, VoiceControlCommand]:
        """Stop capture, transcribe locally with STT, and route control/task commands."""
        if not self.mic_recorder.is_recording:
            return "", VoiceControlCommand.NONE
        try:
            pcm = self.mic_recorder.stop()
        except Exception as exc:
            msg = f"Voice capture failed: {exc}"
            self.event_bus.publish("voice.status", message=msg, recording=False)
            return "", VoiceControlCommand.NONE
        if pcm.size == 0:
            msg = "No audio captured. Click 'Start Voice' and speak clearly."
            self.event_bus.publish("voice.status", message=msg, recording=False)
            return "", VoiceControlCommand.NONE
        self.event_bus.publish(
            "voice.status",
            message="Transcribing locally (in-memory only)...",
            recording=False,
        )
        dur_s, raw_rms, raw_peak = pcm_stats(pcm)
        t_stt = time.perf_counter()
        try:
            transcript, cmd = self.voice.handle_audio_buffer(pcm, language="en")
        except Exception as exc:
            msg = f"Voice transcription failed: {exc}"
            self.event_bus.publish("voice.status", message=msg, recording=False)
            return "", VoiceControlCommand.NONE
        stt_ms = (time.perf_counter() - t_stt) * 1000.0
        log.info(
            "Voice turn: stt=%.0fms dur=%.2fs rms=%.4f peak=%.4f transcript=%r cmd=%s",
            stt_ms,
            dur_s,
            raw_rms,
            raw_peak,
            transcript,
            cmd.value,
        )
        if not transcript:
            if not self.voice.vad.has_speech(pcm):
                msg = (
                    f"Mic too quiet (peak={raw_peak:.3f}, dur={dur_s:.1f}s). "
                    "Raise Windows mic volume or speak closer."
                )
            else:
                msg = (
                    f"Heard audio (peak={raw_peak:.3f}, dur={dur_s:.1f}s), "
                    "but couldn't recognize words. Try 'open notepad', 'scroll down', or 'stop'."
                )
            self.event_bus.publish("voice.status", message=msg, recording=False)
            return "", VoiceControlCommand.NONE
        self.event_bus.publish("chat.reply", role="user", content=f"[VOICE] {transcript}")
        if cmd != VoiceControlCommand.NONE:
            msg = f"Voice control executed: {cmd.value.upper()} ('{transcript}')"
            self.event_bus.publish("voice.status", message=msg, recording=False)
            self.event_bus.publish("chat.reply", role="assistant", content=msg)
            return transcript, cmd
        self.event_bus.publish(
            "voice.status",
            message=f"Heard ({stt_ms:.0f} ms): {transcript}",
            recording=False,
        )
        self.submit_command(transcript)
        return transcript, VoiceControlCommand.NONE

    def toggle_voice_recording(self) -> None:
        """Toggle global Push-to-Talk recording safely from hotkey thread."""
        if self.mic_recorder.is_recording:
            threading.Thread(
                target=self.stop_voice_recording_and_submit,
                name="voice-hotkey-worker",
                daemon=True,
            ).start()
        else:
            self.start_voice_recording()

    def answer_screen_question(self, question: str, *, stream_id: str | None = None) -> str:
        """UIA-first, streaming screen Q&A (attaches vision image only when needed)."""
        if not self.state.monitoring_enabled:
            return "Monitoring is OFF. Enable Monitoring so I can inspect the screen."

        visual_keywords = (
            "image",
            "picture",
            "photo",
            "color",
            "colour",
            "icon",
            "layout",
            "look",
            "chart",
            "graph",
            "screenshot",
            "visual",
            "drawing",
        )
        q_low = question.lower()
        wants_vision = any(kw in q_low for kw in visual_keywords)

        bundle = self.observer.observe(run_ocr=wants_vision)
        rich_uia = sum(1 for el in bundle.observation.ui_elements if el.name or el.value)
        use_vision = wants_vision or rich_uia < 3
        if use_vision and not bundle.observation.ocr_lines:
            bundle = self.observer.ocr_existing_bundle(bundle)
        obs_text = format_untrusted_observation(bundle.observation, max_elements=20)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": QA_SYSTEM_PROMPT},
            {"role": "user", "content": f"Question: {question}\n\n{obs_text}"},
        ]
        # Optional BYO Cloud Brain (OFF by default; receives ONLY redacted frames over HTTPS)
        if self.cloud_provider.is_ready():
            try:
                cloud_imgs = [encode_frame_for_vlm(bundle.frame)] if use_vision else None
                cloud_reply = self.cloud_provider.chat_stream(
                    messages,
                    on_chunk=(
                        (
                            lambda delta: self.event_bus.publish(
                                "chat.stream_chunk", stream_id=stream_id, delta=delta
                            )
                        )
                        if stream_id is not None
                        else None
                    ),
                    images_b64=cloud_imgs,
                    max_tokens=320,
                    stop_check=self.stop_controller.check,
                )
                if cloud_reply.strip():
                    return cloud_reply
            except Exception as exc:
                log.warning("Optional cloud brain failed; falling back to local Ollama: %s", exc)
        try:
            model = self.router.select(needs_vision=use_vision)
            # 512 px cuts local CPU vision tokens by ~2.25x vs 768 px for snappier answers
            images = (
                [encode_frame_for_vlm(bundle.frame, max_edge=512, jpeg_quality=72)]
                if use_vision
                else None
            )
            if stream_id is not None and type(self.ollama) is OllamaClient:
                reply = self.ollama.chat_stream(
                    model,
                    messages,
                    on_chunk=lambda delta: self.event_bus.publish(
                        "chat.stream_chunk", stream_id=stream_id, delta=delta
                    ),
                    images_b64=images,
                    num_predict=220,
                    think=False,
                    stop_check=self.stop_controller.check,
                )
            else:
                reply = self.ollama.chat(
                    model,
                    messages,
                    images_b64=images,
                    num_predict=220,
                    think=False,
                    stop_check=self.stop_controller.check,
                )
            if reply.strip():
                return reply
            raise ValueError("Ollama returned an empty response")
        except Exception as exc:
            # Helpful deterministic fallback when Ollama is offline in M1–M4 tests!
            win = bundle.observation.active_window
            win_desc = f"{win.title!r} ({win.process_name})" if win else "unknown window"
            ocr_preview = " ".join(ln.text for ln in bundle.observation.ocr_lines[:10])
            fallback = f"Active window: {win_desc}."
            if bundle.observation.redacted:
                fallback += f" Redaction applied ({bundle.observation.redaction_reason})."
            elif ocr_preview:
                fallback += f" Visible text: {ocr_preview[:240]}"
            return f"{fallback} (Local Ollama vision unavailable: {type(exc).__name__})"

    def find_interrupted_tasks(self) -> list[dict[str, Any]]:
        return self.checkpointer.find_interrupted_tasks()

    def discard_interrupted_task(self, task_id: str) -> None:
        self.checkpointer.mark_discarded(task_id)
        self.audit.record("task.discarded_after_interrupt", "user", {"task_id": task_id})

    def resume_interrupted_task(self, task_entry: dict[str, Any]) -> TaskReport:
        cp = task_entry.get("checkpoint") or {}
        remaining = [ProposedAction.model_validate(s) for s in cp.get("remaining_steps", [])]
        return self.task_engine.run_task(
            str(task_entry["goal"]),
            resume_task_id=str(task_entry["task_id"]),
            resume_steps=remaining,
            start_step_index=int(cp.get("next_step_index", 0)),
        )

    def set_monitoring(self, enabled: bool) -> AppStateSnapshot:
        snap = self.state.set_monitoring(enabled)
        if not enabled:
            self.observer.clear()
        self.audit.record(
            "monitoring.changed",
            actor="user",
            payload={"enabled": enabled, "status": snap.status_label},
        )
        return snap

    def pause(self) -> AppStateSnapshot:
        snap = self.state.pause()
        self.audit.record("task.paused", actor="user", payload={"status": snap.status_label})
        return snap

    def resume(self) -> AppStateSnapshot:
        snap = self.state.resume()
        self.audit.record("task.resumed", actor="user", payload={"status": snap.status_label})
        return snap

    def emergency_stop(self, reason: str = "gui_button") -> AppStateSnapshot:
        self.stop_controller.trigger(reason=reason)
        self.event_bus.publish(
            "voice.status",
            message="Voice stopped by Emergency Stop.",
            recording=False,
        )
        snap = self.state.snapshot()
        self.audit.record(
            "emergency_stop.triggered",
            actor="user",
            payload={"reason": reason, "status": snap.status_label},
        )
        return snap

    def reset_emergency_stop(self) -> AppStateSnapshot:
        self.stop_controller.reset()
        snap = self.state.snapshot()
        self.audit.record(
            "emergency_stop.reset",
            actor="user",
            payload={"status": snap.status_label},
        )
        return snap

    def update_settings(self, updates: dict[str, Any]) -> None:
        app_updates: dict[str, Any] = {}
        ollama_updates: dict[str, Any] = {}
        if "preview_fps" in updates:
            fps = float(updates["preview_fps"])
            if not 0.2 <= fps <= 5.0:
                raise ValueError("preview_fps must be between 0.2 and 5.0")
            app_updates["preview_fps"] = fps
        if "emergency_stop_hotkey" in updates:
            hk = str(updates["emergency_stop_hotkey"]).strip()
            if not hk:
                raise ValueError("emergency_stop_hotkey cannot be empty")
            app_updates["emergency_stop_hotkey"] = hk
        for bool_key in ("start_in_background", "hide_to_icon_on_close"):
            if bool_key in updates:
                app_updates[bool_key] = bool(updates[bool_key])
        if "active_model" in updates:
            candidate = self.config.ollama.model_dump()
            candidate["active_model"] = str(updates["active_model"]).strip()
            candidate["vision_model"] = candidate["active_model"]
            validated = OllamaSettings.model_validate(candidate)
            ollama_updates["active_model"] = validated.active_model
            ollama_updates["vision_model"] = validated.vision_model
        if "num_ctx" in updates:
            candidate = self.config.ollama.model_dump()
            candidate["num_ctx"] = int(updates["num_ctx"])
            validated = OllamaSettings.model_validate(candidate)
            ollama_updates["num_ctx"] = validated.num_ctx

        if app_updates:
            self.config = self.config.model_copy(
                update={"app": self.config.app.model_copy(update=app_updates)}
            )
            for k, v in app_updates.items():
                self.settings_repo.set(f"app.{k}", v)
        if ollama_updates:
            self.config = self.config.model_copy(
                update={"ollama": self.config.ollama.model_copy(update=ollama_updates)}
            )
            for k, v in ollama_updates.items():
                self.settings_repo.set(f"ollama.{k}", v)
            self.router.text_model = self.config.ollama.active_model
            self.router.vision_model = self.config.ollama.vision_model
            self.ollama.num_ctx = self.config.ollama.num_ctx

        cloud_audit: dict[str, Any] = {}
        if any(k.startswith("cloud_") for k in updates):
            new_enabled = bool(updates.get("cloud_enabled", self.cloud_provider.enabled))
            new_url = str(updates.get("cloud_base_url", self.cloud_provider.base_url)).strip()
            new_model = str(updates.get("cloud_model", self.cloud_provider.model)).strip()
            session_key = (
                str(updates["cloud_session_api_key"])
                if "cloud_session_api_key" in updates
                else None
            )
            self.cloud_provider.configure(
                enabled=new_enabled,
                base_url=new_url,
                model=new_model,
                session_api_key=session_key,
            )
            self.config = self.config.model_copy(
                update={
                    "cloud": self.config.cloud.model_copy(
                        update={
                            "enabled": self.cloud_provider.enabled,
                            "base_url": self.cloud_provider.base_url,
                            "model": self.cloud_provider.model,
                        }
                    )
                }
            )
            # Never persist API keys into SQLite or audit logs!
            cloud_audit = {
                "enabled": self.cloud_provider.enabled,
                "base_url": self.cloud_provider.base_url,
                "model": self.cloud_provider.model,
                "has_session_key": self.cloud_provider.has_api_key,
            }

        self.audit.record(
            "settings.updated",
            actor="user",
            payload={"app": app_updates, "ollama": ollama_updates, "cloud": cloud_audit},
        )
        self.event_bus.publish(
            "settings.updated", app=app_updates, ollama=ollama_updates, cloud=cloud_audit
        )

    def verify_audit_chain(self) -> tuple[bool, int, str | None]:
        return self.audit.verify()

    def export_audit_jsonl(self, dest: Path) -> int:
        return self.audit.export_jsonl(dest)

    def purge_history_and_cache(self) -> dict[str, int]:
        counts = self.history.purge_history_and_cache(self.dirs["cache"], self.dirs["tmp"])
        self.audit.record("history.purged", actor="user", payload=counts)
        return counts

    def recent_audit_events(self, limit: int = 50) -> list[dict[str, Any]]:
        return self.audit.recent(limit=limit)

    def list_tasks(self, limit: int = 50) -> list[dict[str, Any]]:
        return self.history.recent_tasks(limit=limit)

    def get_preview_frame(self) -> Image.Image | None:
        bundle = self.capture_preview()
        return bundle.frame if bundle is not None else None

    def shutdown(self) -> None:
        if not self._started:
            self.db.close()
            return
        try:
            self.observer.clear()
            self.platform.hotkey.unregister()
            self.mic_recorder.abort()
            close_stt = getattr(self.voice.stt, "close", None)
            if callable(close_stt):
                close_stt()
            self.voice.stop_speaking()
            self._fallback_tts.stop()
            self._sapi_tts.stop()
            self.platform.audio.stop_playback()
            self.platform.input.release_all_modifiers()
            self.privacy.wipe_directory(self.dirs["tmp"])
            self.audit.record("app.shutdown", actor="system", payload={})
        except Exception:
            log.exception("Non-fatal error during shutdown cleanup")
        finally:
            self.db.close()
            self._started = False
            log.info("LocalDesk shut down cleanly")
