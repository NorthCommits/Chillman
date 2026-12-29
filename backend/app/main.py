from fastapi import FastAPI
from mangum import Mangum


def create_app() -> FastAPI:
    app = FastAPI(title="Chilman proxy")

    @app.get("/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


handler = Mangum(create_app(), lifespan="off")
