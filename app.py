import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "database.db")

app = Flask(__name__)
app.secret_key = "supersecretkey"

# Admin username (change this to your admin account)
ADMIN_USERNAME = "admin"

# -----------------------
# DATABASE SETUP
# -----------------------

def get_db():
    """Get a database connection with row factory."""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            email TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            vehicle_type TEXT NOT NULL,
            problem TEXT NOT NULL,
            service_date TEXT NOT NULL,
            status TEXT DEFAULT 'Pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()

init_db()


# -----------------------
# HOME
# -----------------------

@app.route('/')
def index():
    return render_template('index.html')


# -----------------------
# REGISTER
# -----------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        confirm_password = request.form.get("confirm_password", "")

        if not username or not password:
            flash("Username and password are required.", "error")
            return redirect(url_for("register"))

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("register"))

        if len(password) < 4:
            flash("Password must be at least 4 characters.", "error")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users (username, password) VALUES (?, ?)",
                (username, hashed_password)
            )
            conn.commit()
            flash("Account created successfully! Please sign in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Username already exists. Try a different one.", "error")
            return redirect(url_for("register"))
        finally:
            conn.close()

    return render_template("register.html")


# ------------------------
# LOGIN
# ------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username=?", (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            flash(f"Welcome back, {user['username']}!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "error")
        return redirect(url_for("login"))

    return render_template("login.html")


# ------------------------
# DASHBOARD
# ------------------------

@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    # Get service stats for the dashboard
    conn = get_db()
    stats = {}
    stats["total"] = conn.execute(
        "SELECT COUNT(*) FROM services WHERE user_id=?", (session["user_id"],)
    ).fetchone()[0]
    stats["pending"] = conn.execute(
        "SELECT COUNT(*) FROM services WHERE user_id=? AND status='Pending'",
        (session["user_id"],)
    ).fetchone()[0]
    stats["in_progress"] = conn.execute(
        "SELECT COUNT(*) FROM services WHERE user_id=? AND status='In Progress'",
        (session["user_id"],)
    ).fetchone()[0]
    stats["completed"] = conn.execute(
        "SELECT COUNT(*) FROM services WHERE user_id=? AND status='Completed'",
        (session["user_id"],)
    ).fetchone()[0]
    conn.close()

    return render_template("dashboard.html", username=session["username"], stats=stats)


# ------------------------
# BOOK SERVICE
# ------------------------

@app.route("/book_service", methods=["GET", "POST"])
def book_service():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        vehicle_type = request.form["vehicle_type"]
        problem = request.form["problem"].strip()
        service_date = request.form["service_date"]

        if not vehicle_type or not problem or not service_date:
            flash("All fields are required.", "error")
            return redirect(url_for("book_service"))

        conn = get_db()
        conn.execute("""
            INSERT INTO services (user_id, vehicle_type, problem, service_date)
            VALUES (?, ?, ?, ?)
        """, (session["user_id"], vehicle_type, problem, service_date))
        conn.commit()
        conn.close()

        flash("Service booked successfully! 🎉", "success")
        return redirect(url_for("my_service"))

    return render_template("book_service.html")


# ------------------------
# VIEW MY SERVICES
# ------------------------

@app.route("/my_service")
def my_service():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    services = conn.execute(
        "SELECT * FROM services WHERE user_id=? ORDER BY created_at DESC",
        (session["user_id"],)
    ).fetchall()
    conn.close()

    return render_template("my_service.html", services=services)


# ------------------------
# CANCEL SERVICE
# ------------------------

@app.route("/cancel_service/<int:service_id>")
def cancel_service(service_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    service = conn.execute(
        "SELECT * FROM services WHERE id=? AND user_id=?",
        (service_id, session["user_id"])
    ).fetchone()

    if not service:
        flash("Service not found.", "error")
    elif service["status"] != "Pending":
        flash("Only pending services can be cancelled.", "error")
    else:
        conn.execute("DELETE FROM services WHERE id=?", (service_id,))
        conn.commit()
        flash("Service cancelled successfully.", "success")

    conn.close()
    return redirect(url_for("my_service"))


# ------------------------
# PROFILE
# ------------------------

@app.route("/profile", methods=["GET", "POST"])
def profile():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()

    if request.method == "POST":
        action = request.form.get("action")

        if action == "update_profile":
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            conn.execute(
                "UPDATE users SET email=?, phone=? WHERE id=?",
                (email, phone, session["user_id"])
            )
            conn.commit()
            flash("Profile updated successfully!", "success")

        elif action == "change_password":
            current_password = request.form["current_password"]
            new_password = request.form["new_password"]
            confirm_password = request.form["confirm_new_password"]

            user = conn.execute(
                "SELECT * FROM users WHERE id=?", (session["user_id"],)
            ).fetchone()

            if not check_password_hash(user["password"], current_password):
                flash("Current password is incorrect.", "error")
            elif new_password != confirm_password:
                flash("New passwords do not match.", "error")
            elif len(new_password) < 4:
                flash("New password must be at least 4 characters.", "error")
            else:
                hashed = generate_password_hash(new_password)
                conn.execute(
                    "UPDATE users SET password=? WHERE id=?",
                    (hashed, session["user_id"])
                )
                conn.commit()
                flash("Password changed successfully!", "success")

        conn.close()
        return redirect(url_for("profile"))

    user = conn.execute(
        "SELECT * FROM users WHERE id=?", (session["user_id"],)
    ).fetchone()

    service_count = conn.execute(
        "SELECT COUNT(*) FROM services WHERE user_id=?", (session["user_id"],)
    ).fetchone()[0]

    conn.close()
    return render_template("profile.html", user=user, service_count=service_count)


# ------------------------
# ADMIN PANEL
# ------------------------

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if "user_id" not in session:
        flash("Please login to access the admin panel.", "error")
        return redirect(url_for("login"))

    if session.get("username") != ADMIN_USERNAME:
        flash("Access denied. Admin privileges required.", "error")
        return redirect(url_for("dashboard"))

    conn = get_db()

    if request.method == "POST":
        service_id = request.form["service_id"]
        new_status = request.form["status"]

        conn.execute(
            "UPDATE services SET status=? WHERE id=?", (new_status, service_id)
        )
        conn.commit()
        flash(f"Service #{service_id} updated to '{new_status}'.", "success")

    services = conn.execute("""
        SELECT services.*, users.username 
        FROM services 
        JOIN users ON services.user_id = users.id
        ORDER BY services.created_at DESC
    """).fetchall()

    conn.close()
    return render_template("admin.html", services=services)


# ------------------------
# CONTACT
# ------------------------

@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        message = request.form.get("message", "").strip()

        if not name or not email or not message:
            flash("All fields are required.", "error")
            return redirect(url_for("contact"))

        # In a real app, you'd send an email or save to DB here
        flash("Message sent successfully! We'll get back to you soon. 📩", "success")
        return redirect(url_for("contact"))

    return render_template("contact.html")


# ------------------------
# LOGOUT
# ------------------------

@app.route("/logout")
def logout():
    session.clear()
    flash("You've been logged out.", "success")
    return redirect(url_for("index"))


print("Database path:", DATABASE)

if __name__ == "__main__":
    app.run(debug=True)