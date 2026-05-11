"""DocuVault backend application."""

from contextlib import asynccontextmanager

from fastapi import FastAPI


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("DocuVault API starting up...")
    yield
    print("DocuVault API shutting down...")


app = FastAPI(
    title="DocuVault API",
    version="0.1.0",
    lifespan=lifespan,
)

from app.api.v1 import router as api_v1_router

app.include_router(api_v1_router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "healthy"}
