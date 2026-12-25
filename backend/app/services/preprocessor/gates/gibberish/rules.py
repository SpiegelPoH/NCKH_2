from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
import re
import unicodedata


class GibberishLevel(IntEnum):
    """Mức độ nhiễu/vô nghĩa theo hướng phòng thủ tăng dần."""

    CLEAN = 0
    L0_EMPTY = 1
    L1_NOISE = 2
    L2_SUSPECT = 3


@dataclass(frozen=True)
class FlaggedSpan:
    """Vùng nhiễu cục bộ trên normalized_text (nửa mở [start, end))."""

    start: int
    end: int
    reason: str


@dataclass(frozen=True)
class GibberishConfig:
    """Ngưỡng cấu hình cho bộ lọc gibberish (Mức 0/1 + tín hiệu Mức 2)."""

    min_alpha_chars: int = 2
    max_symbol_ratio: float = 0.70
    max_repeat_run: int = 6
    max_mojibake_ratio: float = 0.25
    flag_l2_as_gibberish: bool = False
    warn_threshold: float = 0.75
    soft_warn_threshold: float = 0.40


@dataclass(frozen=True)
class GibberishVerdict:
    """Kết quả đánh giá gibberish cho một văn bản hoặc đoạn đã chuẩn hóa."""

    is_gibberish: bool
    level: GibberishLevel
    score: float
    should_warn_frontend: bool
    warning_message: str | None
    reasons: tuple[str, ...]
    flagged_spans: tuple[FlaggedSpan, ...]
    alpha_count: int
    symbol_count: int


_REPLACEMENT_CHAR = "\ufffd"
_REPEAT_RUN_RE = re.compile(r"(.)\1{5,}", flags=re.DOTALL)
_DOT_LEADER_RE = re.compile(r"[.\-_…·]{4,}")
_MOJIBAKE_MARKERS = frozenset({"Ã", "Â", "Ä", "Å", "Æ", "Ð", "Ñ", "Ø", "Þ", "áº", "á»"})


def _classify_char(ch: str) -> str:
    if ch.isspace():
        return "space"
    cat = unicodedata.category(ch)
    if cat.startswith("L"):
        return "alpha"
    if cat.startswith("N"):
        return "digit"
    if cat.startswith("M"):
        return "mark"
    return "symbol"


def _detect_mojibake_ratio(text: str) -> float:
    """Ước lượng tỷ lệ cụm ký tự lỗi mã hóa phổ biến (không chặn mù chữ Latin/Việt)."""
    if not text:
        return 0.0
    replacement_hits = text.count(_REPLACEMENT_CHAR)
    marker_hits = sum(text.count(m) for m in _MOJIBAKE_MARKERS)
    total_hits = replacement_hits * 2 + marker_hits
    return min(1.0, total_hits / max(1, len(text) / 4))


def _merged_flagged_chars(spans: tuple[FlaggedSpan, ...], text_len: int) -> int:
    """Tính tổng số ký tự bị đánh dấu nhiễu sau khi gộp các khoảng giao nhau."""
    if not spans or text_len <= 0:
        return 0
    intervals = sorted(
        (max(0, s.start), min(text_len, s.end))
        for s in spans
        if s.reason != "form_leader_ignored" and s.end > s.start
    )
    if not intervals:
        return 0

    total = 0
    cur_start, cur_end = intervals[0]
    for start, end in intervals[1:]:
        if start <= cur_end:
            cur_end = max(cur_end, end)
        else:
            total += cur_end - cur_start
            cur_start, cur_end = start, end
    total += cur_end - cur_start
    return total


def _build_warning_message(
    *,
    score: float,
    cfg: GibberishConfig,
    doc_label: str,
    level: GibberishLevel,
) -> tuple[bool, str | None]:
    if level == GibberishLevel.L0_EMPTY or score >= cfg.warn_threshold:
        return True, f"{doc_label} có vẻ bị vô nghĩa"
    if score >= cfg.soft_warn_threshold:
        return False, f"{doc_label} có một số đoạn nhiễu cục bộ"
    return False, None


