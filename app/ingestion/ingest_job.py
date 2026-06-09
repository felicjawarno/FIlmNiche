"""In-memory ingest job state (single-process demo)."""

from typing import Any

_state: dict[str, Any] = {
    "running": False,
    "phase": "idle",
    "done": 0,
    "total": 0,
    "message": "",
    "error": None,
    "result": None,
    "fast_mode": False,
}


def get_state() -> dict[str, Any]:
    return dict(_state)


def reset(fast_mode: bool = False) -> None:
    _state.update(
        running=True,
        phase="starting",
        done=0,
        total=0,
        message="Rozpoczynanie…",
        error=None,
        result=None,
        fast_mode=fast_mode,
    )


def set_phase(phase: str, message: str, total: int = 0) -> None:
    _state["phase"] = phase
    _state["message"] = message
    if total:
        _state["total"] = total
        _state["done"] = 0


def tick_progress(done: int, message: str) -> None:
    _state["done"] = done
    _state["message"] = message


def finish(result: dict[str, Any]) -> None:
    _state.update(running=False, phase="done", message="Gotowe!", result=result, error=None)


def fail(error: str) -> None:
    _state.update(running=False, phase="error", error=error, message=error)


def is_running() -> bool:
    return bool(_state["running"])
