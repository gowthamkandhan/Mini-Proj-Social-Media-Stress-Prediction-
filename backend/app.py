from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_bcrypt import Bcrypt
import mysql.connector
from mysql.connector import Error
import pickle
import numpy as np

# --- NEW imports for plotting ---
import matplotlib
matplotlib.use("Agg")   # non-GUI backend for server-side rendering
import matplotlib.pyplot as plt
import io
from datetime import datetime

# ---- Flask & security ----
app = Flask(__name__)
CORS(app)
bcrypt = Bcrypt(app)

# ---- MySQL config (edit password if needed) ----
DB_HOST = "localhost"
DB_USER = "root"
DB_PASS = "gowtham@123!123"   # <-- your password
DB_NAME = "stress_prediction"

def get_db():
    return mysql.connector.connect(
        host=DB_HOST, user=DB_USER, password=DB_PASS, database=DB_NAME, port=3306
    )

# ---- Load model & vectorizer ----
with open("model.pkl", "rb") as f:
    MODEL = pickle.load(f)
with open("vectorizer.pkl", "rb") as f:
    VECT = pickle.load(f)

@app.route("/")
def home():
    return jsonify({"status": "ok", "service": "stress-predictor"})

# ---------- Register ----------
@app.route("/register", methods=["POST"])
def register():
    data = request.get_json(force=True)
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = (data.get("password") or "").strip()

    if not username or not email or not password:
        return jsonify({"error": "All fields required"}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be >= 6 chars"}), 400

    pw_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (%s,%s,%s)",
            (username, email, pw_hash),
        )
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "Registered successfully"})
    except Error:
        return jsonify({"error": "Username or email already exists"}), 400
    

# ---------- Login ----------
@app.route("/login", methods=["POST"])
def login():
    data = request.get_json(force=True)
    user_key = (data.get("username_or_email") or "").strip().lower()
    password = (data.get("password") or "").strip()

    if not user_key or not password:
        return jsonify({"error": "Missing credentials"}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM users WHERE email=%s OR username=%s", (user_key, user_key))
    user = cur.fetchone()
    cur.close()
    conn.close()

    if not user:
        return jsonify({"error": "User not found"}), 404
    if not bcrypt.check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid password"}), 401

    # ✅ Include email in response
    return jsonify({
        "message": "login ok",
        "user_id": user["id"],
        "username": user["username"],
        "email": user["email"],       # <-- added this line ✅
        "is_admin": bool(user["is_admin"])
    })


# ---------- Predict ----------
@app.route("/predict", methods=["POST"])
def predict():
    data = request.get_json(force=True)
    text = (data.get("text") or "").strip()
    user_id = data.get("user_id")

    if not text:
        return jsonify({"error": "No text provided"}), 400

    X = VECT.transform([text])
    pred = int(MODEL.predict(X)[0])
    label = "Stressed" if pred == 1 else "Not Stressed"

    # pseudo probability for LinearSVC
    prob = None
    try:
        df = MODEL.decision_function(X)
        prob = float(1 / (1 + np.exp(-df))[0])
    except Exception:
        pass

    inserted_id = None
    if user_id:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO user_inputs (user_id, input_text, predicted_label, confidence_score) VALUES (%s,%s,%s,%s)",
            (user_id, text, label, prob),
        )
        conn.commit()
        # return last inserted id so frontend can reference it immediately
        try:
            inserted_id = cur.lastrowid
        except Exception:
            inserted_id = None
        cur.close()
        conn.close()

    resp = {"prediction": label, "probability": prob}
    if inserted_id:
        resp["input_id"] = inserted_id
    return jsonify(resp)

# ---------- History ----------
@app.route("/history/<int:user_id>", methods=["GET"])
def history(user_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT input_id, input_text, predicted_label, confidence_score, created_at FROM user_inputs WHERE user_id=%s ORDER BY created_at DESC",
        (user_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)

# ---------- Feedback ----------
@app.route("/feedback", methods=["POST"])
def feedback():
    data = request.get_json(force=True)
    user_id = data.get("user_id")
    input_id = data.get("input_id")
    actual_label = data.get("actual_label")
    comments = data.get("comments", "")
    email = data.get("email", None)  # new

    if not (user_id and input_id and actual_label):
        return jsonify({"error": "Missing fields"}), 400

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO feedback (user_id, input_id, actual_label, comments, email) VALUES (%s,%s,%s,%s,%s)",
        (user_id, input_id, actual_label, comments, email),
    )
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Feedback saved"})