def evaluate_gibberish(
    text: str,
    config: GibberishConfig | None = None,
    *,
    doc_label: str = "Văn bản A",
) -> GibberishVerdict:
    """Đánh giá mức độ vô nghĩa/nhiễu trên chuỗi đã qua normalization."""
    cfg = config or GibberishConfig()

    if not text or not text.strip():
        should_warn, warning_message = _build_warning_message(
            score=1.0,
            cfg=cfg,
            doc_label=doc_label,
            level=GibberishLevel.L0_EMPTY,
        )
        return GibberishVerdict(
            is_gibberish=True,
            level=GibberishLevel.L0_EMPTY,
            score=1.0,
            should_warn_frontend=should_warn,
            warning_message=warning_message,
            reasons=("empty_or_whitespace_only",),
            flagged_spans=((0, len(text), "empty_or_whitespace") if text else ()),
            alpha_count=0,
            symbol_count=0,
        )

    alpha_count = 0
    digit_count = 0
    symbol_count = 0
    non_space_count = 0

    for ch in text:
        kind = _classify_char(ch)
        if kind == "space":
            continue
        non_space_count += 1
        if kind == "alpha":
            alpha_count += 1
        elif kind == "digit":
            digit_count += 1
        elif kind == "symbol":
            symbol_count += 1

    reasons: list[str] = []
    spans: list[FlaggedSpan] = []

    mojibake_ratio = _detect_mojibake_ratio(text)
    full_mojibake = _REPLACEMENT_CHAR in text and mojibake_ratio >= 0.85
    if _REPLACEMENT_CHAR in text or mojibake_ratio >= cfg.max_mojibake_ratio:
        reasons.append("encoding_mojibake")
        for m in re.finditer(re.escape(_REPLACEMENT_CHAR), text):
            spans.append(FlaggedSpan(m.start(), m.end(), "replacement_char"))

    symbol_ratio = symbol_count / max(1, non_space_count)
    global_noise = False
    if alpha_count < cfg.min_alpha_chars and digit_count == 0:
        reasons.append("no_alpha_or_digit_content")
        global_noise = True
    elif alpha_count == 0 and symbol_ratio >= cfg.max_symbol_ratio:
        reasons.append("symbol_dominated_no_alpha")
        global_noise = True
    elif non_space_count >= 4 and symbol_ratio > cfg.max_symbol_ratio and alpha_count < 3:
        reasons.append("excessive_symbol_ratio")
        global_noise = True

    for match in _REPEAT_RUN_RE.finditer(text):
        run_text = match.group(0)
        run_len = len(run_text)
        if run_len <= cfg.max_repeat_run:
            continue
        is_leader = set(run_text) <= {".", "-", "_", "…", "·"}
        if is_leader and alpha_count >= cfg.min_alpha_chars:
            spans.append(FlaggedSpan(match.start(), match.end(), "form_leader_ignored"))
            continue
        reasons.append("repeated_character_run")
        spans.append(FlaggedSpan(match.start(), match.end(), "repeated_char_run"))

    for match in _DOT_LEADER_RE.finditer(text):
        if not any(s.start <= match.start() and s.end >= match.end() for s in spans):
            spans.append(FlaggedSpan(match.start(), match.end(), "dot_leader"))

    if reasons:
        unique_reasons = tuple(dict.fromkeys(reasons))
        flagged_spans = tuple(spans)
        if full_mojibake:
            score = 1.0
        else:
            flagged_chars = _merged_flagged_chars(flagged_spans, len(text))
            local_ratio = flagged_chars / max(1, len(text))
            global_penalty = 0.75 if global_noise else 0.0
            reason_bonus = 0.08 * max(0, len(unique_reasons) - 1)
            score = round(min(1.0, max(global_penalty, local_ratio) + reason_bonus), 4)

        should_warn, warning_message = _build_warning_message(
            score=score,
            cfg=cfg,
            doc_label=doc_label,
            level=GibberishLevel.L1_NOISE,
        )
        return GibberishVerdict(
            is_gibberish=should_warn or global_noise,
            level=GibberishLevel.L1_NOISE,
            score=score,
            should_warn_frontend=should_warn,
            warning_message=warning_message,
            reasons=unique_reasons,
            flagged_spans=flagged_spans,
            alpha_count=alpha_count,
            symbol_count=symbol_count,
        )

    tokens = [tok for tok in text.split() if any(c.isalpha() for c in tok)]
    long_unspaced = [
        tok for tok in tokens if len(tok) >= 24 and not any(c in "/_-.:@" for c in tok)
    ]
    if long_unspaced:
        flagged_spans = tuple(spans)
        flagged_chars = _merged_flagged_chars(flagged_spans, len(text))
        local_ratio = flagged_chars / max(1, len(text))
        score = round(min(0.70, max(0.55, local_ratio)), 4)
        should_warn, warning_message = _build_warning_message(
            score=score,
            cfg=cfg,
            doc_label=doc_label,
            level=GibberishLevel.L2_SUSPECT,
        )
        return GibberishVerdict(
            is_gibberish=cfg.flag_l2_as_gibberish or should_warn,
            level=GibberishLevel.L2_SUSPECT,
            score=score,
            should_warn_frontend=should_warn,
            warning_message=warning_message,
            reasons=("long_unspaced_token",),
            flagged_spans=flagged_spans,
            alpha_count=alpha_count,
            symbol_count=symbol_count,
        )

    return GibberishVerdict(
        is_gibberish=False,
        level=GibberishLevel.CLEAN,
        score=0.0,
        should_warn_frontend=False,
        warning_message=None,
        reasons=(),
        flagged_spans=tuple(spans),
        alpha_count=alpha_count,
        symbol_count=symbol_count,
    )
