import os
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_pymongo import PyMongo
from werkzeug.utils import secure_filename
from bson import ObjectId
from flask import Flask
from session_manager import chat
app = Flask(__name__)

@app.route('/favicon.ico')
def favicon():
    return send_from_directory(app.static_folder, 'favicon.ico', mimetype='image/vnd.microsoft.icon')

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOWED_IMAGE_EXT = {"png", "jpg", "jpeg", "gif", "webp"}
ALLOWED_VIDEO_EXT = {"mp4", "mov", "webm", "ogg", "m4v"}
from pymongo import MongoClient
app = Flask(__name__, template_folder=".")
app.config["MONGO_URI"] = "mongodb://localhost:27017/stand_for_right"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
client = MongoClient(app.config["MONGO_URI"], tz_aware=True)
mongo = PyMongo(app)

def serialize_doc(doc):
    if not doc:
        return None
    doc = dict(doc)
    doc["_id"] = str(doc["_id"])
    return doc



@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)



@app.route("/")
def home():
    return render_template("index.html")



from datetime import datetime, timedelta, timezone
IST = timezone(timedelta(hours=5, minutes=30))







@app.route("/chat", methods=["POST"])
def asst():
    data = request.get_json()
    query = data.get("message", "")
    reply = chat(query)  # assume chat() returns a string
    return jsonify({"reply": str(reply)})




# client = MongoClient("mongodb://localhost:27017/")
# db = client["stand_for_right"]
# news_collection = db["reports"]   # use your actual collection name

# # ✅ Convert MongoDB ObjectId to string automatically
# def serialize(doc):
#     if not doc:
#         return None
#     doc["_id"] = str(doc["_id"])
#     return doc

# # ✅ API route used by JS `openCase(id)`
# @app.route("/news/<string:case_id>", methods=["GET"])
# def get_news_item(case_id):
#     try:
#         # case_id may be UUID (string) → match directly
#         doc = news_collection.find_one({"_id": case_id})

#         # If your stored _id is ObjectId, use this:
#         if not doc:
#             try:
#                 doc = news_collection.find_one({"_id": ObjectId(case_id)})
#             except:
#                 pass

#         if not doc:
#             return jsonify({"error": "Not found"}), 404

#         return jsonify(serialize(doc))

#     except Exception as e:
#         print("Error fetching news item:", e)
#         return jsonify({"error": "Server error"}), 500













def fetch_news_from_gemini(date_str):
    prompt = f"""
    You are a crime news data generator. 
    Output ONLY a valid JSON array with multiple crime news items (minimum 10, but provide as many as possible, also you take sources from many, but for a single case, you give only unique objects that covers all the data about the news). 

    Each item must include:
      - "title": short clear headline
      - "desc": 2-3 sentence description
      - "location": "City, State, India" format
      - "date": "{date_str}"  (keep exactly this format)
      - "type": one crime type from ["Murder","Arson","Theft","Financial Crime","Extortion","Burglary",
                                     "Sexual Assault","Public Disorder","Terrorism","Rape","Corruption",
                                     "Assault","Dacoity","Human Trafficking","Robbery","Cybercrime",
                                     "Drug Trafficking","Fraud","Hate Crime","Homicide","Kidnapping",
                                     "Ragging","Child Abuse"]
      - "image_url": a relevant public image link (example: stock images, Wikipedia, Wikimedia, or news CDN).
                     Do not leave blank.

    News should be actual-style Indian crime incidents on {date_str} and the before day. 
    The more unique items you can provide, the better. 
    Output must be ONLY a JSON array.
    """

    model = genai.GenerativeModel("gemini-2.5-flash")
    response = model.generate_content(prompt)
    raw_text = extract_text_from_response(response)
    parsed = find_first_json_blob(raw_text)

    if isinstance(parsed, list):
        return parsed
    elif isinstance(parsed, dict):
        return [parsed]
    else:
        return []

from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

