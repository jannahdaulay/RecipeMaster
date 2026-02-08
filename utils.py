# utils.py
import bcrypt
import unicodedata, re
import json
from decimal import Decimal, InvalidOperation

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def check_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except Exception:
        return False

def slugify(value: str) -> str:
    value = str(value)
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode('ascii')
    value = re.sub(r'[^a-zA-Z0-9-]+', '-', value).strip().lower()
    value = re.sub(r'-+', '-', value)
    return value

def parse_ingredient_line(line: str):
    # Try parse "200 g gula pasir" => qty=200 unit=g name=gula pasir (best-effort)
    parts = line.strip().split()
    if not parts:
        return {"name": "", "qty": None, "unit": ""}
    # find first numeric-like token
    qty = None
    unit = ""
    name = ""
    if re.match(r'^[0-9/.,]+$', parts[0]):
        qty = parts[0]
        if len(parts) >= 2:
            unit = parts[1]
            name = " ".join(parts[2:]) if len(parts) > 2 else ""
        else:
            name = ""
    else:
        name = " ".join(parts)
    return {"name": name.strip(), "qty": qty, "unit": unit}

def parse_ingredients_text(text: str):
    # Input multiline text -> list of ingredient objects
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    out = []
    for ln in lines:
        if ln.startswith('[') or ln.startswith('{'):
            # maybe JSON already
            try:
                j = json.loads(text)
                if isinstance(j, list):
                    return j
            except:
                pass
        out.append(parse_ingredient_line(ln))
    return out

def ingredients_to_text(ings):
    # ings: list of {name, qty, unit}
    return "\n".join([f"{(i.get('qty') or '').strip()} {i.get('unit') or ''} {i.get('name')}".strip() for i in ings])

def scale_ingredients(ings, orig_servings, new_servings):
    # best-effort numeric parsing; if qty can't be parsed, keep as-is
    scaled = []
    if not orig_servings or not new_servings:
        return ings
    try:
        factor = Decimal(str(new_servings)) / Decimal(str(orig_servings))
    except InvalidOperation:
        factor = Decimal(1)
    for i in ings:
        q = i.get('qty')
        if q is None or q == "":
            scaled_qty = q
        else:
            # handle fractions like "1/2"
            try:
                if "/" in str(q):
                    num, den = str(q).split("/")
                    scaled_qty = str((Decimal(num) / Decimal(den)) * factor)
                else:
                    scaled_qty = str(Decimal(str(q).replace(",",".")) * factor)
                # remove trailing .0
                if scaled_qty.endswith(".0"):
                    scaled_qty = scaled_qty[:-2]
            except Exception:
                scaled_qty = q
        scaled.append({"name": i.get("name"), "qty": scaled_qty, "unit": i.get("unit")})
    return scaled
