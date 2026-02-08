# main.py
import eel
import os, json, uuid, base64
from db import get_db
from utils import hash_password, check_password, slugify, parse_ingredients_text, ingredients_to_text, scale_ingredients
from datetime import datetime
from decimal import Decimal
from db import get_db
import bcrypt

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

eel.init("web", allowed_extensions=['.html', '.js', '.css', '.png', '.jpg', '.jpeg'])

# Simple in-memory session store: token -> {user_id, role, name, email}
SESSIONS = {}

def make_token():
    return uuid.uuid4().hex

# ----------------- AUTH -----------------
@eel.expose
def register_user(name, email, password, role="user"):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    # check existing
    cur.execute("SELECT id FROM users WHERE email=%s", (email,))
    if cur.fetchone():
        conn.close()
        return {"ok": False, "error": "Email sudah dipakai"}
    hashed = hash_password(password)
    cur.execute("INSERT INTO users (name,email,password,role) VALUES (%s,%s,%s,%s)", (name,email,hashed,role))
    conn.commit()
    conn.close()
    return {"ok": True}

@eel.expose
def login_user(email, password):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id,name,email,password,role FROM users WHERE email=%s", (email,))
    user = cur.fetchone()
    conn.close()
    if not user:
        return {"ok": False, "error": "User tidak ditemukan"}
    if not check_password(password, user['password']):
        return {"ok": False, "error": "Password salah"}
    token = make_token()
    SESSIONS[token] = {"user_id": user['id'], "role": user['role'], "name": user['name'], "email": user['email']}
    return {"ok": True, "token": token, "user": {"id": user['id'], "name": user['name'], "email": user['email'], "role": user['role']}}

@eel.expose
def logout(token):
    if token in SESSIONS:
        del SESSIONS[token]
    return {"ok": True}

def auth_from_token(token):
    return SESSIONS.get(token)

