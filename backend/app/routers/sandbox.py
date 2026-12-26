from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app import models, schemas
from app.security import get_current_user
from app.services.sandbox_service import execute_python_sandbox


router = APIRouter(prefix="/api/sandbox", tags=["Code Sandbox"])


@router.post("/execute")
def run_python_code(
    payload: schemas.SandboxExecuteRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = execute_python_sandbox(db, payload.code, timeout_seconds=payload.timeout_seconds)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    db.add(
        models.UsageLog(
            user_id=user.id,
            endpoint="/api/sandbox/execute",
            model_id="python-sandbox",
            provider="local",
            agent_mode="coder",
            total_tokens=0,
            latency_ms=result["duration_ms"],
            status_code=200 if result["success"] else 400,
        )
    )
    db.commit()
    return result
