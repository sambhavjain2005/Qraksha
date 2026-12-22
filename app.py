
from flask import Flask, render_template, request, redirect, session, send_file, abort
from db import get_db
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf.csrf import CSRFProtect
from io import BytesIO

import mysql.connector
import os
import qrcode
import secrets
import re

load_dotenv()

app = Flask(__name__)

app.secret_key = os.environ["SECRET_KEY"]

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

csrf = CSRFProtect(app)


# HOME PAGE

@app.route("/")
def home():
    return render_template("basic.html")


# SIGNUP

@app.route("/signup", methods=["GET", "POST"])
def signup():

    if request.method == "POST":

        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not name or not email or len(password) < 8:
            return render_template("signup.html",
                                   message="Enter valid details")

        if len(name) > 100 or len(email) > 100:
            return render_template("signup.html",
                                   message="Name or email is too long")

        hashed_password = generate_password_hash(password)

        db = get_db()
        cursor = db.cursor()

        try:

            cursor.execute(
                "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                (name, email, hashed_password)
            )

            db.commit()

        except mysql.connector.IntegrityError:

            return render_template("signup.html",
                                   message="Email already registered")

        finally:

            cursor.close()
            db.close()

        return redirect("/login")

    return render_template("signup.html")


# LOGIN

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"].strip().lower()
        password = request.form["password"]

        db = get_db()
        cursor = db.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM users WHERE email = %s",
            (email,)
        )

        user = cursor.fetchone()

        cursor.close()
        db.close()

        if user and check_password_hash(user["password"], password):

            session.clear()

            session["user_id"] = user["id"]
            session["name"] = user["name"]

            return redirect("/dashboard")

        return render_template("login.html",
                               message="Invalid email or password")

    return render_template("login.html")


# DASHBOARD

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute(
        "SELECT * FROM emergency_profiles WHERE user_id = %s",
        (session["user_id"],)
    )

    profile = cursor.fetchone()

    cursor.close()
    db.close()

    return render_template(
        "dashboard.html",
        name=session["name"],
        profile=profile
    )


# SAVE EMERGENCY PROFILE

@app.route("/save-profile", methods=["POST"])
def save_profile():

    if "user_id" not in session:
        return redirect("/login")

    if request.form.get("consent") != "on":
        abort(400, "Consent is required")

    full_name = request.form["full_name"].strip()
    blood_group = request.form["blood_group"]
    emergency_name = request.form["emergency_name"].strip()
    emergency_phone = request.form["emergency_phone"].strip()
    medical_info = request.form["medical_info"].strip()

    if not full_name or not emergency_name:
        abort(400, "Name is required")

    if not re.fullmatch(r"\+?[0-9]{10,14}", emergency_phone):
        abort(400, "Invalid phone number")

    if blood_group not in ["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]:
        abort(400, "Invalid blood group")

    if len(full_name) > 100 or len(emergency_name) > 100 or len(medical_info) > 500:
        abort(400, "Information is too long")

    db = get_db()
    cursor = db.cursor()

    # Check if profile already exists

    cursor.execute(
        "SELECT id FROM emergency_profiles WHERE user_id = %s",
        (session["user_id"],)
    )

    profile = cursor.fetchone()

    if profile:

        # Update existing profile

        query = """
        UPDATE emergency_profiles
        SET full_name = %s,
            blood_group = %s,
            emergency_name = %s,
            emergency_phone = %s,
            medical_info = %s
        WHERE user_id = %s
        """

        cursor.execute(query, (
            full_name,
            blood_group,
            emergency_name,
            emergency_phone,
            medical_info,
            session["user_id"]
        ))

    else:

        # Generate unique token

        token = secrets.token_hex(24)

        query = """
        INSERT INTO emergency_profiles
        (user_id, full_name, blood_group, emergency_name,
        emergency_phone, medical_info, qr_token)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """

        cursor.execute(query, (
            session["user_id"],
            full_name,
            blood_group,
            emergency_name,
            emergency_phone,
            medical_info,
            token
        ))

    db.commit()

    cursor.close()
    db.close()

    return redirect("/dashboard")


# GENERATE QR CODE

@app.route("/qr-code")
def qr_code():

    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute(
        "SELECT qr_token FROM emergency_profiles WHERE user_id = %s",
        (session["user_id"],)
    )

    profile = cursor.fetchone()

    cursor.close()
    db.close()

    if not profile:
        abort(404)

    base_url = os.getenv("BASE_URL", "http://127.0.0.1:5000")

    link = base_url.rstrip("/") + "/emergency/" + profile["qr_token"]

    image = qrcode.make(link)

    buffer = BytesIO()

    image.save(buffer, format="PNG")

    buffer.seek(0)

    return send_file(
        buffer,
        mimetype="image/png",
        as_attachment=request.args.get("download") == "1",
        download_name="qraksha.png",
        max_age=0
    )


# PUBLIC EMERGENCY PAGE

@app.route("/emergency/<token>")
def emergency(token):

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute(
        """SELECT full_name, blood_group, emergency_name,
        emergency_phone, medical_info
        FROM emergency_profiles WHERE qr_token = %s""",
        (token,)
    )

    profile = cursor.fetchone()

    cursor.close()
    db.close()

    if not profile:
        abort(404)

    return render_template("emergency.html", profile=profile), 200, {
        "Cache-Control": "no-store",
        "X-Robots-Tag": "noindex, nofollow",
        "Referrer-Policy": "no-referrer"
    }


# LOGOUT

@app.route("/logout", methods=["POST"])
def logout():

    session.clear()

    return redirect("/login")


# RUN APPLICATION

if __name__ == "__main__":
    app.run(debug=True)
