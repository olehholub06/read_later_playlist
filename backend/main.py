from fastapi import FastAPI, BackgroundTasks, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from typing import List
import os

from database import engine, Base, get_db
import models
import schemas
from services import process_video_task
from auth import get_current_user, get_password_hash, verify_password, create_access_token, get_admin_user

# Create DB tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Read Later Playlist API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Auth Routes
@app.post("/api/register", response_model=schemas.UserResponse)
def register(user: schemas.UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(models.User).filter(models.User.username == user.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Username already registered")
    hashed_password = get_password_hash(user.password)
    
    is_admin = False
    if user.username.lower() == 'admin':
        is_admin = True
        
    new_user = models.User(username=user.username, hashed_password=hashed_password, is_admin=is_admin)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.post("/api/login", response_model=schemas.LoginResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer", "is_admin": user.is_admin}

# API Routes
@app.post("/api/videos", response_model=schemas.VideoResponse)
def add_video(video_in: schemas.VideoCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    video = models.Video(url=video_in.url, user_id=current_user.id)
    db.add(video)
    db.commit()
    db.refresh(video)
    
    background_tasks.add_task(process_video_task, video.id)
    return video

@app.get("/api/videos", response_model=List[schemas.VideoResponse])
def get_videos(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.Video).filter(models.Video.user_id == current_user.id).order_by(models.Video.created_at.desc()).all()

@app.put("/api/videos/{video_id}/favorite", response_model=schemas.VideoResponse)
def toggle_favorite(video_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    video = db.query(models.Video).filter(models.Video.id == video_id, models.Video.user_id == current_user.id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    video.is_favorite = not video.is_favorite
    db.commit()
    db.refresh(video)
    return video

@app.delete("/api/videos/{video_id}")
def delete_video(video_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    video = db.query(models.Video).filter(models.Video.id == video_id, models.Video.user_id == current_user.id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    db.delete(video)
    db.commit()
    return {"status": "success"}

# Admin Routes
@app.get("/api/admin/users", response_model=List[schemas.UserResponse])
def get_all_users(db: Session = Depends(get_db), admin_user: models.User = Depends(get_admin_user)):
    return db.query(models.User).all()

@app.get("/api/admin/videos", response_model=List[schemas.VideoResponse])
def get_all_videos(db: Session = Depends(get_db), admin_user: models.User = Depends(get_admin_user)):
    return db.query(models.Video).order_by(models.Video.created_at.desc()).all()

@app.delete("/api/admin/users/{user_id}")
def admin_delete_user(user_id: int, db: Session = Depends(get_db), admin_user: models.User = Depends(get_admin_user)):
    user_to_delete = db.query(models.User).filter(models.User.id == user_id).first()
    if not user_to_delete:
        raise HTTPException(status_code=404, detail="User not found")
    if user_to_delete.id == admin_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    
    db.delete(user_to_delete)
    db.commit()
    return {"status": "success"}

@app.delete("/api/admin/videos/{video_id}")
def admin_delete_video(video_id: int, db: Session = Depends(get_db), admin_user: models.User = Depends(get_admin_user)):
    video = db.query(models.Video).filter(models.Video.id == video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    db.delete(video)
    db.commit()
    return {"status": "success"}


# Mount Frontend
frontend_dir = os.path.join(os.path.dirname(__file__), "..", "frontend")
os.makedirs(frontend_dir, exist_ok=True)
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
