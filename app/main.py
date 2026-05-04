from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from app.config import settings
from app.apis import orange_api, mtn_api
from app.aggregator import gn_connect
from app.utils.translations import get_language_from_header, get_text

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Agregateur Open Banking pour Orange Money et MTN Mobile Money Guinee"
)

# Inclure les routes des APIs
app.include_router(orange_api.router)
app.include_router(mtn_api.router)
app.include_router(gn_connect.router)

# Servir le frontend
frontend_path = Path(__file__).parent.parent / "frontend"
if frontend_path.exists():
    app.mount("/frontend", StaticFiles(directory=str(frontend_path)), name="frontend")

# ========== MIDDLEWARE MULTILINGUE ==========

@app.middleware("http")
async def add_language_to_request(request: Request, call_next):
    accept_language = request.headers.get("Accept-Language")
    lang = get_language_from_header(accept_language)
    request.state.lang = lang
    response = await call_next(request)
    return response


# ========== ENDPOINTS ==========

@app.get("/health")
async def health_check(request: Request):
    lang = getattr(request.state, 'lang', 'fr')
    return {
        "status": "healthy",
        "app_name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "message": get_text("health_ok", lang)
    }

@app.get("/")
async def root():
    # Rediriger vers le frontend
    html_content = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta http-equiv="refresh" content="0; url=/frontend/index.html">
    </head>
    <body>
        <p>Redirection vers l'interface GN-Connect...</p>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)

@app.get("/api")
async def api_root(request: Request):
    lang = getattr(request.state, 'lang', 'fr')
    return {
        "message": get_text("welcome", lang),
        "docs": "/docs",
        "health": "/health",
        "frontend": "/frontend/index.html",
        "supported_languages": ["fr", "en"]
    }