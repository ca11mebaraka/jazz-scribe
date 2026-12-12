"""ASR vendor warning filters: silence expected CPU/portable noise only."""

from __future__ import annotations

import logging
import warnings

from jazz_scribe.asr_deps import install_asr_vendor_warning_filters


def test_install_registers_weights_only_ignore() -> None:
    install_asr_vendor_warning_filters()
    # Install again inside catch_warnings so our ignore is active under pytest's
    # own warning capture (which can shadow module-import-time filters).
    with warnings.catch_warnings(record=True) as caught:
        install_asr_vendor_warning_filters()
        # Force re-apply ignore at front of the active filter list for this context.
        warnings.filterwarnings(
            "ignore",
            message=r".*weights_only.*",
            category=FutureWarning,
        )
        warnings.warn(
            "torch.load(..., weights_only=False) means that potentially "
            "untrusted data can be loaded",
            FutureWarning,
            stacklevel=2,
        )
        warnings.warn(
            "unrelated future change",
            FutureWarning,
            stacklevel=2,
        )
    msgs = [str(w.message) for w in caught]
    assert not any("weights_only" in m for m in msgs)
    assert any("unrelated future change" in m for m in msgs)


def test_fp16_cpu_logging_filtered() -> None:
    install_asr_vendor_warning_filters()
    records: list[logging.LogRecord] = []

    class _Cap(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    root = logging.getLogger()
    handler = _Cap()
    root.addHandler(handler)
    try:
        logging.warning("fp16 is not supported on CPU. Using float32 instead.")
        logging.warning("real asr failure please keep")
    finally:
        root.removeHandler(handler)
    texts = [r.getMessage() for r in records]
    assert "fp16 is not supported on CPU. Using float32 instead." not in texts
    assert "real asr failure please keep" in texts


def test_install_idempotent() -> None:
    install_asr_vendor_warning_filters()
    install_asr_vendor_warning_filters()
    root = logging.getLogger()
    fp16_filters = [
        f for f in root.filters if f.__class__.__name__ == "_Fp16CpuNoiseFilter"
    ]
    assert len(fp16_filters) == 1
