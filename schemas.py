from pydantic import BaseModel, EmailStr
from typing import Optional, List
from datetime import datetime
from models import UserRole, PlanType, PaymentStatus

class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str
    cpf: str = ""
    terms_accepted: bool = False

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: UserRole
    credits: int
    is_active: bool
    created_at: datetime
    class Config:
        from_attributes = True

class PlanOut(BaseModel):
    id: int
    name: str
    type: PlanType
    price: float
    credits_per_month: int
    max_analyses: int
    features: str
    class Config:
        from_attributes = True

class AnalysisRequest(BaseModel):
    platform: str
    username: str

class AnalysisOut(BaseModel):
    id: int
    platform: str
    username: str
    display_name: str
    profile_pic: str
    followers: int
    following: int
    posts_count: int
    bio: str
    is_verified: bool
    engagement_rate: float
    ai_report: str
    anomalies: str
    raw_data: str
    created_at: datetime
    class Config:
        from_attributes = True

class PaymentCreate(BaseModel):
    plan_id: int

class PaymentOut(BaseModel):
    id: int
    amount: float
    status: PaymentStatus
    pix_qr_base64: str
    pix_copy_paste: str
    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str
    user: UserOut
