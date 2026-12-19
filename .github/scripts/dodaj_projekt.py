# Zgłoszenie z formularza -> wpis w hubie: nazwa, autor, opis, link do pobrania (projekt leży u autora: Google Drive,
# Dropbox, OneDrive, MEGA...) i zdjęcie podglądu (projects/<id>/preview.*). Hub nie przechowuje ZIP-ów.
# REMOVE=true (etykieta "usun"): usunięcie wpisu i zdjęcia.
import datetime, json, os, re, shutil, sys, unicodedata, urllib.parse, urllib.request

body = os.environ.get("ISSUE_BODY", "") or ""
number = int(os.environ["ISSUE_NUMBER"])
token = os.environ.get("GH_TOKEN", "")


def fail(msg):
    print(msg)
    sys.exit(1)


def load_index():
    with open("index.json", encoding="utf-8") as f:
        return json.load(f)


def save_index(index):
    with open("index.json", "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)


if os.environ.get("REMOVE") == "true":
    index = load_index()
    for p in index["projects"]:
        if p.get("issue") == number:
            shutil.rmtree(os.path.join("projects", p["id"]), ignore_errors=True)
    index["projects"] = [p for p in index["projects"] if p.get("issue") != number]
    save_index(index)
    print("usunieto zgloszenie", number)
    sys.exit(0)


def field(title):
    m = re.search(r"###\s*" + re.escape(title) + r"\s*\n(.*?)(?=\n###\s|\Z)", body, re.S)
    v = m.group(1).strip() if m else ""
    return "" if v == "_No response_" else v


name = field("Nazwa projektu")[:60]
author = field("Autor")[:40]
desc = field("Opis")[:1500]
link = (field("Link do pobrania projektu").split() or [""])[0].strip("<>")
image_field = field("Zdjęcie podglądu")
extra_field = field("Dodatkowe zdjęcia")
if not name:
    fail("brak nazwy projektu")
u = urllib.parse.urlparse(link)
if u.scheme != "https" or not u.netloc or len(link) > 500:
    fail("brak poprawnego linku do pobrania (https://...) - wklej link do ZIP-a na Google Drive, Dropbox, OneDrive albo MEGA")

def image_urls(text):
    return re.findall(r"!\[[^\]]*\]\((https://[^)\s]+)\)", text) + re.findall(r'<img[^>]+src="(https://[^"]+)"', text)


img_url = (image_urls(image_field) or [None])[0]
extra_urls = []
for url in image_urls(extra_field):
    if url not in extra_urls and url != img_url:
        extra_urls.append(url)
extra_urls = extra_urls[:4]

slug = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")[:40] or "projekt"
pid = f"{slug}-{number}"
def download(url, what):
    req = urllib.request.Request(url, headers={"User-Agent": "dsj4-hub"})
    # Token tylko dla samego github.com - bez przenoszenia na przekierowanie (zdjęcia z issue lądują na S3 z własnym
    # podpisem; S3 z dwoma podpisami naraz odpowiada 400 Bad Request).
    if token and urllib.parse.urlparse(url).netloc.endswith("github.com"):
        req.add_unredirected_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read(10 * 1024 * 1024 + 1)
    except Exception as e:
        fail(f"nie udało się pobrać {what}: " + str(e)[:120])
    if len(data) > 10 * 1024 * 1024:
        fail(f"{what} za duże (do 10 MB)")
    ext = ".png" if data[:8] == b"\x89PNG\r\n\x1a\n" else ".jpg" if data[:3] == b"\xff\xd8\xff" else ""
    if not ext:
        fail(f"{what} musi być w formacie PNG albo JPG")
    return data, ext


folder = os.path.join("projects", pid)
image = ""
if img_url:
    data, ext = download(img_url, "zdjęcia podglądu")
    os.makedirs(folder, exist_ok=True)
    image = f"projects/{pid}/preview{ext}"
    with open(image, "wb") as f:
        f.write(data)
images = []
for i, url in enumerate(extra_urls, 1):
    data, ext = download(url, f"dodatkowego zdjęcia {i}")
    os.makedirs(folder, exist_ok=True)
    path = f"projects/{pid}/zdjecie{i}{ext}"
    with open(path, "wb") as f:
        f.write(data)
    images.append(path)

index = load_index()
for p in index["projects"]:
    if p.get("issue") == number and p["id"] != pid:
        shutil.rmtree(os.path.join("projects", p["id"]), ignore_errors=True)
index["projects"] = [p for p in index["projects"] if p.get("issue") != number]
index["projects"].insert(0, {
    "id": pid,
    "name": name,
    "author": author or os.environ.get("ISSUE_AUTHOR", ""),
    "description": desc,
    "link": link,
    "image": image,
    "images": images,
    "date": datetime.date.today().isoformat(),
    "issue": number,
})
save_index(index)
print("dodano", pid)
