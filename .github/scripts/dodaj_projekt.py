# Zatwierdzone zgłoszenie (etykieta "zatwierdzony") -> projects/<id>/project.zip + preview, wpis w index.json.
import datetime, io, json, os, re, sys, unicodedata, urllib.request, zipfile

body = os.environ.get("ISSUE_BODY", "")
number = int(os.environ["ISSUE_NUMBER"])
token = os.environ.get("GH_TOKEN", "")

# Usunięcie z huba (etykieta "usun"): wpis z tego zgłoszenia i jego folder.
if os.environ.get("REMOVE") == "true":
    import shutil
    with open("index.json", encoding="utf-8") as f:
        index = json.load(f)
    for p in index["projects"]:
        if p.get("issue") == number:
            shutil.rmtree(os.path.join("projects", p["id"]), ignore_errors=True)
    index["projects"] = [p for p in index["projects"] if p.get("issue") != number]
    with open("index.json", "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
    print("usunieto zgloszenie", number)
    sys.exit(0)


def field(title):
    m = re.search(r"###\s*" + re.escape(title) + r"\s*\n(.*?)(?=\n###\s|\Z)", body, re.S)
    v = m.group(1).strip() if m else ""
    return "" if v == "_No response_" else v


name = field("Nazwa projektu")[:60]
author = field("Autor")[:40]
desc = field("Opis")[:1500]
files = field("Pliki (ZIP projektu i zdjęcie)")
if not name:
    sys.exit("brak nazwy projektu")

zip_url = img_url = None
for text, url in re.findall(r"\[([^\]]*)\]\((https://github\.com/[^)\s]+)\)", files):
    if text.lower().endswith(".zip") or url.lower().endswith(".zip"):
        zip_url = zip_url or url
for url in re.findall(r"!\[[^\]]*\]\((https://[^)\s]+)\)", files) + re.findall(r'<img[^>]+src="(https://[^"]+)"', files):
    img_url = img_url or url
if not zip_url:
    sys.exit("brak pliku ZIP w zgloszeniu")


def get(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "dsj4-hub", **({"Authorization": "Bearer " + token} if token else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        sys.exit("plik za duzy: " + url)
    return data


zdata = get(zip_url, 25 * 1024 * 1024)
try:
    with zipfile.ZipFile(io.BytesIO(zdata)) as z:
        names = z.namelist()
        if not any(n.endswith("project.json") for n in names):
            sys.exit("ZIP bez project.json - to nie jest projekt HUD")
        if any(n.startswith("/") or ".." in n.split("/") for n in names):
            sys.exit("niebezpieczne sciezki w ZIP")
except zipfile.BadZipFile:
    sys.exit("uszkodzony ZIP")

slug = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")[:40] or "projekt"
pid = f"{slug}-{number}"
folder = os.path.join("projects", pid)
os.makedirs(folder, exist_ok=True)
with open(os.path.join(folder, "project.zip"), "wb") as f:
    f.write(zdata)
image = ""
if img_url:
    idata = get(img_url, 8 * 1024 * 1024)
    ext = ".png" if idata[:8] == b"\x89PNG\r\n\x1a\n" else ".jpg" if idata[:3] == b"\xff\xd8\xff" else ""
    if ext:
        image = f"projects/{pid}/preview{ext}"
        with open(image, "wb") as f:
            f.write(idata)

with open("index.json", encoding="utf-8") as f:
    index = json.load(f)
index["projects"] = [p for p in index["projects"] if p.get("issue") != number]
index["projects"].insert(0, {
    "id": pid,
    "name": name,
    "author": author or os.environ.get("ISSUE_AUTHOR", ""),
    "description": desc,
    "zip": f"projects/{pid}/project.zip",
    "image": image,
    "size": len(zdata),
    "date": datetime.date.today().isoformat(),
    "issue": number,
})
with open("index.json", "w", encoding="utf-8") as f:
    json.dump(index, f, ensure_ascii=False, indent=2)
print("dodano", pid)
