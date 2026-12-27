from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, DateTime, JSON, Float, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime
from app.database.database import Base

class Institution(Base):
    __tablename__ = "institutions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    code = Column(String, unique=True, nullable=False, index=True)
    domain = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    users = relationship("User", back_populates="institution")
    groups = relationship("ProjectGroup", back_populates="institution")
    invitations = relationship("InstitutionInvitation", back_populates="institution")

class InstitutionInvitation(Base):
    __tablename__ = "institution_invitations"

    id = Column(Integer, primary_key=True, index=True)
    token_hash = Column(String, unique=True, index=True, nullable=False)
    institution_id = Column(Integer, ForeignKey("institutions.id"), nullable=False)
    group_id = Column(Integer, ForeignKey("project_groups.id"), nullable=True)
    role = Column(String, default="student", nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    max_uses = Column(Integer, default=1)
    used_count = Column(Integer, default=0)
    is_revoked = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    institution = relationship("Institution", back_populates="invitations")
    group = relationship("ProjectGroup")
    created_by = relationship("User", foreign_keys=[created_by_id])

class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String, nullable=False, index=True)
    target_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    actor = relationship("User", foreign_keys=[actor_id])
    target_user = relationship("User", foreign_keys=[target_user_id])

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    role = Column(String, default="lecturer") # lecturer | student | admin
    full_name = Column(String, nullable=True)
    department = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Phase 11: Institution & Admin Approval
    institution_id = Column(Integer, ForeignKey("institutions.id"), nullable=True)
    approval_status = Column(String, default="APPROVED") # APPROVED | PENDING | REJECTED
    approval_reason = Column(Text, nullable=True)
    applied_at = Column(DateTime, nullable=True)
    decided_at = Column(DateTime, nullable=True)
    decided_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    institution = relationship("Institution", back_populates="users")
    decided_by = relationship("User", foreign_keys=[decided_by_id], remote_side="User.id")
    reviews = relationship("Review", back_populates="reviewer", foreign_keys="Review.reviewer_id")
    rules = relationship("Rule", back_populates="author")
    submissions = relationship("Submission", back_populates="student")
    project_groups_taught = relationship("ProjectGroup", back_populates="lecturer", foreign_keys="ProjectGroup.lecturer_id")
    group_memberships = relationship("ProjectGroupMember", back_populates="student", foreign_keys="ProjectGroupMember.student_id")

