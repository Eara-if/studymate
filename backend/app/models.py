from sqlalchemy import LargeBinary, UniqueConstraint, false, Boolean, Date, DateTime, ForeignKey, Index, Integer, JSON, String, Text, text
from sqlalchemy.orm import mapped_column

from .db import Base


class User(Base):
    __tablename__ = "users"
    id = mapped_column(String(64), primary_key=True)


class Account(Base):
    __tablename__ = "accounts"
    user_id = mapped_column(ForeignKey("users.id"), primary_key=True)
    email = mapped_column(String(320), unique=True)
    username = mapped_column(String(32), unique=True)
    nickname = mapped_column(String(32))
    recovery_digest = mapped_column(String(64))
    profile = mapped_column(JSON)
    password_hash = mapped_column(String(255), nullable=False)


class EmailLink(Base):
    __tablename__ = "email_links"
    digest = mapped_column(String(64), primary_key=True)
    email = mapped_column(String(320), nullable=False)
    purpose = mapped_column(String(16), nullable=False)
    expires_at = mapped_column(DateTime(timezone=True), nullable=False)


class LoginSession(Base):
    __tablename__ = "sessions"
    digest = mapped_column(String(64), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)
    expires_at = mapped_column(DateTime(timezone=True), nullable=False)


class Enrollment(Base):
    __tablename__ = "enrollments"
    user_id = mapped_column(ForeignKey("users.id"), primary_key=True)
    course_id = mapped_column(ForeignKey("courses.id"), primary_key=True)


class Course(Base):
    archived = mapped_column(Boolean, nullable=False, server_default=false())
    __tablename__ = "courses"
    id = mapped_column(String(64), primary_key=True)
    title = mapped_column(String(200), nullable=False)
    owner_id = mapped_column(ForeignKey("users.id"))


class Material(Base):
    __tablename__ = "materials"
    id = mapped_column(String(64), primary_key=True)
    course_id = mapped_column(ForeignKey("courses.id"), nullable=False)
    owner_id = mapped_column(ForeignKey("users.id"), nullable=False)
    filename = mapped_column(String(200), nullable=False)
    content = mapped_column(Text, nullable=False)


class MaterialVersion(Base):
    __tablename__ = "material_versions"
    __table_args__ = (UniqueConstraint("material_id", "revision", name="uq_material_revision"),)
    id = mapped_column(String(64), primary_key=True)
    material_id = mapped_column(ForeignKey("materials.id"), nullable=False)
    revision = mapped_column(Integer, nullable=False)
    filename = mapped_column(String(200), nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)
    original = mapped_column(LargeBinary, nullable=False)
    pages = mapped_column(JSON, nullable=False)
    outcome = mapped_column(JSON, nullable=False)


class Practice(Base):
    __tablename__ = "practices"
    id = mapped_column(String(64), primary_key=True)
    course_id = mapped_column(ForeignKey("courses.id"), nullable=False)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)


class QuestionVersion(Base):
    prompt = mapped_column(JSON, nullable=True)
    __tablename__ = "question_versions"
    # NULL means this is an original version, whose own id identifies the question.
    root_version_id = mapped_column(String(64), nullable=True)
    id = mapped_column(String(64), primary_key=True)
    course_id = mapped_column(ForeignKey("courses.id"), nullable=False)
    knowledge_point = mapped_column(String(128), nullable=False)
    kind = mapped_column(String(24), nullable=False)
    verification = mapped_column(String(24), nullable=False)
    answer = mapped_column(JSON, nullable=False)

    @property
    def question_key(self):
        return self.root_version_id or self.id


class PracticeItem(Base):
    __tablename__ = "practice_items"
    practice_id = mapped_column(ForeignKey("practices.id"), primary_key=True)
    question_id = mapped_column(ForeignKey("question_versions.id"), primary_key=True)


