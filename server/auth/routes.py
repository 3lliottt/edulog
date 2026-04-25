"""
auth/routes.py
==============
Brauzer uchun login/logout sahifalari.
"""

from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from db.auth_models import User

auth_web = Blueprint("auth_web", __name__, template_folder="templates")


@auth_web.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        user     = User.query.filter_by(username=username).first()

        if user and user.check_password(password) and user.is_active:
            login_user(user, remember=True)
            return redirect(url_for("admin.dashboard"))

        flash("Noto'g'ri username yoki parol.", "danger")

    return render_template("auth/login.html")


@auth_web.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth_web.login"))
