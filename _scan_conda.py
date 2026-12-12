import os

pats = ["conda", "xmypro"]
found = []
for root, dirs, files in os.walk("."):
    dirs[:] = [d for d in dirs if d not in {".git", "output", "__pycache__", ".git-sha1-backup", ".git-sha256-backup"}]
    for fn in files:
        if not fn.endswith((".py", ".md", ".txt", ".yml", ".json", ".gitignore", ".example")):
            continue
        p = os.path.join(root, fn)
        try:
            d = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for pat in pats:
            if pat.lower() in d.lower():
                found.append(p + " :: " + pat)

print("FOUND:", found if found else "NONE")