# ---------- Admin (Protected) ----------
@app.route("/admin/users", methods=["GET"])
def admin_users():
    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "Missing user_id"}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT is_admin FROM users WHERE id=%s", (user_id,))
    user = cur.fetchone()

    if not user or not user["is_admin"]:
        cur.close()
        conn.close()
        return jsonify({"error": "Unauthorized"}), 403

    cur.execute("SELECT id, username, email, is_admin, created_at FROM users ORDER BY created_at DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)


@app.route("/admin/feedbacks", methods=["GET"])
def admin_feedbacks():
    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "Missing user_id"}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT is_admin FROM users WHERE id=%s", (user_id,))
    user = cur.fetchone()

    if not user or not user["is_admin"]:
        cur.close()
        conn.close()
        return jsonify({"error": "Unauthorized"}), 403

    cur.execute("""
        SELECT f.feedback_id, u.username, f.input_id, f.actual_label, f.comments, f.created_at
        FROM feedback f JOIN users u ON f.user_id=u.id
        ORDER BY f.created_at DESC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)


# ---------- NEW: Admin stats PNG (Matplotlib) ----------
@app.route("/admin/stats.png", methods=["GET"])
def admin_stats_png():
    """
    Returns a combined PNG with 4 charts:
    - Top users by #inputs (bar)
    - Predicted label counts (bar)
    - Feedback actual label counts (bar)
    - Confidence distribution (histogram)

    Requires query param ?user_id=<admin_user_id> (keeps same auth pattern).
    """
    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "Missing user_id"}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT is_admin FROM users WHERE id=%s", (user_id,))
    user = cur.fetchone()
    if not user or not user["is_admin"]:
        cur.close()
        conn.close()
        return jsonify({"error": "Unauthorized"}), 403

    # --- Top users by inputs ---
    cur.execute("""
        SELECT u.username, COUNT(ui.input_id) as cnt
        FROM user_inputs ui
        JOIN users u ON ui.user_id = u.id
        GROUP BY ui.user_id
        ORDER BY cnt DESC
        LIMIT 10
    """)
    top_users = cur.fetchall()  # list of dicts: {'username':..., 'cnt':...}

    # --- Predicted label counts ---
    cur.execute("""
        SELECT predicted_label, COUNT(*) as cnt
        FROM user_inputs
        GROUP BY predicted_label
    """)
    pred_counts = cur.fetchall()  # e.g. [{'predicted_label': 'Stressed', 'cnt': 12}, ...]

    # --- Feedback actual label counts ---
    cur.execute("""
        SELECT actual_label, COUNT(*) as cnt
        FROM feedback
        GROUP BY actual_label
    """)
    fb_counts = cur.fetchall()

    # --- Confidence distribution (non-null only) ---
    cur.execute("""
        SELECT confidence_score FROM user_inputs WHERE confidence_score IS NOT NULL
    """)
    conf_rows = cur.fetchall()  # list of dicts with 'confidence_score'

    cur.close()
    conn.close()

    # Prepare data for plotting
    # Top users
    usernames = [r["username"] for r in top_users] if top_users else []
    user_counts = [r["cnt"] for r in top_users] if top_users else []

    # Predicted counts map
    pred_map = {}
    for r in pred_counts:
        k = r.get("predicted_label") or "Unknown"
        pred_map[k] = r.get("cnt", 0)

    fb_map = {}
    for r in fb_counts:
        k = r.get("actual_label") or "Unknown"
        fb_map[k] = r.get("cnt", 0)

    conf_vals = []
    for r in conf_rows:
        v = r.get("confidence_score")
        if v is not None:
            try:
                conf_vals.append(float(v))
            except Exception:
                pass

    # Create figure: 2x2
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    plt.tight_layout(pad=3.0)

    # 1) Top users bar
    ax = axes[0,0]
    if usernames:
        ax.barh(usernames[::-1], user_counts[::-1])  # horizontal, largest on top
        ax.set_title("Top 10 users by inputs")
        ax.set_xlabel("Number of inputs")
    else:
        ax.text(0.5, 0.5, "No user inputs yet", ha="center", va="center")
        ax.set_axis_off()

    # 2) Predicted label counts
    ax = axes[0,1]
    if pred_map:
        labels = list(pred_map.keys())
        vals = [pred_map[l] for l in labels]
        ax.bar(labels, vals)
        ax.set_title("Predicted label counts")
        ax.set_ylabel("Count")
        for i, v in enumerate(vals):
            ax.text(i, v + (max(vals)*0.02 if vals else 0.1), str(v), ha='center', va='bottom', fontsize=9)
    else:
        ax.text(0.5, 0.5, "No predictions yet", ha="center", va="center")
        ax.set_axis_off()

    # 3) Feedback actual label counts
    ax = axes[1,0]
    if fb_map:
        labels = list(fb_map.keys())
        vals = [fb_map[l] for l in labels]
        ax.bar(labels, vals)
        ax.set_title("Feedback: actual label counts")
        for i, v in enumerate(vals):
            ax.text(i, v + (max(vals)*0.02 if vals else 0.1), str(v), ha='center', va='bottom', fontsize=9)
    else:
        ax.text(0.5, 0.5, "No feedback yet", ha="center", va="center")
        ax.set_axis_off()

    # 4) Confidence distribution
    ax = axes[1,1]
    if conf_vals:
        ax.hist(conf_vals, bins=10)
        ax.set_title("Confidence distribution (approx)")
        ax.set_xlabel("Confidence score")
        ax.set_ylabel("Frequency")
    else:
        ax.text(0.5, 0.5, "No confidence scores", ha="center", va="center")
        ax.set_axis_off()

    # Make layout tight and remove extra whitespace
    fig.tight_layout()

    # Render to PNG bytes
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches='tight')
    plt.close(fig)
    buf.seek(0)

    return (buf.getvalue(), 200, {
        "Content-Type": "image/png",
        "Content-Length": str(len(buf.getvalue()))
    })


if __name__ == "__main__":
    app.run(debug=True)