class Attempt(Base):
    __tablename__ = "attempts"
    id = mapped_column(String(64), primary_key=True)
    practice_id = mapped_column(ForeignKey("practices.id"), nullable=False)
    question_id = mapped_column(ForeignKey("question_versions.id"), nullable=False)
    redo_of = mapped_column(ForeignKey("attempts.id"))
    answer = mapped_column(JSON)
    skipped = mapped_column(Boolean, nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class Grade(Base):
    __tablename__ = "grades"
    attempt_id = mapped_column(ForeignKey("attempts.id"), primary_key=True)
    revision = mapped_column(Integer, primary_key=True)
    category = mapped_column(String(24), nullable=False)
    score = mapped_column(Integer)
    maximum = mapped_column(Integer)


class Receipt(Base):
    __tablename__ = "receipts"
    user_id = mapped_column(ForeignKey("users.id"), primary_key=True)
    submission_id = mapped_column(String(128), primary_key=True)
    digest = mapped_column(String(64), nullable=False)
    result = mapped_column(JSON, nullable=False)


class ReviewTask(Base):
    __tablename__ = "review_tasks"
    id = mapped_column(String(64), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)
    course_id = mapped_column(ForeignKey("courses.id"), nullable=False)
    knowledge_point = mapped_column(String(128), nullable=False)
    original_due = mapped_column(Date, nullable=False)
    due = mapped_column(Date, nullable=False)
    exam_state = mapped_column(String(8))  # NULL = regular, check = accelerated, passed = back to regular
    status = mapped_column(String(24), nullable=False)
    streak = mapped_column(Integer, nullable=False)
    completion_attempt = mapped_column(ForeignKey('attempts.id'), unique=True)
    __table_args__ = (
        Index("one_open_review", "user_id", "course_id", "knowledge_point", unique=True,
              postgresql_where=text("status = 'open'"), sqlite_where=text("status = 'open'")),
    )


class Mistake(Base):
    __tablename__ = "mistakes"
    attempt_id = mapped_column(ForeignKey("attempts.id"), primary_key=True)
    review_id = mapped_column(ForeignKey("review_tasks.id"), nullable=False)


class Event(Base):
    __tablename__ = "learning_events"
    id = mapped_column(Integer, primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)
    course_id = mapped_column(ForeignKey("courses.id"), nullable=False)
    kind = mapped_column(String(32), nullable=False)
    occurred_at = mapped_column(DateTime(timezone=True), nullable=False)
    payload = mapped_column(JSON, nullable=False)


class CommunityProfile(Base):
    __tablename__ = "community_profiles"
    user_id = mapped_column(ForeignKey("users.id"), primary_key=True)
    enabled = mapped_column(Boolean, nullable=False)
    nickname = mapped_column(String(30), nullable=False)
    share = mapped_column(Boolean, nullable=False)
    comment = mapped_column(Boolean, nullable=False)
    ranking = mapped_column(Boolean, nullable=False)


class Circle(Base):
    __tablename__ = "circles"
    id = mapped_column(String(32), primary_key=True)
    owner_id = mapped_column(ForeignKey("users.id"), nullable=False)
    name = mapped_column(String(48), nullable=False)
    slug = mapped_column(String(192), nullable=False, unique=True)
    intro = mapped_column(String(300), nullable=False)
    tags = mapped_column(JSON, nullable=False)
    notice = mapped_column(String(300), nullable=False)
    question = mapped_column(String(120), nullable=False)
    answers = mapped_column(JSON, nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class CircleMember(Base):
    __tablename__ = "circle_members"
    circle_id = mapped_column(ForeignKey("circles.id"), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), primary_key=True)
    alias_id = mapped_column(String(32), nullable=False, unique=True)
    status = mapped_column(String(12), nullable=False)
    attempts = mapped_column(Integer, nullable=False, default=0)
    retry_at = mapped_column(DateTime(timezone=True))


class Discussion(Base):
    __tablename__ = "discussion_posts"
    __table_args__ = (UniqueConstraint("user_id", "submission_id", name="uq_discussion_submission"),)
    id = mapped_column(String(64), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)
    submission_id = mapped_column(String(64), nullable=False)
    parent_id = mapped_column(ForeignKey("discussion_posts.id"))
    circle_id = mapped_column(String(32), index=True)
    details = mapped_column(JSON)
    course_id = mapped_column(String(64))
    title = mapped_column(String(100))
    fingerprint = mapped_column(String(64))
    review_reason = mapped_column(String(300))
    nickname = mapped_column(String(30), nullable=False)
    text = mapped_column(Text, nullable=False)
    status = mapped_column(String(20), nullable=False)
    licensed = mapped_column(Boolean, nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class CommunityFile(Base):
    __tablename__ = "community_files"
    id = mapped_column(String(32), primary_key=True)
    post_id = mapped_column(ForeignKey("discussion_posts.id"), nullable=False, index=True)
    path = mapped_column(String(300), nullable=False)
    size = mapped_column(Integer, nullable=False)
    content = mapped_column(LargeBinary, nullable=False, deferred=True)


class CommunityReviewer(Base):
    __tablename__ = "community_reviewers"
    user_id = mapped_column(ForeignKey("accounts.user_id"), primary_key=True)


class CircleDecision(Base):
    __tablename__ = "circle_decisions"
    id = mapped_column(String(32), primary_key=True)
    post_id = mapped_column(ForeignKey("discussion_posts.id"), nullable=False)
    reviewer_id = mapped_column(ForeignKey("users.id"), nullable=False)
    decision = mapped_column(String(16), nullable=False)
    reason = mapped_column(String(300), nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class CommunityReview(Base):
    __tablename__ = "community_reviews"
    id = mapped_column(String(32), primary_key=True)
    post_id = mapped_column(ForeignKey("discussion_posts.id"), nullable=False)
    reviewer_id = mapped_column(ForeignKey("accounts.user_id"), nullable=False)
    decision = mapped_column(String(16), nullable=False)
    reason = mapped_column(String(300), nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class Contribution(Base):
    __tablename__ = "contributions"
    post_id = mapped_column(ForeignKey("discussion_posts.id"), primary_key=True)
    delta = mapped_column(Integer, primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class QuestionCheck(Base):
    __tablename__ = "question_checks"
    post_id = mapped_column(ForeignKey("discussion_posts.id"), primary_key=True)
    reviewer_id = mapped_column(ForeignKey("accounts.user_id"), primary_key=True)
    checked_at = mapped_column(DateTime(timezone=True), nullable=False)


class FeedbackFlag(Base):
    __tablename__ = "discussion_flags"
    reason = mapped_column(String(300))
    resolved = mapped_column(Boolean, nullable=False, server_default=false())
    post_id = mapped_column(ForeignKey("discussion_posts.id"), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), primary_key=True)

class PlanExam(Base):
    __tablename__ = "plan_exams"
    user_id = mapped_column(ForeignKey("users.id"), primary_key=True)
    course_id = mapped_column(ForeignKey("courses.id"), primary_key=True)
    exam_date = mapped_column(Date, nullable=False)


class PlanDraftRow(Base):
    __tablename__ = "plan_drafts"
    id = mapped_column(String(32), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)
    course_id = mapped_column(ForeignKey("courses.id"), nullable=False)
    payload = mapped_column(JSON, nullable=False)


class PlanVersionRow(Base):
    """The latest confirmed version per learner and course is active."""
    __tablename__ = "plan_versions"
    __table_args__ = (UniqueConstraint("user_id", "course_id", "submission_id"),
                      Index("ix_plan_active", "user_id", "course_id", "id"))
    id = mapped_column(Integer, primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)
    course_id = mapped_column(ForeignKey("courses.id"), nullable=False)
    draft_id = mapped_column(ForeignKey("plan_drafts.id"), nullable=False, unique=True)
    submission_id = mapped_column(String(256), nullable=False)
    confirmed_at = mapped_column(DateTime(timezone=True), nullable=False)


class PlanCheck(Base):
    __tablename__ = "plan_checks"
    version_id = mapped_column(ForeignKey("plan_versions.id"), primary_key=True)
    position = mapped_column(Integer, primary_key=True)
    studied_on = mapped_column(Date, nullable=False)


class CompanionVisit(Base):
    __tablename__ = "companion_visits"
    user_id = mapped_column(ForeignKey("users.id"), primary_key=True)
    last_day = mapped_column(Date, nullable=False)


class SnapshotRow(Base):
    __tablename__ = "weekly_report_snapshots"
    __table_args__ = (
        UniqueConstraint("user_id", "course_id", "week_start", "version"),
    )

    id = mapped_column(String(32), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)
    course_id = mapped_column(ForeignKey("courses.id"), nullable=False)
    week_start = mapped_column(Date, nullable=False)
    version = mapped_column(Integer, nullable=False)
    payload = mapped_column(JSON, nullable=False)
