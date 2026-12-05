
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings

# Import route modules
from app.routes.health import router as health_router
from app.routes.resume import router as resume_router
from app.routes.analysis import router as analysis_router
from app.routes.chat import router as chat_router
from app.routes.resume_builder import router as resume_builder_router
from app.services.history_store import history_store
from app.services.chat_store import chat_store
import logging


# Initialize FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG
)



# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.FRONTEND_URL,
        "https://hire-sense-ai-rho.vercel.app",
    ],
    allow_origin_regex=(
        r"^https://hire-sense-[a-z0-9-]+-arunrajas-projects-ba828af4\.vercel\.app$"
    ),
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)



# Register API routers
app.include_router(health_router)
app.include_router(resume_router)
app.include_router(analysis_router)
app.include_router(chat_router)
app.include_router(resume_builder_router)


@app.on_event("startup")
def initialize_analysis_history():
    try:
        history_store.initialize()
        chat_store.initialize()
    except Exception:
        logging.getLogger(__name__).exception(
            "Analysis history database initialization failed"
        )


# Root endpoint
@app.get("/")
def root():
    return {
        "message": "Welcome to HireSense AI API",
        "status": "running",
        "version": settings.APP_VERSION
    }
