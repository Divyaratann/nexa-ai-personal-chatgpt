from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app import models, schemas
from app.security import (
    create_access_token,
    enforce_rate_limit,
    get_current_user,
    get_system_setting,
    hash_password,
    verify_password,
)


router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=schemas.AuthTokenOut, status_code=status.HTTP_201_CREATED)
def register(payload: schemas.UserRegister, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, db, "auth:register")
    allow_reg = get_system_setting(db, "allow_registration", settings.ALLOW_REGISTRATION)
    if not allow_reg:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="New registrations are currently disabled by administrator")

    email_norm = payload.email.strip().lower()
    if "@" not in email_norm or "." not in email_norm.split("@")[-1]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please enter a valid email address")

    existing = db.query(models.User).filter(models.User.email == email_norm).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists")

    user_count = db.query(models.User).count()
    assigned_role = "admin" if user_count == 0 else "user"
    default_model = get_system_setting(db, "default_model", "nexa-demo-pro") or "nexa-demo-pro"

    user = models.User(
        email=email_norm,
        username=payload.username.strip(),
        password_hash=hash_password(payload.password),
        role=assigned_role,
        preferred_language=payload.preferred_language or "en",
        default_model=str(default_model),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role)
    return schemas.AuthTokenOut(access_token=token, user=schemas.UserOut.model_validate(user))


@router.post("/login", response_model=schemas.AuthTokenOut)
def login(payload: schemas.UserLogin, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, db, "auth:login")
    email_norm = payload.email.strip().lower()
    user = db.query(models.User).filter(models.User.email == email_norm).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account has been suspended by an administrator")

    token = create_access_token(user.id, user.role)
    return schemas.AuthTokenOut(access_token=token, user=schemas.UserOut.model_validate(user))


@router.post("/logout")
def logout(_user: models.User = Depends(get_current_user)):
    return {"status": "logged_out"}


@router.get("/me", response_model=schemas.UserOut)
def get_me(user: models.User = Depends(get_current_user)):
    return schemas.UserOut.model_validate(user)


@router.put("/profile", response_model=schemas.UserOut)
def update_profile(
    payload: schemas.UserProfileUpdate,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.username is not None:
        user.username = payload.username.strip()
    if payload.preferred_language is not None:
        user.preferred_language = payload.preferred_language
    if payload.custom_instructions is not None:
        user.custom_instructions = payload.custom_instructions
    if payload.ai_personality is not None:
        user.ai_personality = payload.ai_personality
    if payload.response_style is not None:
        user.response_style = payload.response_style
    if payload.default_model is not None:
        user.default_model = payload.default_model

    db.commit()
    db.refresh(user)
    return schemas.UserOut.model_validate(user)
