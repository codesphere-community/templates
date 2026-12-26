from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import RedirectResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles


async def home(request):
    return RedirectResponse("/en/", status_code=302)


def create_app(directory):
    return Starlette(routes=[
        Route("/", home),
        Mount("/", StaticFiles(directory=directory, html=True, follow_symlink=False)),
    ])


def app():
    return create_app(Path(__file__).resolve().parent / "public")
