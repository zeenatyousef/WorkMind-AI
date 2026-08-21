from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import logging

from sqlalchemy import text
from app.core.database import engine
from app.core.config import settings
import app.models

# Setup structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("ai_second_brain")

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Set CORS middleware
# In a real environment, we would constrain origins, but for local MVP development, allow all.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global Exception Handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Global unhandled error occurred: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please try again later."}
    )

@app.on_event("startup")
async def startup_event():
    # Register dynamic PL/pgSQL cosine similarity function if pgvector is not available
    try:
        async with engine.begin() as conn:
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION cosine_similarity(a double precision[], b double precision[])
                RETURNS double precision AS $$
                DECLARE
                    s double precision := 0;
                    na double precision := 0;
                    nb double precision := 0;
                    i integer;
                BEGIN
                    IF array_length(a, 1) != array_length(b, 1) THEN
                        RETURN 0;
                    END IF;
                    FOR i IN 1..array_length(a, 1) LOOP
                        s := s + a[i] * b[i];
                        na := na + a[i] * a[i];
                        nb := nb + b[i] * b[i];
                    END LOOP;
                    IF na = 0 OR nb = 0 THEN
                        RETURN 0;
                    END IF;
                    RETURN s / (sqrt(na) * sqrt(nb));
                END;
                $$ LANGUAGE plpgsql IMMUTABLE;
            """))
            logger.info("Successfully registered cosine_similarity PL/pgSQL database function.")
    except Exception as e:
        logger.error(f"Failed to register cosine_similarity function during startup: {e}")

# Root endpoint
@app.get("/")
async def root():
    return {
        "message": "Welcome to AI Second Brain API Server",
        "version": "1.0.0",
        "docs_url": "/docs"
    }

# Register Routers
from app.api.v1.api import api_router
app.include_router(api_router, prefix=settings.API_V1_STR)
