from io import BytesIO

import pytest
from fpdf import FPDF
from pptx import Presentation
from pypdf import PdfWriter

from app.materials.extract import extract
from tests.courses.test_catalog import catalog


def pdf():
    doc = FPDF()
    doc.add_page()
    doc.set_font("Helvetica", size=14)
    doc.cell(text="Calculus")
    doc.add_page()
    return bytes(doc.output())


def slides():
    doc = Presentation()
    doc.slides.add_slide(doc.slide_layouts[0]).shapes.title.text = "函数"
    data = BytesIO()
    doc.save(data)
    return data.getvalue()


def test_versioned_uploads(catalog):
    c, tokens = catalog
    root = "/api/courses/demo-a-course/materials"
    body = pdf()
    v = c.post(root + "?filename=a.pdf", content=body).json()
    assert v["failedPages"] == [2] and v["availableSources"] == [1]
    assert v["processingStatus"] == "completed"
    item = root + "/" + v["materialId"]
    version = item + "/versions/" + v["materialVersionId"]
    page = version + "/pages/1"
    assert c.get(page).json()["text"] == "Calculus"
    assert c.get(version + "/pages/2").status_code == 404
    assert c.get(version + "/file").content == body
    assert c.get(page.replace("demo-a-course", "sample-course")).status_code == 404
    updated = c.post(root + "?filename=b.pptx&materialId=" + v["materialId"], content=slides()).json()
    assert updated["revision"] == 2 and updated["pageCount"] == 1
    assert len(c.get(root).json()) == 2
    assert c.get(page.replace(v["materialVersionId"], updated["materialVersionId"])).json()["text"] == "函数"
    assert c.get(page).json()["text"] == "Calculus"
    c.post("/api/session", json={"token": tokens[1]})
    assert c.get(page).status_code == c.delete(item).status_code == 404
    c.post("/api/session", json={"token": tokens[0]})
    assert c.delete(item).status_code == 200
    assert c.get(page).status_code == 404 and c.get(root).json() == []


@pytest.mark.parametrize("size,encrypted,reason", [(1, False, "文字"), (1, True, "加密"), (201, False, "200")])
def test_invalid_pdf(size, encrypted, reason):
    writer = PdfWriter()
    for _ in range(size):
        writer.add_blank_page(100, 100)
    if encrypted:
        writer.encrypt("sample")
    out = BytesIO()
    writer.write(out)
    result, pages = extract("a.pdf", out.getvalue())
    assert result["processingStatus"] == "failed" and reason in result["reason"] and not pages


def test_limits(catalog):
    c, _ = catalog
    root = "/api/courses/demo-a-course/materials?filename=a.pdf"
    assert c.post(root, content=b"corrupt").json()["processingStatus"] == "failed"
    assert c.post(root, content=b"0" * (20 * 1024 * 1024 + 1)).status_code == 413
    assert c.post(root.replace("pdf", "txt"), content=b"abc").status_code == 422
