from pydantic import BaseModel
from typing import Optional
import datetime

class UserCreate(BaseModel):
    username: str
    password: str

class UserResponse(BaseModel):
    id: int
    username: str
    is_admin: bool

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str

class LoginResponse(Token):
    is_admin: bool

class VideoCreate(BaseModel):
    url: str

class VideoResponse(BaseModel):
    id: int
    url: str
    title: str
    status: str
    text_content: Optional[str] = None
    error_message: Optional[str] = None
    is_favorite: bool
    created_at: datetime.datetime
    user_id: int

    class Config:
        from_attributes = True
