"""Thin typed FastAPI interface with reusable lifespan-owned dependencies."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ai_support_agent.agent.graph import SupportAgent
from ai_support_agent.core.config import Settings
from ai_support_agent.core.contracts import ChatRequest, ChatResponse
from ai_support_agent.core.errors import ConfigurationError, ModelError, SupportError
from ai_support_agent.rag.store import KnowledgeBase
from ai_support_agent.tools.pricing import Pricing


def create_app(settings: Settings | None = None, agent: SupportAgent | None = None) -> FastAPI:
    """Build an app without loading models until lifespan startup; permit test injection."""
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.agent = agent
        app.state.startup_error = None
        if agent is None:
            try:
                app.state.agent = SupportAgent(
                    config,
                    KnowledgeBase(config),
                    Pricing(config.resolve(config.pricing_path)),
                )
            except SupportError as exc:
                app.state.startup_error = str(exc)
        yield
        if agent is None and app.state.agent is not None:
            app.state.agent.close()

    app = FastAPI(title="Fern support · fictional demo", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(SupportError)
    async def expected_error(request: Request, exc: SupportError) -> JSONResponse:
        status = (
            503
            if isinstance(exc, ConfigurationError)
            else 502
            if isinstance(exc, ModelError)
            else 503
        )
        return JSONResponse(status_code=status, content={"detail": str(exc)})

    @app.get("/health")
    def health(request: Request) -> dict:
        ready = request.app.state.agent is not None
        live_ready = config.ai_provider == "mock" or bool(config.live_api_key().get_secret_value())
        return {
            "status": "ok" if ready and live_ready else "degraded",
            "provider": config.ai_provider,
            "index_ready": ready,
            "inference_ready": live_ready,
            "fictional": True,
        }

    def dependency(request: Request) -> SupportAgent:
        if request.app.state.agent is None:
            raise ConfigurationError(request.app.state.startup_error or "Local index unavailable.")
        return request.app.state.agent

    @app.post(
        "/chat",
        response_model=ChatResponse,
        responses={
            502: {"description": "Live model failure"},
            503: {"description": "Local configuration missing"},
        },
    )
    def chat(
        body: ChatRequest, application: Annotated[SupportAgent, Depends(dependency)]
    ) -> ChatResponse:
        return application.run(body.message, body.thread_id)[0]

    return app


app = create_app()