class AcademicClass(Base):
    __tablename__ = "academic_classes"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    department = Column(String, nullable=True)
    academic_year = Column(String, nullable=True)
    lecturer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    institution_id = Column(Integer, ForeignKey("institutions.id"), nullable=True)
    template_id = Column(Integer, ForeignKey("documents.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    lecturer = relationship("User", foreign_keys=[lecturer_id])
    template = relationship("Document", foreign_keys=[template_id])
    teams = relationship("ProjectGroup", back_populates="academic_class")


class ProjectGroup(Base):
    __tablename__ = "project_groups"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    description = Column(Text, nullable=True)
    academic_year = Column(String, nullable=True)
    department = Column(String, nullable=True)
    lecturer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    institution_id = Column(Integer, ForeignKey("institutions.id"), nullable=True)
    class_id = Column(Integer, ForeignKey("academic_classes.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    institution = relationship("Institution", back_populates="groups")
    academic_class = relationship("AcademicClass", back_populates="teams")
    lecturer = relationship("User", back_populates="project_groups_taught", foreign_keys=[lecturer_id])
    members = relationship("ProjectGroupMember", back_populates="group", cascade="all, delete-orphan")
    submissions = relationship("Submission", back_populates="project_group")
    reviews = relationship("Review", back_populates="project_group")

class ProjectGroupMember(Base):
    __tablename__ = "project_group_members"
    __table_args__ = (
        UniqueConstraint("group_id", "student_id", name="uq_group_student"),
    )

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("project_groups.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    assigned_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    assigned_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)

    group = relationship("ProjectGroup", back_populates="members")
    student = relationship("User", back_populates="group_memberships", foreign_keys=[student_id])
    assigned_by = relationship("User", foreign_keys=[assigned_by_id])

class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("student_id", "title", "version", name="uq_submission_student_title_version"),
    )

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=True)
    project_group_id = Column(Integer, ForeignKey("project_groups.id"), nullable=True)
    title = Column(String, default="Student Academic Report")
    filename = Column(String, nullable=False)
    version = Column(Integer, default=1)
    status = Column(String, default="SUBMITTED") # SUBMITTED | ANALYZING | LECTURER_REVIEW | PUBLISHED | REVISION_REQUESTED
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    file_path = Column(String, nullable=False)

    student = relationship("User", back_populates="submissions")
    document = relationship("Document", foreign_keys=[document_id])
    project_group = relationship("ProjectGroup", back_populates="submissions")
    reviews = relationship("Review", back_populates="submission")

class Rule(Base):
    __tablename__ = "rules"

    id = Column(Integer, primary_key=True, index=True)
    author_id = Column(Integer, ForeignKey("users.id"))
    title = Column(String, index=True)
    description = Column(Text, nullable=True)
    file_path = Column(String, nullable=True)
    raw_text = Column(Text, nullable=True)
    version = Column(String, default="1.0")
    is_demo = Column(Boolean, default=False)
    is_archived = Column(Boolean, default=False)
    institution_id = Column(Integer, ForeignKey("institutions.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    author = relationship("User", back_populates="rules")
    policy_snapshots = relationship("PolicySnapshot", back_populates="rule")
    reviews = relationship("Review", back_populates="rule")

class Policy(Base):
    __tablename__ = "policies"

    id = Column(Integer, primary_key=True, index=True)
    review_id = Column(Integer, nullable=True)
    template_id = Column(Integer, ForeignKey("documents.id"), nullable=True)
    code = Column(String, nullable=True)
    target = Column(String, nullable=True)
    requirement = Column(Text, nullable=True)
    constraints = Column(JSON, nullable=True)
    obligation = Column(String, default="MANDATORY")
    source = Column(String, default="LECTURER")
    status = Column(String, default="ACTIVE")
    created_at = Column(DateTime, default=datetime.utcnow)

    template = relationship("Document", foreign_keys=[template_id])

class PolicySnapshot(Base):
    __tablename__ = "policy_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    rule_id = Column(Integer, ForeignKey("rules.id"))
    name = Column(String)
    agent_prompts = Column(JSON) # prompts per agent
    checklists = Column(JSON) # list of criteria
    scoring_weights = Column(JSON) # format, content, innovation, consistency weights
    required_sections = Column(JSON)
    format_rules = Column(JSON)
    figure_rules = Column(JSON, nullable=True)
    table_rules = Column(JSON, nullable=True)
    reference_rules = Column(JSON, nullable=True)
    review_scope = Column(JSON, nullable=True) # FR-11 analyzer activation list
    inferred = Column(Boolean, default=False) # FR-07 template-derived policies
    created_at = Column(DateTime, default=datetime.utcnow)

    rule = relationship("Rule", back_populates="policy_snapshots")
    reviews = relationship("Review", back_populates="policy_snapshot")

class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, index=True)
    content_type = Column(String)
    upload_date = Column(DateTime, default=datetime.utcnow)
    storage_path = Column(String)
    document_type = Column(String, default="STUDENT_PAPER") # STUDENT_PAPER, RULE_SPEC, TEMPLATE
    file_size_bytes = Column(Integer, default=0)
    parsed_json = Column(JSON, nullable=True)
    uploaded_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    is_demo = Column(Boolean, default=False)
    is_archived = Column(Boolean, default=False)
    institution_id = Column(Integer, ForeignKey("institutions.id"), nullable=True)

    uploaded_by = relationship("User", foreign_keys=[uploaded_by_id])
    reviews = relationship("Review", back_populates="document")

class Review(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id"))
    document_id = Column(Integer, ForeignKey("documents.id"))
    rule_id = Column(Integer, ForeignKey("rules.id"), nullable=True)
    submission_id = Column(Integer, ForeignKey("submissions.id"), nullable=True)
    policy_snapshot_id = Column(Integer, ForeignKey("policy_snapshots.id"), nullable=True)
    project_group_id = Column(Integer, ForeignKey("project_groups.id"), nullable=True)
    
    title = Column(String, default="Academic Document Review")
    student_name = Column(String, default="Student Submission")
    student_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    department = Column(String, default="Computer Science & Engineering")
    version = Column(Integer, default=1)
    submission_version = Column(Integer, default=1)  # student submission version under review
    status = Column(String, default="SUBMITTED")  # PRD §13 review states
    current_stage = Column(String, default="adaptive_policy")
    
    overall_score = Column(Float, nullable=True)
    format_score = Column(Float, nullable=True)
    content_score = Column(Float, nullable=True)
    innovation_score = Column(Float, nullable=True)
    consistency_score = Column(Float, nullable=True)
    confidence_score = Column(Float, nullable=True)
    
    routing_decision = Column(String, nullable=True) # AUTOMATIC | LECTURER_REVIEW
    is_published = Column(Boolean, default=False)
    published_at = Column(DateTime, nullable=True)
    lecturer_notes = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)
    # Per-analyzer outcome so partial failures remain visible (NFR-02)
    analyzer_status = Column(JSON, nullable=True)
    ai_availability = Column(JSON, nullable=True)
    project_summary = Column(JSON, nullable=True)
    document_stats = Column(JSON, nullable=True)
    analysis_warnings = Column(JSON, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    reviewer = relationship("User", back_populates="reviews", foreign_keys=[reviewer_id])
    student = relationship("User", foreign_keys=[student_id])
    document = relationship("Document", back_populates="reviews")
    rule = relationship("Rule", back_populates="reviews")
    submission = relationship("Submission", back_populates="reviews")
    project_group = relationship("ProjectGroup", back_populates="reviews")
    policy_snapshot = relationship("PolicySnapshot", back_populates="reviews")
    findings = relationship("Finding", back_populates="review", cascade="all, delete-orphan")
    decisions = relationship("Decision", back_populates="review", cascade="all, delete-orphan")

class Finding(Base):
    __tablename__ = "findings"

    id = Column(Integer, primary_key=True, index=True)
    review_id = Column(Integer, ForeignKey("reviews.id"))
    agent = Column(String, default="format") # format | structure | figures | tables | references | content | innovation | integrity
    finding_code = Column(String, nullable=True) # F-01, F-02...
    title = Column(String, nullable=True)
    category = Column(String, default="FORMATTING") # PRD FR-15 category
    claim_type = Column(String, nullable=True) # PRD FR-15 claim classification
    severity = Column(String, default="MINOR") # CRITICAL | MAJOR | MINOR | INFO
    claim = Column(Text)
    quote = Column(Text, nullable=True)
    location = Column(JSON, nullable=True)
    location_page = Column(Integer, nullable=True)
    location_section = Column(String, nullable=True)
    node_id = Column(String, nullable=True)
    char_start = Column(Integer, nullable=True)
    char_end = Column(Integer, nullable=True)
    bounding_box = Column(JSON, nullable=True)
    span_verified = Column(Boolean, nullable=True)
    status = Column(String, default="DETECTED") # PRD §14 finding status
    authority = Column(String, default="LECTURER") # AUTOMATIC | QUALIFIED_AI | LECTURER
    sufficiency = Column(String, nullable=True) # SUFFICIENT | INSUFFICIENT
    decision = Column(String, nullable=True) # PRD FR-16 routing outcome
    recommendation = Column(Text, nullable=True)
    policy_id = Column(String, nullable=True)
    evidence_sufficient = Column(Boolean, default=True)
    confidence = Column(Float, default=1.0)
    analysis_version = Column(Integer, default=1)
    is_current = Column(Boolean, default=True)
    reason = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    review = relationship("Review", back_populates="findings")
    evidence = relationship("Evidence", back_populates="finding", cascade="all, delete-orphan")
    lecturer_feedbacks = relationship("LecturerFeedback", back_populates="finding", cascade="all, delete-orphan")

class Evidence(Base):
    __tablename__ = "evidence"

    id = Column(Integer, primary_key=True, index=True)
    finding_id = Column(Integer, ForeignKey("findings.id"))
    source = Column(String, nullable=True)
    location = Column(JSON, nullable=True)
    observation = Column(Text, nullable=True)
    value = Column(String, nullable=True)
    method = Column(String, default="document_parser")
    extraction_method = Column(String, default="document_parser")
    confidence = Column(Float, default=1.0)
    policy_id = Column(String, nullable=True)
    quote = Column(Text, nullable=True)
    page_number = Column(Integer, nullable=True)
    section_name = Column(String, nullable=True)
    node_id = Column(String, nullable=True)
    char_start = Column(Integer, nullable=True)
    char_end = Column(Integer, nullable=True)
    bounding_box = Column(JSON, nullable=True)
    span_verified = Column(Boolean, nullable=True)
    relevance_score = Column(Float, default=1.0)
    verification_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    finding = relationship("Finding", back_populates="evidence")

class LecturerFeedback(Base):
    __tablename__ = "lecturer_feedbacks"

    id = Column(Integer, primary_key=True, index=True)
    finding_id = Column(Integer, ForeignKey("findings.id"))
    reviewer_id = Column(Integer, ForeignKey("users.id"), default=1)
    action = Column(String) # APPROVE | REJECT | MODIFY | COMMENT
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    finding = relationship("Finding", back_populates="lecturer_feedbacks")

class Decision(Base):
    __tablename__ = "decisions"

    id = Column(Integer, primary_key=True, index=True)
    review_id = Column(Integer, ForeignKey("reviews.id"))
    lecturer_id = Column(Integer, ForeignKey("users.id"))
    action = Column(String) # accept | flag | override
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    review = relationship("Review", back_populates="decisions")
