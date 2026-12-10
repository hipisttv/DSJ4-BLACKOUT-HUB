# Zgłoszenie z formularza -> projekt w hubie: ZIP (załącznik do 25 MB albo link: Google Drive / Dropbox / OneDrive /
# bezpośredni, do 2 GB) trafia jako plik wydania (Releases) "p-<id>", zdjęcie do projects/<id>/, wpis w index.json.
# REMOVE=true (etykieta "usun"): usunięcie wpisu, folderu i wydania.
import datetime, json, os, re, shutil, subprocess, sys, unicodedata, urllib.parse, urllib.request, zipfile

body = os.environ.get("ISSUE_BODY", "") or ""
number = int(os.environ["ISSUE_NUMBER"])
token = os.environ.get("GH_TOKEN", "")
repo = os.environ.get("GITHUB_REPOSITORY", "hipisttv/DSJ4-BLACKOUT-HUB")
MAX_ZIP = 2000 * 1024 * 1024


def fail(msg):
    print(msg)
    sys.exit(1)


def load_index():
    with open("index.json", encoding="utf-8") as f:
        return json.load(f)


def save_index(index):
    with open("index.json", "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)


def gh(*args, check=True):
    return subprocess.run(["gh", *args, "-R", repo], check=check, capture_output=True, text=True)


if os.environ.get("REMOVE") == "true":
    index = load_index()
    for p in index["projects"]:
        if p.get("issue") == number:
            shutil.rmtree(os.path.join("projects", p["id"]), ignore_errors=True)
            gh("release", "delete", "p-" + p["id"], "--yes", "--cleanup-tag", check=False)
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
files = field("Pliki (ZIP projektu i zdjęcie)")
link = field("Link do ZIP-a (gdy ZIP ma ponad 25 MB)").split()[0] if field("Link do ZIP-a (gdy ZIP ma ponad 25 MB)") else ""
if not name:
    fail("brak nazwy projektu")

zip_url = img_url = None
for text, url in re.findall(r"\[([^\]]*)\]\((https://github\.com/[^)\s]+)\)", files):
    if text.lower().endswith(".zip") or url.lower().endswith(".zip"):
        zip_url = zip_url or url
for url in re.findall(r"!\[[^\]]*\]\((https://[^)\s]+)\)", files) + re.findall(r'<img[^>]+src="(https://[^"]+)"', files):
    img_url = img_url or url
if not zip_url and link.startswith("https://"):
    zip_url = link
if not zip_url:
    fail("brak pliku ZIP - dołącz go (do 25 MB) albo wklej link do niego (Google Drive, Dropbox, OneDrive)")


def direct(url):
    """Link do udostępnionego pliku -> bezpośrednie pobieranie."""
    u = urllib.parse.urlparse(url)
    host = u.netloc.lower()
    if "drive.google.com" in host or "docs.google.com" in host:
        m = re.search(r"/d/([\w-]+)", u.path) or re.search(r"[?&]id=([\w-]+)", url)
        if m:
            return "gdrive:" + m.group(1)
    if "dropbox.com" in host:
        q = urllib.parse.parse_qs(u.query)
        q["dl"] = ["1"]
        return urllib.parse.urlunparse(u._replace(query=urllib.parse.urlencode(q, doseq=True)))
    if "1drv.ms" in host or "onedrive.live.com" in host or "sharepoint.com" in host:
        sep = "&" if u.query else "?"
        return url + sep + "download=1"
    return url


def download(url, path, limit):
    d = direct(url)
    if d.startswith("gdrive:"):
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "gdown"], check=True)
        r = subprocess.run([sys.executable, "-m", "gdown", "--id", d[7:], "-O", path, "--quiet"])
        if r.returncode != 0 or not os.path.exists(path):
            fail("nie udało się pobrać z Google Drive - ustaw udostępnianie „każdy, kto ma link”")
    else:
        hdr = {"User-Agent": "dsj4-hub"}
        if token and urllib.parse.urlparse(d).netloc.endswith("github.com"):
            hdr["Authorization"] = "Bearer " + token
        req = urllib.request.Request(d, headers=hdr)
        try:
            with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as f:
                n = 0
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    n += len(chunk)
                    if n > limit:
                        fail("plik za duży (limit 2 GB)")
                    f.write(chunk)
        except Exception as e:
            fail("nie udało się pobrać pliku: " + str(e)[:120])
    if os.path.getsize(path) > limit:
        fail("plik za duży (limit 2 GB)")


slug = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")[:40] or "projekt"
pid = f"{slug}-{number}"
tmp = "/tmp/" + pid + ".zip"
download(zip_url, tmp, MAX_ZIP)
try:
    with zipfile.ZipFile(tmp) as z:
        names = z.namelist()
        if not any(n.endswith("project.json") for n in names):
            fail("ZIP bez project.json - to nie jest projekt HUD (zapisz go przyciskiem w launcherze / edytorze)")
        if any(n.startswith("/") or ".." in n.replace("\\", "/").split("/") for n in names):
            fail("niebezpieczne ścieżki w ZIP")
except zipfile.BadZipFile:
    fail("to nie jest poprawny plik ZIP (link prowadzi do strony zamiast do pliku?)")
size = os.path.getsize(tmp)

# ZIP jako plik wydania (do 2 GB, nie powiększa repozytorium).
tag = "p-" + pid
gh("release", "delete", tag, "--yes", "--cleanup-tag", check=False)
r = gh("release", "create", tag, tmp, "--title", name, "--notes", f"Projekt HUD ze zgłoszenia #{number}", "--latest=false", check=False)
if r.returncode != 0:
    fail("nie udało się zapisać pliku w hubie: " + (r.stderr or "")[:200])
zip_public = f"https://github.com/{repo}/releases/download/{tag}/{pid}.zip"

folder = os.path.join("projects", pid)
os.makedirs(folder, exist_ok=True)
image = ""
if img_url:
    ip = "/tmp/" + pid + ".img"
    download(img_url, ip, 10 * 1024 * 1024)
    with open(ip, "rb") as f:
        head = f.read(8)
    ext = ".png" if head == b"\x89PNG\r\n\x1a\n" else ".jpg" if head[:3] == b"\xff\xd8\xff" else ""
    if ext:
        image = f"projects/{pid}/preview{ext}"
        shutil.copy(ip, image)

index = load_index()
index["projects"] = [p for p in index["projects"] if p.get("issue") != number]
index["projects"].insert(0, {
    "id": pid,
    "name": name,
    "author": author or os.environ.get("ISSUE_AUTHOR", ""),
    "description": desc,
    "zip": zip_public,
    "image": image,
    "size": size,
    "date": datetime.date.today().isoformat(),
    "issue": number,
})
save_index(index)
print("dodano", pid, size)
