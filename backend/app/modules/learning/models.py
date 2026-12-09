from sqlalchemy import Table,Column,Uuid,Integer,SmallInteger,String,DateTime,CheckConstraint,Index,ForeignKey,func
from sqlalchemy.dialects.postgresql import JSONB
from app.db import Base

progress=Table("user_knowledge_progress",Base.metadata,Column("user_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),
    Column("knowledge_item_id",Uuid,primary_key=True),Column("semantic_revision",Integer,nullable=False),
    Column("version",Integer,nullable=False),Column("scheduler_state",JSONB,nullable=False),
    Column("scheduler_version",String(32),nullable=False),Column("next_review_at",DateTime(timezone=True),nullable=False),
    Column("updated_at",DateTime(timezone=True),nullable=False),schema="learning")
Index("ix_learning_due",progress.c.user_id,progress.c.next_review_at)
history=Table("review_history",Base.metadata,Column("user_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),Column("request_id",Uuid,primary_key=True),
    Column("knowledge_item_id",Uuid,nullable=False),Column("card_id",Uuid,nullable=False),
    Column("semantic_revision",Integer,nullable=False),Column("rating",SmallInteger,nullable=False),
    Column("reviewed_at",DateTime(timezone=True),nullable=False),Column("scheduler_version",String(32),nullable=False),
    Column("scheduler_config",JSONB,nullable=False),Column("state_before",JSONB,nullable=False),
    Column("state_after",JSONB,nullable=False),Column("card_snapshot",JSONB,nullable=False),Column("result",JSONB,nullable=False),
    CheckConstraint("rating BETWEEN 1 AND 4",name="ck_review_rating"),schema="learning")
Index("ix_review_item",history.c.user_id,history.c.knowledge_item_id,history.c.reviewed_at)

favorites=Table("favorites",Base.metadata,
    Column("user_id",Uuid,ForeignKey("identity.accounts.id",ondelete="CASCADE"),primary_key=True),
    Column("knowledge_item_id",Uuid,ForeignKey("content.knowledge_items.id",ondelete="CASCADE"),primary_key=True),
    Column("created_at",DateTime(timezone=True),nullable=False,server_default=func.now()),schema="learning")
Index("ix_review_user_time",history.c.user_id,history.c.reviewed_at)
