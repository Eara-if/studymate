from datetime import date

from experiments.review.exam_review import compare, example


def test_first_due_dates_and_remaining_retry_days():
    rows = compare()
    for row in rows.values():
        assert row["cases"] == row["beforeExam"] + row["onOrAfterExam"] == 145
        assert row["beforeExam"] == row["onEve"] + row["roomForNextDayRetry"]
    assert rows["fixed"]["onOrAfterExam"] == 50
    assert rows["clipToEve"]["onEve"] == 54
    assert rows["fixed"]["roomForNextDayRetry"] == rows["clipToEve"]["roomForNextDayRetry"] == 91
    assert rows["examAware"]["onOrAfterExam"] == 0
    assert rows["examAware"]["roomForNextDayRetry"] == 140


def test_ten_days_left_across_new_year():
    case = example()
    assert case["examCheck"]
    assert case["firstDue"] == date(2027, 1, 3)
    assert case["ifCorrect"] == date(2027, 2, 2)
    assert case["ifIncorrect"] == date(2027, 1, 4)
    assert case["newMistakeOnEve"] == date(2027, 1, 7)