@app.route("/news/today", methods=["GET"])
def get_today_news():
    now_utc = datetime.now(timezone.utc)   
    now_ist = now_utc.astimezone(IST)      
    today_str = now_ist.strftime("%Y-%m-%d")

    
    last_entry = mongo.db.updatedates.find_one(sort=[("updated_at", -1)])

    if not last_entry:
        print("No previous entries, loading all data until today...")
        start_date = datetime(2025, 1, 1).date()
        current = start_date

        while current <= now_ist.date():
            date_str = current.strftime("%Y-%m-%d")
            gemini_news = fetch_news_from_gemini(date_str)

            for news_item in gemini_news:
                if not mongo.db.reports.find_one({"title": news_item["title"], "date": date_str}):
                    news_item["date"] = date_str
                    news_item["created_at"] = now_utc   
                    mongo.db.reports.insert_one(news_item)

            current += timedelta(days=1)

        mongo.db.updatedates.update_one(
            {},
            {"$set": {"date": today_str, "updated_at": now_utc}},  
            upsert=True
        )

    else:
        last_date = datetime.strptime(last_entry["date"], "%Y-%m-%d").date()
        last_updated_at = last_entry.get("updated_at")
        print(last_updated_at, "kkkk", now_ist)

        if last_updated_at and last_updated_at.tzinfo is None:
            last_updated_at = last_updated_at.replace(tzinfo=timezone.utc)

        if not last_updated_at:
            last_updated_at = now_utc - timedelta(hours=2)

        
        if last_date < now_ist.date():
            print("Reloading previous days until today...")
            current = last_date
            while current <= now_ist.date():
                date_str = current.strftime("%Y-%m-%d")
                gemini_news = fetch_news_from_gemini(date_str)

                for news_item in gemini_news:
                    if not mongo.db.reports.find_one({"title": news_item["title"], "date": date_str}):
                        news_item["date"] = date_str
                        news_item["created_at"] = now_utc
                        mongo.db.reports.insert_one(news_item)

                current += timedelta(days=1)

            mongo.db.updatedates.update_one(
                {},
                {"$set": {"date": today_str, "updated_at": now_utc}},
                upsert=True
            )

        
        else:
            time_diff = now_utc - last_updated_at
            print(time_diff)
            if time_diff >= timedelta(hours=1):
                print(f"More than 1 hour since last update ({time_diff}), refreshing today’s news...")

                date_str = today_str
                gemini_news = fetch_news_from_gemini(date_str)

                for news_item in gemini_news:
                    if not mongo.db.reports.find_one({"title": news_item["title"], "date": date_str}):
                        news_item["date"] = date_str
                        news_item["created_at"] = now_utc
                        mongo.db.reports.insert_one(news_item)

                mongo.db.updatedates.update_one(
                    {},
                    {"$set": {"date": today_str, "updated_at": now_utc}},
                    upsert=True
                )
            else:
                print("Last update was less than 1 hour ago — skipping refresh.")

    
    today = now_ist.date()
    yesterday = today - timedelta(days=1)

    today_str = today.strftime("%Y-%m-%d")
    yesterday_str = yesterday.strftime("%Y-%m-%d")

    news_cursor = mongo.db.reports.find(
        {"date": {"$in": [today_str, yesterday_str]}}
    ).sort("_id", -1)

    news_list = []
    for n in news_cursor:
        n["_id"] = str(n["_id"])
        
        if "created_at" in n:
            n["created_at"] = n["created_at"].astimezone(IST).strftime("%Y-%m-%d %H:%M:%S %Z")
        news_list.append(n)

    return jsonify(news_list)

@app.route("/news/stack")
def get_last_50_news():
    
    news_cursor = mongo.db.reports.find().sort("date", -1).limit(50)
    
    
    news_list = list(news_cursor)
    
    
    for news in news_list:
        news['_id'] = str(news['_id'])
        if isinstance(news.get('date'), datetime):
            news['date'] = news['date'].isoformat()
    
    return jsonify(news_list)



@app.route("/news/search", methods=["GET"])
def search_news():
    q = request.args.get("q", "")
    query = {
        "$or": [
            {"title": {"$regex": q, "$options": "i"}},
            {"location": {"$regex": q, "$options": "i"}},
            {"desc": {"$regex": q, "$options": "i"}}
        ]
    }
    news_cursor = mongo.db.reports.find(query)
    news_list = []
    for n in news_cursor:
        n["_id"] = str(n["_id"])
        news_list.append(n)
    return jsonify(news_list)


@app.route("/news/<news_id>", methods=["GET"])
def get_news(news_id):
    try:
        news = mongo.db.reports.find_one({"_id": ObjectId(news_id)})
        if news:
            news["_id"] = str(news["_id"])
            return jsonify(news)
        else:
            return jsonify({"error": "Not found"}), 404
    except:
        return jsonify({"error": "Invalid ID"}), 400



