from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from itertools import islice

from ..codecs.offset_ledger import OffsetLedger, Utf16Span

_ZERO_WIDTH_CHARS = frozenset(
    {
        "\u200b",  # zero-width space
        "\u200c",  # zero-width non-joiner
        "\u200d",  # zero-width joiner
        "\u200e",  # left-to-right mark
        "\u200f",  # right-to-left mark
        "\u2060",  # word joiner
        "\ufeff",  # BOM / ZWNBSP
    }
)

_HORIZONTAL_SPACES = frozenset({" ", "\t", "\u00a0", "\u2007", "\u202f"})
_LINE_BREAKS = frozenset({"\r", "\n", "\u0085", "\u2028", "\u2029"})


@dataclass(frozen=True)
class NormalizationSegment:
    """Ánh xạ đoạn liên tục giữa chuỗi đã chuẩn hóa bề mặt và clean_text (NFC)."""

    norm_start: int
    norm_end: int
    clean_start: int
    clean_end: int


@dataclass(frozen=True)
class NormalizedText:
    """Kết quả chuẩn hóa khoảng trắng/ký tự ẩn kèm ledger ánh xạ ngược về raw."""

    ledger: OffsetLedger
    text: str
    segments: tuple[NormalizationSegment, ...]
    removed_invisible_count: int
    collapsed_newline_blocks: int
    _norm_starts: tuple[int, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.text and not self.segments:
            raise ValueError("NormalizedText requires non-empty segments for non-empty text")

        prev_norm = 0
        prev_clean = 0
        norm_starts: list[int] = []
        for seg in self.segments:
            if not (0 <= seg.norm_start <= seg.norm_end <= len(self.text)):
                raise ValueError(f"Segment norm bounds out of range: {seg}")
            if not (0 <= seg.clean_start <= seg.clean_end <= len(self.ledger.clean_text)):
                raise ValueError(f"Segment clean bounds out of range: {seg}")
            if seg.norm_start < prev_norm or seg.clean_start < prev_clean:
                raise ValueError(f"Normalization segments must be monotonic: {seg}")
            prev_norm = seg.norm_end
            prev_clean = seg.clean_end
            norm_starts.append(seg.norm_start)

        object.__setattr__(self, "_norm_starts", tuple(norm_starts))

    def norm_span_to_clean_span(self, norm_start: int, norm_end: int) -> tuple[int, int]:
        if not (0 <= norm_start <= norm_end <= len(self.text)):
            raise ValueError(f"Invalid norm span: ({norm_start}, {norm_end})")
        if not self.segments:
            return (0, 0)
        if norm_start == norm_end:
            pos = self._norm_pos_to_clean_boundary(norm_start)
            return (pos, pos)

        idx = max(0, bisect_right(self._norm_starts, norm_start) - 1)
        clean_start: int | None = None
        clean_end: int | None = None

        for seg in islice(self.segments, idx, None):
            if seg.norm_start >= norm_end:
                break
            if seg.norm_end > norm_start:
                if clean_start is None:
                    clean_start = seg.clean_start
                clean_end = seg.clean_end

        if clean_start is None or clean_end is None:
            pos = self._norm_pos_to_clean_boundary(norm_start)
            return (pos, pos)
        return (clean_start, clean_end)

    def _norm_pos_to_clean_boundary(self, norm_pos: int) -> int:
        if norm_pos >= len(self.text):
            return len(self.ledger.clean_text)
        idx = max(0, bisect_right(self._norm_starts, norm_pos) - 1)
        seg = self.segments[idx]
        if norm_pos <= seg.norm_start:
            return seg.clean_start
        return seg.clean_end

    def norm_span_to_raw_cp_span(self, norm_start: int, norm_end: int) -> tuple[int, int]:
        clean_start, clean_end = self.norm_span_to_clean_span(norm_start, norm_end)
        return self.ledger.clean_span_to_raw_cp_span(clean_start, clean_end)

    def norm_span_to_raw_utf16_span(self, norm_start: int, norm_end: int) -> Utf16Span:
        clean_start, clean_end = self.norm_span_to_clean_span(norm_start, norm_end)
        return self.ledger.clean_span_to_raw_utf16_span(clean_start, clean_end)

    def extract_raw_quote(self, norm_start: int, norm_end: int) -> str:
        raw_start, raw_end = self.norm_span_to_raw_cp_span(norm_start, norm_end)
        return self.ledger.raw_text[raw_start:raw_end]


def _is_control_noise(ch: str) -> bool:
    code = ord(ch)
    if ch in _ZERO_WIDTH_CHARS:
        return True
    if code < 32 and ch not in ("\n", "\r", "\t"):
        return True
    return code == 127


def _peek_is_line_end(text: str, index: int) -> bool:
    n = len(text)
    j = index
    while j < n and _is_control_noise(text[j]):
        j += 1
    return j == n or text[j] in _LINE_BREAKS


def normalize_whitespace(
    ledger: OffsetLedger,
    *,
    max_consecutive_newlines: int = 2,
    strip_trailing_spaces_per_line: bool = True,
) -> NormalizedText:
    """Chuẩn hóa CRLF/CR/Unicode line-breaks, ký tự ẩn và khoảng trắng ngang."""
    if max_consecutive_newlines < 1:
        raise ValueError("max_consecutive_newlines must be >= 1")

    clean = ledger.clean_text
    n = len(clean)
    if n == 0:
        return NormalizedText(
            ledger=ledger,
            text="",
            segments=(),
            removed_invisible_count=0,
            collapsed_newline_blocks=0,
        )

    parts: list[str] = []
    segments: list[NormalizationSegment] = []
    norm_cursor = 0
    removed_invisible = 0
    collapsed_nl_blocks = 0

    def emit(out_text: str, c_start: int, c_end: int) -> None:
        nonlocal norm_cursor
        if not out_text:
            return
        n_start = norm_cursor
        n_end = n_start + len(out_text)
        parts.append(out_text)
        segments.append(
            NormalizationSegment(
                norm_start=n_start,
                norm_end=n_end,
                clean_start=c_start,
                clean_end=c_end,
            )
        )
        norm_cursor = n_end

    i = 0
    while i < n:
        ch = clean[i]

        if _is_control_noise(ch):
            removed_invisible += 1
            i += 1
            continue

        if ch in _LINE_BREAKS:
            block_start = i
            nl_count = 0
            while i < n and (clean[i] in _LINE_BREAKS or _is_control_noise(clean[i])):
                if _is_control_noise(clean[i]):
                    removed_invisible += 1
                    i += 1
                    continue
                if clean[i] == "\r" and i + 1 < n and clean[i + 1] == "\n":
                    nl_count += 1
                    i += 2
                else:
                    nl_count += 1
                    i += 1
            block_end = i

            effective_nl = min(nl_count, max_consecutive_newlines)
            if nl_count > max_consecutive_newlines:
                collapsed_nl_blocks += 1

            emit("\n" * effective_nl, block_start, block_end)
            continue

        if ch in _HORIZONTAL_SPACES:
            block_start = i
            while i < n and clean[i] in _HORIZONTAL_SPACES:
                i += 1
            block_end = i

            at_line_start = norm_cursor == 0 or parts[-1].endswith("\n")
            at_line_end = _peek_is_line_end(clean, i)

            if at_line_start:
                continue
            if at_line_end and strip_trailing_spaces_per_line:
                continue

            emit(" ", block_start, block_end)
            continue

        block_start = i
        while (
            i < n
            and not _is_control_noise(clean[i])
            and clean[i] not in _LINE_BREAKS
            and clean[i] not in _HORIZONTAL_SPACES
        ):
            i += 1
        emit(clean[block_start:i], block_start, i)

    return NormalizedText(
        ledger=ledger,
        text="".join(parts),
        segments=tuple(segments),
        removed_invisible_count=removed_invisible,
        collapsed_newline_blocks=collapsed_nl_blocks,
    )
