from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
import unicodedata


@dataclass(frozen=True)
class OffsetSegment:
    """Ánh xạ một đoạn liên tục giữa chuỗi đã chuẩn hóa (NFC) và chuỗi gốc."""

    clean_start: int
    clean_end: int
    raw_start: int
    raw_end: int


@dataclass(frozen=True)
class Utf16Span:
    """Khoảng highlight theo UTF-16 code units (khớp JS/TS String.slice)."""

    start: int
    end: int


class Utf16Index:
    """Bảng quy đổi giữa code-point index (Python) và UTF-16 offset (JS/TS)."""

    def __init__(self, text: str) -> None:
        self.text = text
        offsets = [0]
        total = 0
        for ch in text:
            total += 2 if ord(ch) >= 0x10000 else 1
            offsets.append(total)
        self._cp_to_utf16 = offsets
        self.utf16_length = total

    def cp_to_utf16(self, cp_index: int) -> int:
        if cp_index < 0 or cp_index >= len(self._cp_to_utf16):
            raise IndexError(f"Code point index out of range: {cp_index}")
        return self._cp_to_utf16[cp_index]

    def utf16_to_cp_boundary(
        self,
        utf16_index: int,
        *,
        strict_surrogate: bool = False,
    ) -> int:
        """Quy đổi UTF-16 offset sang mốc biên code-point (nửa mở [start, end))."""
        if utf16_index < 0 or utf16_index > self.utf16_length:
            raise IndexError(f"UTF-16 index out of range: {utf16_index}")
        idx = bisect_right(self._cp_to_utf16, utf16_index) - 1
        cp_offset = self._cp_to_utf16[idx]
        if strict_surrogate and cp_offset != utf16_index:
            raise ValueError(
                f"UTF-16 index {utf16_index} falls inside a surrogate pair at cp {idx}"
            )
        return idx

    def utf16_to_cp_containing(self, utf16_index: int) -> int:
        """Trả về chỉ số code-point chứa utf16_index (dùng cho truy vấn điểm)."""
        if utf16_index < 0 or utf16_index >= self.utf16_length:
            raise IndexError(f"UTF-16 index out of range: {utf16_index}")
        return bisect_right(self._cp_to_utf16, utf16_index) - 1

    def slice_to_utf16_span(self, cp_start: int, cp_end: int) -> Utf16Span:
        if not (0 <= cp_start <= cp_end <= len(self.text)):
            raise ValueError(f"Invalid code point span: ({cp_start}, {cp_end})")
        return Utf16Span(
            start=self.cp_to_utf16(cp_start),
            end=self.cp_to_utf16(cp_end),
        )


def normalize_nfc(text: str) -> str:
    """Chuẩn hóa chuỗi tiếng Việt về dạng dựng sẵn (NFC)."""
    return unicodedata.normalize("NFC", text)


def _is_combining_mark(ch: str) -> bool:
    return unicodedata.combining(ch) != 0


def _iter_block_clusters(raw_text: str, base_raw_offset: int) -> list[tuple[int, int, str]]:
    """Tách một khối văn bản thành các cụm (raw_start, raw_end, nfc_text)."""
    clusters: list[tuple[int, int, str]] = []
    n = len(raw_text)
    i = 0

    while i < n:
        start = i
        i += 1
        while i < n and _is_combining_mark(raw_text[i]):
            i += 1

        chunk = raw_text[start:i]
        nfc_chunk = normalize_nfc(chunk)

        if clusters and len(nfc_chunk) == 1 and _is_combining_mark(nfc_chunk):
            prev_start, _, prev_nfc = clusters[-1]
            merged = normalize_nfc(prev_nfc + nfc_chunk)
            clusters[-1] = (prev_start, i, merged)
        else:
            clusters.append((start, i, nfc_chunk))

    full_nfc = normalize_nfc(raw_text)
    rebuilt = "".join(c[2] for c in clusters)
    if rebuilt != full_nfc:
        return [(0, n, full_nfc)] if n > 0 else []

    return [
        (base_raw_offset + s, base_raw_offset + e, text)
        for s, e, text in clusters
    ]


def _iter_nfc_clusters(raw_text: str) -> list[tuple[int, int, str]]:
    """Tách raw_text theo cụm NFC; nếu lệch chuẩn hóa thì thu hẹp fallback theo dòng."""
    if not raw_text:
        return []

    clusters = _iter_block_clusters(raw_text, 0)
    full_nfc = normalize_nfc(raw_text)
    if "".join(c[2] for c in clusters) == full_nfc:
        return clusters

    line_clusters: list[tuple[int, int, str]] = []
    offset = 0
    for line in raw_text.splitlines(keepends=True):
        line_clusters.extend(_iter_block_clusters(line, offset))
        offset += len(line)
    return line_clusters


