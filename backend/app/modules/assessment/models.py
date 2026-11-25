from sqlalchemy import Table,Column,Uuid,String,SmallInteger,Integer,DateTime,ForeignKey,CheckConstraint,Index,Boolean,Text,func,text
from sqlalchemy.dialects.postgresql import JSONB
from app.db import Base

sessions=Table("sessions",Base.metadata,Column("id",Uuid,primary_key=True),
    Column("user_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),
    Column("mode",String(16),nullable=False),Column("status",String(16),nullable=False),
    Column("subject",String(64),nullable=False),Column("grade",SmallInteger,nullable=False),
    Column("topic",String(96)),Column("questions",JSONB,nullable=False),
    Column("answers",JSONB,nullable=False),Column("version",Integer,nullable=False),
    Column("created_at",DateTime(timezone=True),nullable=False,server_default=func.now()),
    Column("finished_at",DateTime(timezone=True)),Column("score",SmallInteger),
    CheckConstraint("mode IN ('training','exam')",name="ck_assessment_mode"),
    CheckConstraint("status IN ('active','completed','abandoned')",name="ck_assessment_status"),
    CheckConstraint("grade BETWEEN 5 AND 11",name="ck_assessment_grade"),
    schema="assessment")
Index("uq_assessment_active",sessions.c.user_id,sessions.c.mode,unique=True,postgresql_where=text("status='active'"))
Index("ix_assessment_user_time",sessions.c.user_id,sessions.c.created_at)
attempts=Table("attempts",Base.metadata,Column("id",Uuid,primary_key=True),
    Column("session_id",Uuid,ForeignKey("assessment.sessions.id",ondelete="CASCADE"),nullable=False),
    Column("user_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),nullable=False),
    Column("knowledge_item_id",Uuid,ForeignKey("content.knowledge_items.id"),nullable=False),
    Column("semantic_revision",Integer,nullable=False),Column("mode",String(16),nullable=False),
    Column("subject",String(64),nullable=False),Column("grade",SmallInteger,nullable=False),
    Column("topic",String(96)),Column("question",JSONB,nullable=False),
    Column("selected_index",SmallInteger,nullable=False),Column("correct",Boolean,nullable=False),
    Column("answered_at",DateTime(timezone=True),nullable=False,server_default=func.now()),
    CheckConstraint("selected_index BETWEEN 0 AND 3",name="ck_attempt_selected"),
    schema="assessment")
Index("ix_attempt_user_item_time",attempts.c.user_id,attempts.c.knowledge_item_id,attempts.c.answered_at)
Index("ix_attempt_user_time",attempts.c.user_id,attempts.c.answered_at)

reports=Table("question_reports",Base.metadata,
    Column("attempt_id",Uuid,ForeignKey("assessment.attempts.id",ondelete="CASCADE"),primary_key=True),
    Column("reason",String(32),nullable=False),
    Column("comment",Text,nullable=False),
    Column("status",String(16),nullable=False,server_default="open"),
    Column("created_at",DateTime(timezone=True),nullable=False,server_default=func.now()),
    Column("resolved_at",DateTime(timezone=True)),
    Column("resolved_by",Uuid,ForeignKey("identity.accounts.id",ondelete="SET NULL")),
    Column("resolution",Text),
    CheckConstraint("reason IN ('wrong_answer','ambiguous','other')",name="ck_question_report_reason"),
    CheckConstraint("status IN ('open','resolved','rejected')",name="ck_question_report_status"),
    CheckConstraint("length(comment)<=1000",name="ck_question_report_comment"),
    schema="assessment")
Index("ix_question_reports_status_time",reports.c.status,reports.c.created_at)
