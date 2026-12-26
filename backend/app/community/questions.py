from fastapi import HTTPException

from ..ai.models import StudyMark
from ..ai.service import job_view, read_job


def prepare_card(db, user, form):
    origin = "成员整理"
    if form.jobId:
        job = read_job(db, user, form.jobId)
        mark = db.get(StudyMark, (job.id, form.itemId))
        if (not mark or not mark.saved_at or mark.feedback == "incorrect"
                or job_view(db, job).status != "succeeded"):
            raise HTTPException(404, "该个人题卡已不可用。")
        item = next((i for i in job.result["items"] if i["id"] == form.itemId), None)
        if not item or item.get("type", "short") != "short":
            raise HTTPException(422, "目前支持简答题或问答题卡。")
        answer = item.get("text") or "\n".join(item["answerOrPoints"])
        if (form.stem != (item.get("stem") or job.request.get("question")) or form.answer != answer):
            raise HTTPException(409, "预览与题卡不一致，请重新选择。")
        origin = "演示样例" if job.provider["name"] == "localDemo" else "AI 生成"
    return {"stem": form.stem.strip(), "answer": form.answer.strip(), "origin": origin}