@app.route("/report/submit", methods=["POST"])
def submit_report():
    try:
        r_type = request.form.get("type", "").strip()
        location = request.form.get("location", "").strip()
        date = request.form.get("date", "") or datetime.utcnow().isoformat()
        desc = request.form.get("desc", "").strip()

        if not (r_type and location and desc):
            return jsonify({"status": "error", "message": "type, location and desc required"}), 400

        report_doc = {
            "type": r_type,
            "location": location,
            "date": date,
            "desc": desc,
            "created_at": datetime.now(IST)
        }

        media = request.files.get("media")
        if media and media.filename:
            filename = secure_filename(media.filename)
            base, ext = os.path.splitext(filename)
            ext_l = ext.lstrip(".").lower()
            
            timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
            filename = f"{base}_{timestamp}{ext}"
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            media.save(save_path)
            
            report_doc["media_url"] = f"/uploads/{filename}"
            report_doc["media_ext"] = ext_l

        mongo.db.crimereports.insert_one(report_doc)
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500
import os, re, json
from datetime import datetime
from flask import request, jsonify
from werkzeug.utils import secure_filename
import google.generativeai as genai


def extract_text_from_response(response):
    if hasattr(response, "text") and response.text:
        return response.text
    try:
        resp_wrapper = getattr(response, "response", None)
        if resp_wrapper and getattr(resp_wrapper, "candidates", None):
            pieces = []
            for cand in resp_wrapper.candidates:
                content = getattr(cand, "content", None) or cand.get("content", None)
                if content:
                    for part in content:
                        if isinstance(part, dict) and part.get("text"):
                            pieces.append(part["text"])
                        elif hasattr(part, "text"):
                            pieces.append(part.text)
                        else:
                            pieces.append(str(part))
            return "\n".join(pieces).strip()
    except Exception:
        pass
    return str(response)


def find_first_json_blob(s: str):
    s = s.strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    start = None
    for i, ch in enumerate(s):
        if ch in ('{', '['):
            start = i
            break
    if start is None:
        return None
    pairs = {'{': '}', '[': ']'}
    stack = []
    for i in range(start, len(s)):
        ch = s[i]
        if ch in pairs:
            stack.append(ch)
        elif ch in pairs.values() and stack:
            expected = pairs[stack[-1]]
            if ch == expected:
                stack.pop()
        if not stack:
            candidate = s[start:i+1]
            try:
                return json.loads(candidate)
            except Exception:
                continue
    return None

