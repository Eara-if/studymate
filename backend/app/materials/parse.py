"""IF02 资料解析规则（SM-02）。

这里的职责是「规则判定」，不包含真实 PDF/PPTX 文本抽取。真实抽取在联调阶段接入；
本模块只负责：给定一个文件描述与抽取结果，按 BR-01 / IF02 判定处理状态与返回字段，
从而可以用自建样例独立验证，不依赖数据库、会话或真实解析器。

外部接口字段用 camelCase，内部用 snake_case，由 ParseOutcome.to_external() 完成映射。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

# BR-01：首版上限，可在部署配置中调整。
MAX_BYTES = 20 * 1024 * 1024  # 20 MB
MAX_PAGES = 200  # PDF 页数上限
MAX_SLIDES = 200  # PPTX 张数上限
SUPPORTED_KINDS = ("pdf", "pptx")


class ProcessingStatus(str, Enum):
    """IF02 processingStatus 的取值。"""

    UPLOADING = "uploading"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class MaterialFile:
    """上传文件的已知信息：元数据 + 抽取器的结论。

    text_locations 是能提取到文字的位置；空元组表示「没有任何可提取文字」。
    """

    name: str
    kind: str
    size_bytes: int
    page_count: int
    text_locations: tuple[int, ...] = ()
    encrypted: bool = False
    corrupt: bool = False


@dataclass(frozen=True)
class ParseOutcome:
    """一次资料处理的结果。"""

    status: ProcessingStatus
    warnings: tuple[str, ...] = ()
    failed_pages: tuple[int, ...] = ()
    available_sources: tuple[int, ...] = ()
    reason: str | None = None

    def to_external(self) -> dict[str, Any]:
        """IF02 外部契约：字段用 camelCase。"""
        result: dict[str, Any] = {"processingStatus": self.status.value}
        if self.warnings:
            result["warnings"] = list(self.warnings)
        if self.failed_pages:
            result["failedPages"] = list(self.failed_pages)
        if self.available_sources:
            result["availableSources"] = list(self.available_sources)
        if self.reason:
            result["reason"] = self.reason
        return result


def _page_limit(kind: str) -> int:
    return MAX_SLIDES if kind == "pptx" else MAX_PAGES


def classify_material(file: MaterialFile) -> ParseOutcome:
    """按 BR-01 / IF02 判定处理结果。

    判定顺序：格式 → 大小 → 页/张数 → 加密 → 损坏 → 是否有可用文字 → 部分失败。
    部分页面成功且有文字时返回 completed，并给出 warnings、failedPages、availableSources；
    无可用文字时返回 failed。
    """
    if file.kind not in SUPPORTED_KINDS:
        return ParseOutcome(ProcessingStatus.FAILED, reason="不支持的格式，仅支持 PDF 与 PPTX。")

    if file.size_bytes > MAX_BYTES:
        return ParseOutcome(ProcessingStatus.FAILED, reason="文件超过 20 MB 上限。")

    limit = _page_limit(file.kind)
    unit = "张" if file.kind == "pptx" else "页"
    if file.page_count > limit:
        return ParseOutcome(ProcessingStatus.FAILED, reason=f"文件超过 {limit} {unit}上限。")

    if file.encrypted:
        return ParseOutcome(ProcessingStatus.FAILED, reason="文件已加密，无法提取文字。")

    if file.corrupt:
        return ParseOutcome(ProcessingStatus.FAILED, reason="文件已损坏，无法解析。")

    if not file.text_locations:
        return ParseOutcome(ProcessingStatus.FAILED, reason="没有提取到文字（可能是扫描件）。")

    present = tuple(sorted(set(file.text_locations)))
    total = file.page_count if file.page_count > 0 else max(present)
    failed = tuple(i for i in range(1, total + 1) if i not in present)

    warnings = ("部分页面解析失败，已完成部分解析。",) if failed else ()

    return ParseOutcome(
        status=ProcessingStatus.COMPLETED,
        warnings=warnings,
        failed_pages=failed,
        available_sources=present,
    )
