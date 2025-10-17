# rotation.py
from fastapi import APIRouter, Request, Path
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

router = APIRouter()
templates = Jinja2Templates(directory="templates")

# -----------------------------
# Rotation FULL
# -----------------------------
@router.get("/rotation/full", response_class=HTMLResponse)
@router.get("/rotation/full/", response_class=HTMLResponse)
async def rotation_full(request: Request):
    # La page utilise {{ map_ids }} si tu veux lister plusieurs cartes
    return templates.TemplateResponse("rotation_full.html", {
        "request": request,
        "map_ids": [3, 10, 11, 12, 13, 14, 15, 16, 18, 32]
    })

# -----------------------------
# Rotation Serbia
# -----------------------------
@router.get("/rotation/serbia", response_class=HTMLResponse)
@router.get("/rotation/serbia/", response_class=HTMLResponse)
@router.get("/rotation/rs", response_class=HTMLResponse)
@router.get("/rotation/rs/", response_class=HTMLResponse)
async def rotation_serbia(request: Request):
    return templates.TemplateResponse("rotation_serbia.html", {
        "request": request,
        "world_id": 3,
        "serbia_id": 14
    })

@router.get("/rotation/serbia/{map_id}", response_class=HTMLResponse)
async def rotation_serbia_param(request: Request, map_id: int = Path(...)):
    return templates.TemplateResponse("rotation_serbia.html", {
        "request": request,
        "world_id": 3,
        "serbia_id": map_id
    })

# -----------------------------
# Rotation Luxembourg
# -----------------------------
@router.get("/rotation/luxembourg", response_class=HTMLResponse)
@router.get("/rotation/luxembourg/", response_class=HTMLResponse)
@router.get("/rotation/lu", response_class=HTMLResponse)
@router.get("/rotation/lu/", response_class=HTMLResponse)
async def rotation_luxembourg(request: Request):
    return templates.TemplateResponse("rotation_luxembourg.html", {
        "request": request,
        "world_id": 3,
        "lux_id": 11
    })

@router.get("/rotation/luxembourg/{map_id}", response_class=HTMLResponse)
async def rotation_luxembourg_param(request: Request, map_id: int = Path(...)):
    return templates.TemplateResponse("rotation_luxembourg.html", {
        "request": request,
        "world_id": 3,
        "lux_id": map_id
    })

# -----------------------------
# Rotation Poland
# -----------------------------
@router.get("/rotation/poland", response_class=HTMLResponse)
@router.get("/rotation/poland/", response_class=HTMLResponse)
@router.get("/rotation/pl", response_class=HTMLResponse)
@router.get("/rotation/pl/", response_class=HTMLResponse)
async def rotation_poland(request: Request):
    return templates.TemplateResponse("rotation_poland.html", {
        "request": request,
        "world_id": 3,
        "poland_id": 12
    })

@router.get("/rotation/poland/{map_id}", response_class=HTMLResponse)
async def rotation_poland_param(request: Request, map_id: int = Path(...)):
    return templates.TemplateResponse("rotation_poland.html", {
        "request": request,
        "world_id": 3,
        "poland_id": map_id
    })

# -----------------------------
# Alias de cartes (URLs sans query)
# -----------------------------
# SERBIE
@router.get("/map/google/serbia/{map_id}", response_class=HTMLResponse)
@router.get("/map/google/serbia/{map_id}/", response_class=HTMLResponse)
@router.get("/map/serbia/{map_id}", response_class=HTMLResponse)
@router.get("/map/serbia/{map_id}/", response_class=HTMLResponse)
def serbia_alias(map_id: int = Path(...)):
    return RedirectResponse(url=f"/map/google/{map_id}?country=RS", status_code=307)

@router.get("/map/serbia", response_class=HTMLResponse)
@router.get("/map/serbia/", response_class=HTMLResponse)
def serbia_fixed():
    return RedirectResponse(url="/map/google/14?country=RS", status_code=307)

# LUXEMBOURG
@router.get("/map/google/luxembourg/{map_id}", response_class=HTMLResponse)
@router.get("/map/google/luxembourg/{map_id}/", response_class=HTMLResponse)
@router.get("/map/luxembourg/{map_id}", response_class=HTMLResponse)
@router.get("/map/luxembourg/{map_id}/", response_class=HTMLResponse)
@router.get("/map/lux/{map_id}", response_class=HTMLResponse)
@router.get("/map/lux/{map_id}/", response_class=HTMLResponse)
def luxembourg_alias(map_id: int = Path(...)):
    return RedirectResponse(url=f"/map/google/{map_id}?country=LUX", status_code=307)

@router.get("/map/luxembourg", response_class=HTMLResponse)
@router.get("/map/luxembourg/", response_class=HTMLResponse)
@router.get("/map/lux", response_class=HTMLResponse)
@router.get("/map/lux/", response_class=HTMLResponse)
def luxembourg_fixed():
    return RedirectResponse(url="/map/google/11?country=LUX", status_code=307)

# POLOGNE
@router.get("/map/google/poland/{map_id}", response_class=HTMLResponse)
@router.get("/map/google/poland/{map_id}/", response_class=HTMLResponse)
@router.get("/map/poland/{map_id}", response_class=HTMLResponse)
@router.get("/map/poland/{map_id}/", response_class=HTMLResponse)
@router.get("/map/pl/{map_id}", response_class=HTMLResponse)
@router.get("/map/pl/{map_id}/", response_class=HTMLResponse)
def poland_alias(map_id: int = Path(...)):
    return RedirectResponse(url=f"/map/google/{map_id}?country=PL", status_code=307)

@router.get("/map/poland", response_class=HTMLResponse)
@router.get("/map/poland/", response_class=HTMLResponse)
@router.get("/map/pl", response_class=HTMLResponse)
@router.get("/map/pl/", response_class=HTMLResponse)
def poland_fixed():
    return RedirectResponse(url="/map/google/12?country=PL", status_code=307)