genai.configure(api_key="AIzaSyCB_YQjrVUZhsdY6A0ZYLFOeqqsUmHaYf8")
@app.route("/upload/news", methods=["POST"])
def upload_news():
    try:
        title = request.form.get("title", "").strip()
        desc = request.form.get("description", "").strip()
        location = request.form.get("location", "").strip()
        date = request.form.get("date", "") or datetime.utcnow().strftime("%Y-%m-%d")
        media = request.files.get("media")

        if not title or not desc:
            return jsonify({"status": "error", "message": "title and description required"}), 400

        
        prompt = f"""
        You are a JSON-only normalizer & verifier. Output ONLY a valid JSON object.

        Keys required:
          - "status": one of "true", "false", "unclear, "false1" (if it is not a crime)
          - "type": one crime label from this list:
            ["Murder","Arson","Theft","Financial Crime","Extortion","Burglary",
             "Sexual Assault","Public Disorder","Terrorism","Rape","Corruption",
             "Assault","Dacoity","Human Trafficking","Robbery","Cybercrime",
             "Drug Trafficking","Fraud","Hate Crime","Homicide","Kidnapping",
             "Ragging","Child Abuse"]
          - "normalized_title": corrected clean title string
          - "normalized_location": expand/normalize city (ex: "hyd" -> "Hyderabad") along with the state

        Example:
        {{
          "status": "true",
          "type": "Murder",
          "normalized_title": "Man Murdered in Market Clash",
          "normalized_location": "Hyderabad, Telangana"
        }}

        News input:
        Title: {title}
        Date: {date}
        Location: {location}
        Description: {desc}
        """

        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(prompt)
        gemini_text = extract_text_from_response(response)
        app.logger.info("Raw Gemini: %s", gemini_text[:500])

        gemini_result = find_first_json_blob(gemini_text)
        if gemini_result is None:
            return jsonify({"status": "error", "message": "Gemini parsing failed", "raw": gemini_text}), 500

        if gemini_result.get("status") == "false":
            return jsonify({"status": "discarded", "message": "News marked as false"}), 200
        if gemini_result.get("status") == "false1":
            return jsonify({"status": "discarded", "message": "News is not a crime"}), 200
        crime_type = gemini_result.get("type", "Uncategorized")
        norm_title = gemini_result.get("normalized_title", title)
        norm_location = gemini_result.get("normalized_location", location)

        
        media_url = None
        if media and media.filename:
            filename = secure_filename(media.filename)
            base, ext = os.path.splitext(filename)
            timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
            filename = f"{base}_{timestamp}{ext}"
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            media.save(save_path)
            media_url = f"/uploads/{filename}"

        
        existing = mongo.db.reports.find_one({"type": crime_type, "location": norm_location})
        if existing:
            
            from transformers import pipeline
            import os
            os.environ["TRANSFORMERS_NO_TF"] = "1"
            summarizer = pipeline("summarization", model="sshleifer/distilbart-cnn-12-6")

            new_desc = summarizer(" ".join(existing.get("desc", ""), desc), min_length=25, do_sample=False)
            update_fields = {
                "desc": new_desc,
                "image_url": media_url or existing.get("image_url"),
                "updated_at": datetime.now(IST)
            }
            mongo.db.reports.update_one({"_id": existing["_id"]}, {"$set": update_fields})
            return jsonify({
                "status": "merged",
                "message": "Updated description in existing report",
                "type": crime_type,
                "normalized_title": norm_title,
                "normalized_location": norm_location
            })
        else:
            new_doc = {
                "type": crime_type,
                "location": norm_location,
                "date": date,
                "title": norm_title,
                "desc": desc,
                "image_url": media_url,
                "created_at": datetime.now(IST)
            }
            mongo.db.reports.insert_one(new_doc)
            return jsonify({
                "status": "success",
                "message": "New report created",
                "type": crime_type,
                "normalized_title": norm_title,
                "normalized_location": norm_location
            })

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500




# app.py
import os, uuid
from datetime import datetime
import numpy as np
import pandas as pd

# ---- FIX backend error ----
import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
plt.rcParams.update({
    "figure.facecolor": "black",
    "axes.facecolor": "black",
    "savefig.facecolor": "black",
    "savefig.edgecolor": "black",

    "axes.labelcolor": "white",
    "xtick.color": "white",
    "ytick.color": "white",
    "text.color": "white",
    "axes.titlecolor": "white",
})

from pymongo import MongoClient
import folium
from folium.plugins import HeatMap



MONGO_URI = "mongodb://localhost:27017/"
client = MongoClient(MONGO_URI)
db = client["stand_for_right"]
collection = db["reports"]

IMG_DIR = "static/dashboard"
MAP_DIR = "static/dashboard/maps"
os.makedirs(IMG_DIR, exist_ok=True)
os.makedirs(MAP_DIR, exist_ok=True)

# ========= Load DataFrame =========
def load_df():
    data = list(
        collection.find({}, {
            "_id": 0,
            "title": 1,
            "desc": 1,
            "location": 1,
            "date": 1,
            "type": 1,
            "image_url": 1,
            "created_at": 1
        })
    )
    df = pd.DataFrame(data)

    if not df.empty:
        df["year"] = df["date"].astype(str).str[:4]
        df["month"] = df["date"].astype(str).str[5:7]

    return df

df = load_df()


# ========= Save Figure =========
def save_plot(fig, name):
    path = os.path.join(IMG_DIR, name)

    fig.patch.set_facecolor("#000000")
    for ax in fig.get_axes():
        ax.set_facecolor("#000000")

    fig.savefig(path, bbox_inches="tight", facecolor="#000000")
    plt.close(fig)
    return f"/static/dashboard/{name}"


