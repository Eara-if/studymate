"""Original practice variants. The year and number identify the source, not the new item."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Exercise:
    id: str
    topic: str
    stem: str
    options: list[str]
    answer: str | list[str]
    explanation: str
    source: dict

    @property
    def kind(self):
        if not self.options:
            return "fill"
        if self.options == ["正确", "错误"]:
            return "trueFalse"
        return "multiple" if isinstance(self.answer, list) else "single"


def ds(year, number, topic, stem, options, answer, explanation):
    if year < 2018:
        # BrushUP uses the printed section name in each question's HTML anchor.
        if number <= 40:
            section = "单项选择题" if 2013 <= year <= 2016 else "单选题"
        else:
            section = "综合应用题" if year >= 2013 else "综合题"
        url = f"https://bu.cnies.org/posts/graduate-entrance/408/real/{year}-408/#题目-{number}{section}"
    else:
        url = f"https://pgcode.cn/exams/408/years/{year}/preview#question-{number}"
    return Exercise(f"ds-{year}-{number:02d}-v1", topic, stem, options, answer, explanation,
                    {"title": "408 数据结构", "year": year, "number": f"第 {number} 题", "url": url})


def physics(slug, paper, topic, stem, options, answer, explanation, number):
    year, title, url = paper
    return Exercise(f"physics-{slug}-v1", topic, stem, options, answer, explanation,
                    {"title": title, "year": year, "number": number, "url": url})
