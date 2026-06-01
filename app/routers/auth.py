from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from presentation.renderers import render_login_page, render_signup_page
from services.auth import current_dashboard_user, sign_in, sign_out, sign_up


router = APIRouter()


@router.get("/dashboards/login", response_class=HTMLResponse)
def dashboard_login(request: Request):
    if current_dashboard_user(request) is not None:
        return RedirectResponse(url="/dashboards", status_code=303)
    return render_login_page()


@router.post("/dashboards/login", response_class=HTMLResponse)
def dashboard_login_submit(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
):
    user = sign_in(request, email, password)
    if user is None:
        return HTMLResponse(render_login_page(error="Incorrect email or password."), status_code=401)
    return RedirectResponse(url="/dashboards", status_code=303)


@router.get("/dashboards/signup", response_class=HTMLResponse)
def dashboard_signup(request: Request):
    if current_dashboard_user(request) is not None:
        return RedirectResponse(url="/dashboards", status_code=303)
    return render_signup_page()


@router.post("/dashboards/signup", response_class=HTMLResponse)
def dashboard_signup_submit(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    confirm_password: str = Form(""),
):
    if password != confirm_password:
        return HTMLResponse(render_signup_page(error="Passwords do not match."), status_code=400)
    user, error = sign_up(request, email, password)
    if user is None:
        return HTMLResponse(render_signup_page(error=error), status_code=400)
    return RedirectResponse(url="/dashboards", status_code=303)


@router.post("/dashboards/logout")
def dashboard_logout(request: Request):
    sign_out(request)
    return RedirectResponse(url="/dashboards/login", status_code=303)
