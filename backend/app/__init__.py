from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

def create_app() -> FastAPI:
    app = FastAPI(title="AgentForge API", version="0.1.0", docs_url="/docs")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
        allow_credentials=True,
    )
    from app.api.health import router as health_router
    from app.api.v1 import router as v1_router

    app.include_router(health_router, prefix="/api")
    app.include_router(v1_router, prefix="/api/v1")
    return app