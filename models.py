from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import enum

class UserRole(str, enum.Enum):
    admin = "admin"
    client = "client"

class PlanType(str, enum.Enum):
    free = "free"
    basic = "basic"
    pro = "pro"
    enterprise = "enterprise"

class PaymentStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    cancelled = "cancelled"

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(200), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    cpf = Column(String(14), nullable=True, default="")
    role = Column(SQLEnum(UserRole), default=UserRole.client)
    plan_id = Column(Integer, ForeignKey("plans.id"), nullable=True)
    credits = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    terms_accepted = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    analyses = relationship("Analysis", back_populates="user")
    payments = relationship("Payment", back_populates="user")
    plan = relationship("Plan", back_populates="users")

class Plan(Base):
    __tablename__ = "plans"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    type = Column(SQLEnum(PlanType), unique=True)
    price = Column(Float, default=0.0)
    credits_per_month = Column(Integer, default=5)
    max_analyses = Column(Integer, default=5)
    features = Column(Text, default="")
    is_active = Column(Boolean, default=True)
    users = relationship("User", back_populates="plan")

class Analysis(Base):
    __tablename__ = "analyses"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    platform = Column(String(50), nullable=False)
    username = Column(String(200), nullable=False)
    display_name = Column(String(200), default="")
    profile_pic = Column(String(500), default="")
    followers = Column(Integer, default=0)
    following = Column(Integer, default=0)
    posts_count = Column(Integer, default=0)
    bio = Column(Text, default="")
    is_verified = Column(Boolean, default=False)
    is_private = Column(Boolean, default=False)
    engagement_rate = Column(Float, default=0.0)
    raw_data = Column(Text, default="{}")
    ai_report = Column(Text, default="")
    anomalies = Column(Text, default="[]")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    user = relationship("User", back_populates="analyses")

class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    plan_id = Column(Integer, ForeignKey("plans.id"))
    amount = Column(Float, nullable=False)
    status = Column(SQLEnum(PaymentStatus), default=PaymentStatus.pending)
    pix_qr_code = Column(Text, default="")
    pix_qr_base64 = Column(Text, default="")
    pix_copy_paste = Column(Text, default="")
    mp_payment_id = Column(String(200), default="")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    user = relationship("User", back_populates="payments")