# ========= Map Helpers =========
STATE_CENTROIDS = {
    "Maharashtra": (19.7515, 75.7139),
    "Delhi": (28.6139, 77.2090),
    "Karnataka": (15.3173, 75.7139),
    "Tamil Nadu": (11.1271, 78.6569),
    "Gujarat": (22.2587, 71.1924),
    "Uttar Pradesh": (26.8467, 80.9462),
    "West Bengal": (22.9868, 87.8550),
    "Telangana": (18.1124, 79.0193),
    "Rajasthan": (27.0238, 74.2179),
    "Punjab": (31.1471, 75.3412),
    "Bihar": (25.0961, 85.3131),
    "Haryana": (29.0588, 76.0856),
    "Kerala": (10.8505, 76.2711),
    "Madhya Pradesh": (22.9734, 78.6569),
    "Odisha": (20.9517, 85.0985),
}

CITY_COORDS = {
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Bengaluru": (12.9716, 77.5946),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Kolkata": (22.5726, 88.3639),
    "Pune": (18.5204, 73.8567),
    "Ahmedabad": (23.0225, 72.5714),
}


def parse_location(loc):
    if not isinstance(loc, str) or "," not in loc:
        return None, None
    split = loc.split(",")
    return split[0].strip(), split[-1].strip()


def get_latlon(loc):
    city, state = parse_location(loc)

    if city in CITY_COORDS:
        return CITY_COORDS[city]

    if state in STATE_CENTROIDS:
        lat, lon = STATE_CENTROIDS[state]
        return lat + np.random.normal(0, 0.1), lon + np.random.normal(0, 0.1)

    return 22.9734, 78.6569


# ========= DARK NEON COLORS =========
NEON = {
    "cyan": "#00eaff",
    "magenta": "#ff00ff",
    "lime": "#39ff14",
    "yellow": "#ffe600",
    "blue": "#009cff",
    "violet": "#b300ff",
    "pink": "#ff2bd6",
    "aqua": "#00fff2",
}

lastvis_col = db["lastvisual"]

# ========= VISUAL ENDPOINT =========
@app.route("/visual/<vid>")
def visual(vid):
    today = datetime.now().strftime("%Y-%m-%d")
    doc = lastvis_col.find_one({}, {"_id": 0, "lastviz": 1})
    lastvisdate = doc.get("lastviz")
    if lastvisdate != today:
        lastvis_col.update_one({}, {"$set": {"lastviz": today}})
        for i in range(1, 11):
            createvisual(i)
    else:
        print("exists today")
    if int(vid[1:]) < 10:
        return jsonify({"html": f"<img src='/static/dashboard/v{int(vid[1:])}.png'>"})
    else:
        iframe = f"<iframe src='/static/dashboard/maps/v10.html' style='width:100%;height:420px;border:0;border-radius:8px;'></iframe>"
        return jsonify({"html": iframe})

    return jsonify({"html": "Unknown visual ID"})
