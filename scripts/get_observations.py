"""Download the UCI Beijing PM2.5 observations, DOI 10.24432/C5JS49."""
import io
import urllib.request
import zipfile
from pathlib import Path

url = "https://archive.ics.uci.edu/static/public/381/beijing+pm2+5+data.zip"
with urllib.request.urlopen(url, timeout=45) as response:
    archive = zipfile.ZipFile(io.BytesIO(response.read(16_000_000)))
    csv, = [f for f in archive.infolist() if f.filename.lower().endswith(".csv")]
    if csv.file_size > 20_000_000:
        raise ValueError("Unexpected dataset size")
    with Path("observations.csv").open("xb") as out:
        out.write(archive.read(csv))
