from io import BytesIO
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from atelier import PosterNet, compose

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
model = PosterNet()
lock = Lock()


class Request(BaseModel):
    data: str = Field(max_length=120)
    caption: str = Field(max_length=120)


@app.get("/")
def index():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.post("/render")
def render(request: Request):
    try:
        with lock:
            picture = compose(request.data, model.paint(request.caption))
            buf = BytesIO()
            picture.save(buf, format="PNG")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(buf.getvalue(), media_type="image/png",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