def createvisual(vid):
    q_type = request.args.get("type")
    q_year = request.args.get("year")
    q_state = request.args.get("state")

    dff = df.copy()

    if q_type:
        dff = dff[dff["type"].str.lower() == q_type.lower()]

    if q_state:
        dff = dff[dff["location"].str.contains(q_state, case=False, na=False)]

    if q_year:
        if "-" in q_year:
            y1, y2 = q_year.split("-")
            dff = dff[(dff["year"] >= y1) & (dff["year"] <= y2)]
        else:
            dff = dff[dff["year"] == q_year]

    # V1 — Crimes per Year (Cyan)
    if vid == 1:
        fig = plt.figure(figsize=(7, 3.5))
        y = dff.groupby("year").size()
        y.plot(color=NEON["cyan"], linewidth=2)
        plt.title("Crimes per Year")
        img = save_plot(fig, "v1.png")
        return jsonify({"html": f"<img src='{img}'>"})

    # V2 — Crime Type Distribution (Magenta)
    if vid == 2:
        fig = plt.figure(figsize=(7, 3.5))
        dff["type"].value_counts().plot.bar(color=NEON["magenta"])
        plt.title("Crime Type Distribution")
        img = save_plot(fig, "v2.png")
        return jsonify({"html": f"<img src='{img}'>"})

    # V3 — Month vs Year Heat (Lime)
    if vid == 3:
        fig = plt.figure(figsize=(7, 3.5))
        heat = pd.crosstab(dff["month"], dff["year"]).fillna(0)
        plt.imshow(heat, cmap="winter", aspect="auto")
        plt.title("Month-Year Heatmap")
        img = save_plot(fig, "v3.png")
        return jsonify({"html": f"<img src='{img}'>"})

    # V4 — Top Locations (Blue)
    if vid == 4:
        fig = plt.figure(figsize=(7, 3.5))
        dff["location"].value_counts().head(20).plot.bar(color=NEON["blue"])
        plt.title("Top 20 Locations")
        img = save_plot(fig, "v4.png")
        return jsonify({"html": f"<img src='{img}'>"})

    # V5 — YoY Change (Yellow)
    if vid == 5:
        fig = plt.figure(figsize=(7, 3.5))
        y = dff.groupby("year").size().diff()
        y.plot(color=NEON["yellow"], linewidth=2)
        plt.title("Year-over-Year Change")
        img = save_plot(fig, "v5.png")
        return jsonify({"html": f"<img src='{img}'>"})

    # V6 — Seasonality by Month (Violet)
    if vid == 6:
        fig = plt.figure(figsize=(7, 3.5))
        dff["month"].value_counts().sort_index().plot(color=NEON["violet"], linewidth=2)
        plt.title("Seasonality (Month)")
        img = save_plot(fig, "v6.png")
        return jsonify({"html": f"<img src='{img}'>"})

    # V7 — Current Year Breakdown (Aqua Pie)
        # V7 — Current Year Breakdown (Neon Pie - Multi Color)
    if vid == 7:
        fig = plt.figure(figsize=(6, 6))

        cy = str(datetime.now().year)
        dff2 = dff[dff["year"] == cy]

        vc = dff2["type"].value_counts().head(10)

        if vc.empty:
            vc = dff["type"].value_counts().head(10)
            plt.title("Crime Distribution (Fallback Year)")
        else:
            plt.title(f"Crime Distribution {cy}")

        # multi neon palette
        NEON_PIE = [
            "#00eaff", "#ff2bd6", "#39ff14", "#ffe600", "#ff00ff",
            "#00fff2", "#009cff", "#b300ff", "#ff6f00", "#ff0059"
        ]

        vc.plot.pie(
            autopct="%1.0f%%",
            colors=NEON_PIE[:len(vc)],
            wedgeprops={"linewidth": 1, "edgecolor": "black"}
        )

        img = save_plot(fig, "v7.png")
        return jsonify({"html": f"<img src='{img}' alt='pie'>"})

    # V8 — Word Frequency (Pink)
    if vid == 8:
        fig = plt.figure(figsize=(7, 3.5))
        text = (
            dff["title"].astype(str) + " " + dff["desc"].astype(str)
        ).str.lower()
        tokens = " ".join(text.tolist()).split()
        freq = pd.Series(tokens).value_counts().head(20)
        freq.plot.bar(color=NEON["pink"])
        plt.title("Common Words")
        img = save_plot(fig, "v8.png")
        return jsonify({"html": f"<img src='{img}'>"})

    # V9 — Crime Trends Comparison (Multi-Neon)
    if vid == 9:
        fig = plt.figure(figsize=(7, 3.5))
        types = ["Cybercrime", "Fraud", "Robbery"]
        colors = [NEON["cyan"], NEON["pink"], NEON["lime"]]
        for t, c in zip(types, colors):
            d = dff[dff["type"] == t].groupby("year").size()
            if len(d) > 0:
                d.plot(label=t, color=c, linewidth=2)
        plt.legend()
        plt.title("Crime Trend Comparison")
        img = save_plot(fig, "v9.png")
        return jsonify({"html": f"<img src='{img}'>"})

    # V10 — Heat Map of Crime Locations (Neon)
    if vid == 10:
        pts = []
        sample = dff.sample(min(35000, len(dff)), random_state=42)
        for loc in sample["location"].dropna():
            lat, lon = get_latlon(loc)
            pts.append([lat, lon, 1])

        m = folium.Map(
            location=[22.9734, 78.6569],
            tiles="CartoDB dark_matter",
            zoom_start=5
        )
        if pts:
            HeatMap(pts, radius=12, blur=20).add_to(m)

        name = f"v10.html"
        path = os.path.join(MAP_DIR, name)
        m.save(path)

        iframe = f"<iframe src='/static/dashboard/maps/{name}' style='width:100%;height:420px;border:0;border-radius:8px;'></iframe>"
        return jsonify({"html": iframe})

    return jsonify({"html": "Unknown visual ID"})


if __name__ == "__main__":
    app.run(debug=True)
