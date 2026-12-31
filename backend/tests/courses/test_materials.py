"""SM-02 资料解析规则的自建样例测试（NFR-UPL-01）。"""

from app.materials.parse import (
    MAX_BYTES,
    MAX_PAGES,
    MAX_SLIDES,
    MaterialFile,
    ProcessingStatus,
    classify_material,
)


def make(**overrides) -> MaterialFile:
    defaults = dict(
        name="讲义.pdf",
        kind="pdf",
        size_bytes=1024,
        page_count=5,
        text_locations=tuple(range(1, 6)),
    )
    defaults.update(overrides)
    return MaterialFile(**defaults)


def test_valid_pdf_all_pages_completed():
    outcome = classify_material(make())

    assert outcome.status is ProcessingStatus.COMPLETED
    assert outcome.warnings == ()
    assert outcome.failed_pages == ()
    assert outcome.available_sources == (1, 2, 3, 4, 5)
    assert outcome.reason is None


def test_valid_pptx_all_slides_completed():
    outcome = classify_material(make(kind="pptx", name="课件.pptx", text_locations=(1, 2, 3)))

    assert outcome.status is ProcessingStatus.COMPLETED
    assert outcome.available_sources == (1, 2, 3)


def test_partial_failure_is_completed_with_failed_pages():
    # 5 页里第 3、5 页无文字：部分成功，绝不能标成全部成功。
    outcome = classify_material(make(text_locations=(1, 2, 4)))

    assert outcome.status is ProcessingStatus.COMPLETED
    assert outcome.warnings == ("部分页面解析失败，已完成部分解析。",)
    assert outcome.failed_pages == (3, 5)
    assert outcome.available_sources == (1, 2, 4)


def test_no_text_fails():
    outcome = classify_material(make(text_locations=()))

    assert outcome.status is ProcessingStatus.FAILED
    assert "扫描" in outcome.reason
    assert outcome.available_sources == ()


def test_encrypted_fails():
    outcome = classify_material(make(encrypted=True))

    assert outcome.status is ProcessingStatus.FAILED
    assert "加密" in outcome.reason


def test_corrupt_fails():
    outcome = classify_material(make(corrupt=True))

    assert outcome.status is ProcessingStatus.FAILED
    assert "损坏" in outcome.reason


def test_unsupported_kind_fails():
    outcome = classify_material(make(kind="doc", name="旧版.doc"))

    assert outcome.status is ProcessingStatus.FAILED
    assert "格式" in outcome.reason


def test_over_size_fails():
    outcome = classify_material(make(size_bytes=MAX_BYTES + 1))

    assert outcome.status is ProcessingStatus.FAILED
    assert "20 MB" in outcome.reason


def test_over_pages_fails():
    outcome = classify_material(make(page_count=MAX_PAGES + 1))

    assert outcome.status is ProcessingStatus.FAILED
    assert f"{MAX_PAGES}" in outcome.reason


def test_over_slides_fails():
    outcome = classify_material(make(kind="pptx", page_count=MAX_SLIDES + 1))

    assert outcome.status is ProcessingStatus.FAILED
    assert f"{MAX_SLIDES}" in outcome.reason


def test_external_mapping_uses_camel_case():
    outcome = classify_material(make(text_locations=(1, 2, 4)))
    external = outcome.to_external()

    assert external["processingStatus"] == "completed"
    assert external["warnings"] == ["部分页面解析失败，已完成部分解析。"]
    assert external["failedPages"] == [3, 5]
    assert external["availableSources"] == [1, 2, 4]