# ----------------- RECIPES CRUD -----------------
@eel.expose
def create_recipe(token, data, image_base64=None):
    """
    data: dict with keys: title, short_description, category, cuisine, difficulty, prep_time, cook_time, servings, ingredients_text or ingredients_json, steps_text, video_url
    image_base64: data URL (optional)
    Only admin allowed to create (enforced here).
    """
    sess = auth_from_token(token)
    if not sess or sess.get('role') != 'admin':
        return {"ok": False, "error": "Not authorized"}
    conn = get_db()
    cur = conn.cursor()
    title = data.get('title','').strip()
    slug = slugify(title) + "-" + uuid.uuid4().hex[:6]
    # handle image
    image_path = None
    if image_base64:
        try:
            header, b64 = image_base64.split(",",1) if "," in image_base64 else (None, image_base64)
            imgdata = base64.b64decode(b64)
            ext = ".png"
            if header and ("jpeg" in header.lower() or "jpg" in header.lower()):
                ext = ".jpg"
            fname = f"{uuid.uuid4().hex}{ext}"
            fpath = os.path.join(UPLOAD_DIR, fname)
            with open(fpath, "wb") as f:
                f.write(imgdata)
            image_path = f"uploads/{fname}"
        except Exception as e:
            print("image save error", e)
            image_path = None
    # ingredients
    if data.get('ingredients_json'):
        ings = data.get('ingredients_json')
        if isinstance(ings, str):
            try:
                ings_list = json.loads(ings)
            except:
                ings_list = parse_ingredients_text(data.get('ingredients_text',''))
        else:
            ings_list = ings
    else:
        ings_list = parse_ingredients_text(data.get('ingredients_text',''))
    steps_text = data.get('steps_text','')
    cur.execute("""
        INSERT INTO recipes (title, slug, short_description, category, cuisine, difficulty, prep_time, cook_time, servings, ingredients_json, steps_text, image_path, video_url, created_by, is_published)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (title, slug, data.get('short_description'), data.get('category'), data.get('cuisine'), data.get('difficulty'),
          data.get('prep_time'), data.get('cook_time'), data.get('servings') or 2, json.dumps(ings_list, ensure_ascii=False),
          steps_text, image_path, data.get('video_url'), sess['user_id'], 1 if sess['role']=='admin' else 0))
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return {"ok": True, "id": new_id, "slug": slug}

@eel.expose
def edit_recipe(token, recipe_id, data, image_base64=None):
    sess = auth_from_token(token)
    if not sess or sess.get('role') != 'admin':
        return {"ok": False, "error": "Not authorized"}
    conn = get_db()
    cur = conn.cursor()
    # update image if provided
    image_path = None
    if image_base64:
        try:
            header, b64 = image_base64.split(",",1) if "," in image_base64 else (None, image_base64)
            imgdata = base64.b64decode(b64)
            ext = ".png"
            if header and "jpeg" in header:
                ext = ".jpg"
            fname = f"{uuid.uuid4().hex}{ext}"
            fpath = os.path.join(UPLOAD_DIR, fname)
            with open(fpath, "wb") as f:
                f.write(imgdata)
            image_path = f"uploads/{fname}"
        except:
            image_path = None
    # ingredients
    if data.get('ingredients_json'):
        ings_list = data.get('ingredients_json')
        if isinstance(ings_list, str):
            try:
                ings_list = json.loads(ings_list)
            except:
                ings_list = parse_ingredients_text(data.get('ingredients_text',''))
    else:
        ings_list = parse_ingredients_text(data.get('ingredients_text',''))
    # build update query
    params = (data.get('title'), data.get('short_description'), data.get('category'), data.get('cuisine'),
              data.get('difficulty'), data.get('prep_time'), data.get('cook_time'), data.get('servings'),
              json.dumps(ings_list, ensure_ascii=False), data.get('steps_text'), data.get('video_url'), int(recipe_id))
    if image_path:
        sql = """UPDATE recipes SET title=%s, short_description=%s, category=%s, cuisine=%s, difficulty=%s,
                 prep_time=%s, cook_time=%s, servings=%s, ingredients_json=%s, steps_text=%s, video_url=%s, image_path=%s WHERE id=%s"""
        params = params[:-1] + (image_path, params[-1])
    else:
        sql = """UPDATE recipes SET title=%s, short_description=%s, category=%s, cuisine=%s, difficulty=%s,
                 prep_time=%s, cook_time=%s, servings=%s, ingredients_json=%s, steps_text=%s, video_url=%s WHERE id=%s"""
    cur.execute(sql, params)
    conn.commit()
    conn.close()
    return {"ok": True}

@eel.expose
def delete_recipe(token, recipe_id):
    sess = auth_from_token(token)
    if not sess or sess.get('role') != 'admin':
        return {"ok": False, "error": "Not authorized"}
    conn = get_db()
    cur = conn.cursor()
    # optionally delete image file
    cur.execute("SELECT image_path FROM recipes WHERE id=%s", (recipe_id,))
    row = cur.fetchone()
    if row and row[0]:
        try:
            p = os.path.join(os.path.dirname(__file__), row[0])
            if os.path.exists(p):
                os.remove(p)
        except:
            pass
    cur.execute("DELETE FROM recipes WHERE id=%s", (recipe_id,))
    conn.commit()
    conn.close()
    return {"ok": True}

# ----------------- READ / SEARCH -----------------
@eel.expose
def list_recipes(q=None, filters=None, limit=200):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    sql = "SELECT id,title,slug,short_description,category,servings,difficulty,image_path,avg_rating,rating_count FROM recipes WHERE is_published=1"
    params = []
    if q:
        sql += " AND (title LIKE %s OR short_description LIKE %s OR JSON_SEARCH(ingredients_json, 'one', %s) IS NOT NULL)"
        qlike = f"%{q}%"
        params.extend([qlike, qlike, q])
    if filters:
        if filters.get('category'):
            sql += " AND category=%s"; params.append(filters.get('category'))
        if filters.get('difficulty'):
            sql += " AND difficulty=%s"; params.append(filters.get('difficulty'))
    sql += " ORDER BY created_at DESC LIMIT %s"; params.append(limit)
    cur.execute(sql, tuple(params))
    rows = cur.fetchall()
    conn.close()
    return {"ok": True, "recipes": rows}

@eel.expose
def get_recipe_detail(recipe_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM recipes WHERE id=%s", (recipe_id,))
    r = cur.fetchone()
    if not r:
        conn.close()
        return {"ok": False, "error": "Not found"}
    # parse ingredients JSON
    try:
        ings = json.loads(r['ingredients_json']) if r.get('ingredients_json') else []
    except:
        ings = parse_ingredients_text(r.get('ingredients_json') or "")
    # fetch reviews
    cur.execute("SELECT r.id, r.rating, r.comment, r.created_at, u.name as user_name FROM reviews r LEFT JOIN users u ON r.user_id=u.id WHERE r.recipe_id=%s ORDER BY r.created_at DESC", (recipe_id,))
    reviews = cur.fetchall()
    conn.close()
    # recommendations (simple Jaccard on ingredients)
    recs = recommend_for_recipe(recipe_id, top_k=5)
    return {"ok": True, "recipe": r, "ingredients": ings, "reviews": reviews, "recommendations": recs}

@eel.expose
def recommend_for_recipe(recipe_id, top_k=4):
    # wrapper to call internal function (used by UI)
    return recommend_for_recipe_impl(recipe_id, top_k)

def recommend_for_recipe_impl(recipe_id, top_k=4):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id,ingredients_json,category,title,slug FROM recipes WHERE id!=%s AND is_published=1", (recipe_id,))
    candidates = cur.fetchall()
    cur.execute("SELECT ingredients_json,category FROM recipes WHERE id=%s", (recipe_id,))
    base = cur.fetchone()
    conn.close()
    if not base:
        return []
    try:
        base_ings = set([i.get('name','').lower() for i in json.loads(base['ingredients_json'])])
    except:
        base_ings = set()
    scored = []
    for c in candidates:
        try:
            c_ings = set([i.get('name','').lower() for i in json.loads(c['ingredients_json'])])
        except:
            c_ings = set()
        if not base_ings or not c_ings:
            score = 0.0
        else:
            inter = base_ings & c_ings
            union = base_ings | c_ings
            jacc = len(inter) / (len(union) if union else 1)
            cat_bonus = 0.05 if base.get('category') and c.get('category') and base['category'] == c['category'] else 0.0
            score = jacc + cat_bonus
        if score > 0:
            scored.append((score, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    out = []
    for sc, item in scored[:top_k]:
        out.append({"id": item['id'], "title": item['title'], "slug": item.get('slug'), "reason": f"Kesamaan bahan {round(sc,2)}"})
    return out

# ----------------- REVIEWS -----------------
@eel.expose
def add_review(token, recipe_id, rating, comment=""):
    sess = auth_from_token(token)
    user_id = sess['user_id'] if sess else None
    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT INTO reviews (recipe_id,user_id,rating,comment) VALUES (%s,%s,%s,%s)", (recipe_id,user_id,rating,comment))
    # update avg rating
    cur.execute("SELECT avg_rating,rating_count FROM recipes WHERE id=%s", (recipe_id,))
    row = cur.fetchone()
    if row:
        prev_avg = row[0] or 0
        prev_count = row[1] or 0
    else:
        prev_avg = 0; prev_count = 0
    new_count = prev_count + 1
    new_avg = ((prev_avg * prev_count) + float(rating)) / new_count if new_count>0 else float(rating)
    cur.execute("UPDATE recipes SET avg_rating=%s, rating_count=%s WHERE id=%s", (new_avg, new_count, recipe_id))
    conn.commit()
    conn.close()
    return {"ok": True}

@eel.expose
def get_reviews(recipe_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT r.*, u.name as user_name FROM reviews r LEFT JOIN users u ON r.user_id = u.id WHERE recipe_id=%s ORDER BY created_at DESC", (recipe_id,))
    rows = cur.fetchall()
    conn.close()
    return rows

# ----------------- FAVORITES -----------------
@eel.expose
def add_favorite(token, recipe_id):
    sess = auth_from_token(token)
    if not sess:
        return {"ok": False, "error": "Not authenticated"}
    conn = get_db()
    cur = conn.cursor()
    # prevent duplicate
    cur.execute("SELECT id FROM favorites WHERE user_id=%s AND recipe_id=%s", (sess['user_id'], recipe_id))
    if cur.fetchone():
        conn.close()
        return {"ok": True}
    cur.execute("INSERT INTO favorites (user_id, recipe_id) VALUES (%s,%s)", (sess['user_id'], recipe_id))
    conn.commit()
    conn.close()
    return {"ok": True}

@eel.expose
def get_favorites(token):
    sess = auth_from_token(token)
    if not sess:
        return {"ok": False, "error": "Not authenticated"}
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT r.* FROM favorites f JOIN recipes r ON f.recipe_id=r.id WHERE f.user_id=%s", (sess['user_id'],))
    rows = cur.fetchall()
    conn.close()
    return {"ok": True, "favorites": rows}

# ----------------- ADMIN: users list -----------------
@eel.expose
def list_users(token):
    sess = auth_from_token(token)
    if not sess or sess.get('role') != 'admin':
        return {"ok": False, "error": "Not authorized"}
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id,name,email,role,created_at FROM users ORDER BY created_at DESC")
    rows = cur.fetchall()
    conn.close()
    return {"ok": True, "users": rows}


# ----------------- SHOPPING LIST / PORTION -----------------
@eel.expose
def scale_recipe_ingredients(recipe_id, new_servings):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT servings, ingredients_json FROM recipes WHERE id=%s", (recipe_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return {"ok": False}
    orig = row['servings'] or 1
    try:
        ings = json.loads(row['ingredients_json'])
    except:
        ings = parse_ingredients_text(row['ingredients_json'])
    scaled = scale_ingredients(ings, orig, new_servings)
    return {"ok": True, "ingredients": scaled}

# ----------------- PROFILE IMAGE HANDLING -----------------
@eel.expose
def update_user_profile_image(token, image_base64):
    sess = auth_from_token(token)
    if not sess:
        return {"ok": False, "error": "Not authenticated"}

    image_path = None
    if image_base64:
        try:
            header, b64 = image_base64.split(",",1) if "," in image_base64 else (None, image_base64)
            imgdata = base64.b64decode(b64)
            ext = ".png"
            if header and "jpeg" in header:
                ext = ".jpg"
            fname = f"profile_{sess['user_id']}_{uuid.uuid4().hex}{ext}"
            fpath = os.path.join(UPLOAD_DIR, fname)
            with open(fpath, "wb") as f:
                f.write(imgdata)
            image_path = f"uploads/{fname}"
        except Exception as e:
            print("Profile image save error", e)
            image_path = None

    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE users SET profile_image = %s WHERE id = %s", (image_path, sess['user_id']))
    conn.commit()
    conn.close()
    return {"ok": True, "image_path": image_path}

@eel.expose
def get_user_profile_image(token):
    sess = auth_from_token(token)
    if not sess:
        return {"ok": False}

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT profile_image FROM users WHERE id = %s", (sess['user_id'],))
    row = cur.fetchone()
    conn.close()

    if row and row['profile_image']:
        return eel.get_image_data(row['profile_image'])()
    return {"ok": False}

# ----------------- UTILS FOR UI -----------------
@eel.expose
def get_image_data(path):
    # path stored as 'uploads/xxxx.jpg' relative to project root
    if not path:
        return {"ok": False}
    p = os.path.join(os.path.dirname(__file__), path)
    if not os.path.exists(p):
        # try with web/ prefix for backward compatibility
        p = os.path.join(os.path.dirname(__file__), "web", path)
        if not os.path.exists(p):
            return {"ok": False}
    with open(p, "rb") as f:
        b = base64.b64encode(f.read()).decode()
    mime = "image/png" if p.lower().endswith(".png") else "image/jpeg"
    return {"ok": True, "b64": f"data:{mime};base64,{b}"}

# ----------------- START APP -----------------
if __name__ == "__main__":
    # On start: open login page
    eel.start("login.html", size=(700, 800))