class OffsetLedger:
    """Quản lý ánh xạ clean_text (NFC) <-> raw_text (code point & UTF-16)."""

    def __init__(
        self,
        raw_text: str,
        clean_text: str,
        segments: list[OffsetSegment],
    ) -> None:
        if (raw_text or clean_text) and not segments:
            raise ValueError("OffsetLedger requires non-empty segments for non-empty text")

        prev_clean = 0
        prev_raw = 0
        for seg in segments:
            if not (0 <= seg.clean_start <= seg.clean_end <= len(clean_text)):
                raise ValueError(f"Segment clean bounds out of range: {seg}")
            if not (0 <= seg.raw_start <= seg.raw_end <= len(raw_text)):
                raise ValueError(f"Segment raw bounds out of range: {seg}")
            if seg.clean_start < prev_clean or seg.raw_start < prev_raw:
                raise ValueError(f"Segments must be monotonic: {seg}")
            prev_clean = seg.clean_end
            prev_raw = seg.raw_end

        self.raw_text = raw_text
        self.clean_text = clean_text
        self.segments = segments
        self._clean_starts = [seg.clean_start for seg in segments]
        self._raw_starts = [seg.raw_start for seg in segments]
        self._raw_utf16 = Utf16Index(raw_text)
        self._clean_utf16 = Utf16Index(clean_text)

    @classmethod
    def from_raw_text(cls, raw_text: str) -> OffsetLedger:
        clusters = _iter_nfc_clusters(raw_text)
        segments: list[OffsetSegment] = []
        clean_parts: list[str] = []
        clean_cursor = 0

        for raw_start, raw_end, nfc_chunk in clusters:
            clean_start = clean_cursor
            clean_end = clean_start + len(nfc_chunk)
            segments.append(
                OffsetSegment(
                    clean_start=clean_start,
                    clean_end=clean_end,
                    raw_start=raw_start,
                    raw_end=raw_end,
                )
            )
            clean_parts.append(nfc_chunk)
            clean_cursor = clean_end

        clean_text = "".join(clean_parts)
        return cls(
            raw_text=raw_text,
            clean_text=clean_text,
            segments=segments,
        )

    def _find_segment_index_by_clean(self, clean_pos: int) -> int:
        idx = bisect_right(self._clean_starts, clean_pos) - 1
        return max(0, min(idx, len(self.segments) - 1))

    def clean_pos_to_raw_cp(self, clean_pos: int) -> int:
        if clean_pos < 0 or clean_pos > len(self.clean_text):
            raise IndexError(f"Clean position out of range: {clean_pos}")
        if not self.segments:
            return 0
        if clean_pos == len(self.clean_text):
            return len(self.raw_text)

        seg = self.segments[self._find_segment_index_by_clean(clean_pos)]
        if clean_pos <= seg.clean_start:
            return seg.raw_start
        if clean_pos >= seg.clean_end:
            return seg.raw_end
        return seg.raw_start

    def clean_span_to_raw_cp_span(self, clean_start: int, clean_end: int) -> tuple[int, int]:
        if not (0 <= clean_start <= clean_end <= len(self.clean_text)):
            raise ValueError(f"Invalid clean span: ({clean_start}, {clean_end})")
        if not self.segments:
            return (0, 0)
        if clean_start == clean_end:
            raw_pos = self.clean_pos_to_raw_cp(clean_start)
            return (raw_pos, raw_pos)

        start_idx = self._find_segment_index_by_clean(clean_start)
        raw_start = self.segments[start_idx].raw_start
        raw_end = raw_start

        for seg in self.segments[start_idx:]:
            if seg.clean_start >= clean_end:
                break
            if seg.clean_end > clean_start:
                raw_end = seg.raw_end

        return (raw_start, max(raw_start, raw_end))

    def clean_span_to_raw_utf16_span(self, clean_start: int, clean_end: int) -> Utf16Span:
        raw_start, raw_end = self.clean_span_to_raw_cp_span(clean_start, clean_end)
        return self._raw_utf16.slice_to_utf16_span(raw_start, raw_end)

    def raw_utf16_span_to_clean_span(
        self,
        utf16_start: int,
        utf16_end: int,
        *,
        strict_surrogate: bool = False,
    ) -> tuple[int, int]:
        if not (0 <= utf16_start <= utf16_end <= self._raw_utf16.utf16_length):
            raise ValueError(
                f"Invalid UTF-16 span: ({utf16_start}, {utf16_end}) "
                f"for length {self._raw_utf16.utf16_length}"
            )
        if not self.segments:
            return (0, 0)

        raw_cp_start = self._raw_utf16.utf16_to_cp_boundary(
            utf16_start, strict_surrogate=strict_surrogate
        )
        raw_cp_end = self._raw_utf16.utf16_to_cp_boundary(
            utf16_end, strict_surrogate=strict_surrogate
        )
        if raw_cp_start == raw_cp_end:
            pos = self._map_raw_cp_to_clean_boundary(raw_cp_start)
            return (pos, pos)

        start_idx = max(0, bisect_right(self._raw_starts, raw_cp_start) - 1)
        clean_start: int | None = None
        clean_end: int | None = None

        for seg in self.segments[start_idx:]:
            if seg.raw_start >= raw_cp_end:
                break
            if seg.raw_end > raw_cp_start:
                if clean_start is None:
                    clean_start = seg.clean_start
                clean_end = seg.clean_end

        if clean_start is None or clean_end is None:
            pos = self._map_raw_cp_to_clean_boundary(raw_cp_start)
            return (pos, pos)
        return (clean_start, clean_end)

    def _map_raw_cp_to_clean_boundary(self, raw_cp: int) -> int:
        if raw_cp >= len(self.raw_text):
            return len(self.clean_text)
        idx = max(0, bisect_right(self._raw_starts, raw_cp) - 1)
        seg = self.segments[idx]
        if raw_cp <= seg.raw_start:
            return seg.clean_start
        return seg.clean_end

    def extract_raw_quote(self, clean_start: int, clean_end: int) -> str:
        raw_start, raw_end = self.clean_span_to_raw_cp_span(clean_start, clean_end)
        return self.raw_text[raw_start:raw_end]
