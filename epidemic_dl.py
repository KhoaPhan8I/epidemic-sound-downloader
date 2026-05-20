#!/usr/bin/env python3
import json
import os
import re
import sys
import urllib.request
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import webbrowser

PORT = 8080

def clean_filename(filename):
    return re.sub(r'[\\/*?:"<>|]', "", filename)

def get_track_info(url_or_slug):
    slug_match = re.search(r'/track/([a-zA-Z0-9-]+)', url_or_slug)
    if not slug_match:
        slug_match = re.search(r'^([a-zA-Z0-9-]+)$', url_or_slug)

    if not slug_match:
        print(f"[-] Invalid URL or slug format: {url_or_slug}")
        return None

    slug = slug_match.group(1)
    api_url = f"https://www.epidemicsound.com/json/track/{slug}"

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'application/json'
    }

    req = urllib.request.Request(api_url, headers=headers)
    try:
        print(f"[+] Fetching metadata for track slug: {slug}")
        with urllib.request.urlopen(req) as response:
            data = json.loads(response.read().decode())
            return data
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"[-] Track not found (404) for slug: {slug}")
        else:
            print(f"[-] HTTP Error {e.code}: {e.reason}")
        return None
    except Exception as e:
        print(f"[-] Error fetching metadata: {str(e)}")
        return None

def extract_track_details(track_data):
    if not track_data:
        return None

    title = track_data.get("title", "Unknown Track")

    # Get artist name
    artist = None
    creatives = track_data.get("creatives", {})
    main_artists = creatives.get("mainArtists", [])
    if main_artists:
        artist = ", ".join([a.get("name", "") for a in main_artists if "name" in a])

    if not artist:
        composers = creatives.get("composers", [])
        if composers:
            artist = ", ".join([c.get("name", "") for c in composers if "name" in c])

    if not artist:
        artist = "Unknown Artist"

    # Get cover image
    cover_url = None
    if "coverArt" in track_data and "baseUrl" in track_data["coverArt"]:
        cover_url = track_data["coverArt"]["baseUrl"]
    elif "cover" in track_data:
        cover_url = track_data["cover"]

    if not cover_url:
        cover_url = "https://cdn.epidemicsound.com/curation-assets/commercial-release-cover-images/default-sfx/3000x3000.jpg"

    # MP3 Preview URL
    mp3_url = track_data.get("lqMp3Url")
    if not mp3_url and "stems" in track_data:
        stems = track_data["stems"]
        if "full" in stems:
            mp3_url = stems["full"].get("lqMp3Url")

    # Metadata details
    genres = ", ".join([g.get("displayTag", "") for g in track_data.get("genres", [])])
    moods = ", ".join([m.get("displayTag", "") for m in track_data.get("moods", [])])
    bpm = track_data.get("bpm", "N/A")

    return {
        "title": title,
        "artist": artist,
        "cover_url": cover_url,
        "mp3_url": mp3_url,
        "genres": genres,
        "moods": moods,
        "bpm": bpm,
        "raw_data": track_data
    }

def download_track(track_data, output_dir="."):
    details = extract_track_details(track_data)
    if not details or not details["mp3_url"]:
        print("[-] Could not find clean MP3 URL in metadata.")
        return False

    title = details["title"]
    artist = details["artist"]
    mp3_url = details["mp3_url"]

    safe_title = clean_filename(title)
    safe_artist = clean_filename(artist)
    filename = f"{safe_title} - {safe_artist}.mp3"
    filepath = os.path.join(output_dir, filename)

    print(f"[+] Found track: '{title}' by '{artist}'")
    print(f"[+] Clean MP3 URL: {mp3_url}")
    print(f"[+] Downloading to: {filepath}...")

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }

    req = urllib.request.Request(mp3_url, headers=headers)
    try:
        with urllib.request.urlopen(req) as response:
            total_size = int(response.info().get('Content-Length', 0))
            downloaded = 0
            block_size = 8192

            with open(filepath, 'wb') as f:
                while True:
                    buffer = response.read(block_size)
                    if not buffer:
                        break
                    downloaded += len(buffer)
                    f.write(buffer)
                    if total_size > 0:
                        percent = (downloaded / total_size) * 100
                        sys.stdout.write(f"\r[+] Progress: {percent:.1f}% ({downloaded}/{total_size} bytes)")
                        sys.stdout.flush()

            print("\n[+] Download completed successfully!")

            try:
                from mutagen.mp3 import MP3
                from mutagen.id3 import ID3, TIT2, TPE1, TALB

                audio = MP3(filepath, ID3=ID3)
                try:
                    audio.add_tags()
                except Exception:
                    pass

                audio.tags["TIT2"] = TIT2(encoding=3, text=title)
                audio.tags["TPE1"] = TPE1(encoding=3, text=artist)

                album = track_data.get("album", {}).get("title") or track_data.get("releaseName")
                if album:
                    audio.tags["TALB"] = TALB(encoding=3, text=album)

                audio.save()
                print("[+] Embedded ID3 metadata (Title, Artist, Album)")
            except ImportError:
                pass

            return filepath
    except Exception as e:
        print(f"\n[-] Error downloading file: {str(e)}")
        if os.path.exists(filepath):
            os.remove(filepath)
        return False


# WEB SERVER HANDLER
class WebUIHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Disable server access logging to keep terminal clean
        return

    def do_GET(self):
        url_parsed = urllib.parse.urlparse(self.path)

        if url_parsed.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()

            html_content = """
            <!DOCTYPE html>
            <html lang="vi" class="dark">
            <head>
                <meta charset="UTF-8">
                <meta name="viewport" content="width=device-width, initial-scale=1.0">
                <title>Epidemic Sound Clean Downloader & Player</title>
                <script src="https://cdn.tailwindcss.com"></script>
                <script>
                    tailwind.config = {
                        darkMode: 'class',
                        theme: {
                            extend: {
                                colors: {
                                    primary: '#FF2A54'
                                }
                            }
                        }
                    }
                </script>
                <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
            </head>
            <body class="bg-gray-900 text-gray-100 min-h-screen flex flex-col justify-between font-sans">

                <!-- Main container -->
                <main class="container mx-auto px-4 py-12 max-w-3xl flex-grow">
                    <header class="text-center mb-10">
                        <div class="inline-flex items-center justify-center w-16 h-16 bg-primary rounded-full mb-4 shadow-lg shadow-primary/30">
                            <i class="fa-solid fa-music text-3xl text-white"></i>
                        </div>
                        <h1 class="text-4xl font-extrabold tracking-tight bg-clip-text text-transparent bg-gradient-to-r from-primary to-pink-500">
                            Epidemic Sound
                        </h1>
                        <p class="text-gray-400 mt-2">Tải nhạc bản sạch, chất lượng cao, không Watermark quảng cáo</p>
                    </header>

                    <!-- Input block -->
                    <div class="bg-gray-800 rounded-2xl p-6 shadow-xl border border-gray-700 mb-8 transition-all hover:border-gray-600">
                        <div class="flex flex-col md:flex-row gap-3">
                            <input type="text" id="trackUrl" placeholder="Dán link bài hát Epidemic Sound (Ví dụ: https://www.epidemicsound.com/track/mj8GTTwsZd/)"
                                   class="flex-grow px-4 py-3 rounded-xl bg-gray-900 border border-gray-700 text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent transition-all">
                            <button onclick="fetchTrack()" id="btnFetch" class="px-6 py-3 bg-primary hover:bg-pink-600 active:scale-95 text-white font-semibold rounded-xl flex items-center justify-center gap-2 transition-all">
                                <i class="fa-solid fa-magnifying-glass"></i> Kiểm Tra
                            </button>
                        </div>
                        <div id="errorBox" class="mt-3 text-red-500 text-sm hidden flex items-center gap-2">
                            <i class="fa-solid fa-triangle-exclamation"></i> <span id="errorMsg">Link không hợp lệ hoặc không tìm thấy bài hát.</span>
                        </div>
                    </div>

                    <!-- Result Panel (Hidden by default) -->
                    <div id="resultPanel" class="bg-gray-800 rounded-2xl p-6 shadow-xl border border-gray-700 transition-all duration-300 hidden">
                        <div class="flex flex-col md:flex-row gap-6">
                            <!-- Track Cover -->
                            <div class="w-full md:w-48 h-48 rounded-xl overflow-hidden shadow-lg border border-gray-700 flex-shrink-0 relative group">
                                <img id="trackCover" src="" alt="Cover" class="w-full h-full object-cover">
                                <div class="absolute inset-0 bg-black/40 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
                                    <i class="fa-solid fa-compact-disc text-white text-4xl animate-spin"></i>
                                </div>
                            </div>

                            <!-- Track details & Player -->
                            <div class="flex-grow flex flex-col justify-between">
                                <div>
                                    <h2 id="trackTitle" class="text-2xl font-bold text-white mb-1">Tên bài hát</h2>
                                    <p id="trackArtist" class="text-lg text-primary font-medium mb-4">Nghệ sĩ</p>

                                    <!-- Info tags -->
                                    <div class="flex flex-wrap gap-2 mb-6">
                                        <span id="tagBPM" class="px-3 py-1 bg-gray-900 border border-gray-700 rounded-full text-xs text-gray-300 flex items-center gap-1.5">
                                            <i class="fa-solid fa-heart-pulse text-red-500"></i> 120 BPM
                                        </span>
                                        <span id="tagGenres" class="px-3 py-1 bg-gray-900 border border-gray-700 rounded-full text-xs text-gray-300 flex items-center gap-1.5">
                                            <i class="fa-solid fa-sliders"></i> Genres
                                        </span>
                                        <span id="tagMoods" class="px-3 py-1 bg-gray-900 border border-gray-700 rounded-full text-xs text-gray-300 flex items-center gap-1.5">
                                            <i class="fa-solid fa-face-smile"></i> Moods
                                        </span>
                                    </div>
                                </div>

                                <!-- Audio Player -->
                                <div class="bg-gray-900 rounded-xl p-3 border border-gray-700/50 mb-4">
                                    <audio id="audioPlayer" controls class="w-full accent-primary">
                                        Trình duyệt của bạn không hỗ trợ thẻ audio.
                                    </audio>
                                </div>

                                <!-- Action Buttons -->
                                <div class="flex flex-col sm:flex-row gap-3">
                                    <button onclick="downloadTrack()" id="btnDownload" class="flex-1 py-3 bg-gradient-to-r from-primary to-pink-500 hover:from-pink-600 hover:to-rose-600 active:scale-95 text-white font-bold rounded-xl flex items-center justify-center gap-2 shadow-lg shadow-primary/20 transition-all">
                                        <i class="fa-solid fa-cloud-arrow-down text-lg animate-bounce"></i> Tải MP3 Sạch Về Máy
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                </main>

                <!-- Footer -->
                <footer class="text-center py-6 text-gray-600 text-xs border-t border-gray-800">
                    <p>© 2026 Powered by Antigravity Python Service • Trực quan - An toàn - Tiện lợi</p>
                </footer>

                <!-- JS Control Logic -->
                <script>
                    let currentTrackData = null;

                    async function fetchTrack() {
                        const urlInput = document.getElementById("trackUrl").value.strip ? document.getElementById("trackUrl").value.strip() : document.getElementById("trackUrl").value.trim();
                        if (!urlInput) return;

                        const btn = document.getElementById("btnFetch");
                        const errorBox = document.getElementById("errorBox");
                        const resultPanel = document.getElementById("resultPanel");

                        btn.disabled = true;
                        btn.innerHTML = `<i class="fa-solid fa-spinner animate-spin"></i> Đang tải...`;
                        errorBox.classList.add("hidden");

                        try {
                            const res = await fetch(`/api/info?url=${encodeURIComponent(urlInput)}`);
                            const data = await res.json();

                            if (data.status === "success") {
                                currentTrackData = data.details;

                                // Update View
                                document.getElementById("trackCover").src = currentTrackData.cover_url;
                                document.getElementById("trackTitle").textContent = currentTrackData.title;
                                document.getElementById("trackArtist").textContent = currentTrackData.artist;

                                document.getElementById("tagBPM").innerHTML = `<i class="fa-solid fa-heart-pulse text-red-500 animate-pulse"></i> ${currentTrackData.bpm} BPM`;
                                document.getElementById("tagGenres").innerHTML = `<i class="fa-solid fa-sliders text-primary"></i> ${currentTrackData.genres || 'N/A'}`;
                                document.getElementById("tagMoods").innerHTML = `<i class="fa-solid fa-face-smile text-yellow-500"></i> ${currentTrackData.moods || 'N/A'}`;

                                // Set Audio Source
                                const player = document.getElementById("audioPlayer");
                                player.src = currentTrackData.mp3_url;
                                player.load();

                                resultPanel.classList.remove("hidden");
                            } else {
                                throw new Error(data.message || "Không thể tải metadata");
                            }
                        } catch (err) {
                            document.getElementById("errorMsg").textContent = err.message;
                            errorBox.classList.remove("hidden");
                            resultPanel.classList.add("hidden");
                        } finally {
                            btn.disabled = false;
                            btn.innerHTML = `<i class="fa-solid fa-magnifying-glass"></i> Kiểm Tra`;
                        }
                    }

                    async function downloadTrack() {
                        if (!currentTrackData) return;

                        const btn = document.getElementById("btnDownload");
                        btn.disabled = true;
                        btn.innerHTML = `<i class="fa-solid fa-spinner animate-spin"></i> Đang tải về thư mục local...`;

                        try {
                            const res = await fetch("/api/download", {
                                method: "POST",
                                headers: {"Content-Type": "application/json"},
                                body: JSON.stringify({ raw_data: currentTrackData.raw_data })
                            });
                            const data = await res.json();

                            if (data.status === "success") {
                                alert(`Tải xuống thành công! File đã được lưu tại:\\n${data.filepath}`);
                            } else {
                                throw new Error(data.message || "Tải xuống thất bại");
                            }
                        } catch (err) {
                            alert(`Lỗi: ${err.message}`);
                        } finally {
                            btn.disabled = false;
                            btn.innerHTML = `<i class="fa-solid fa-cloud-arrow-down text-lg"></i> Tải MP3 Sạch Về Máy`;
                        }
                    }
                </script>
            </body>
            </html>
            """
            self.wfile.write(html_content.encode("utf-8"))

        elif url_parsed.path == "/api/info":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()

            query = urllib.parse.parse_qs(url_parsed.query)
            track_url = query.get("url", [None])[0]

            if not track_url:
                self.wfile.write(json.dumps({"status": "error", "message": "Missing url parameter"}).encode())
                return

            track_data = get_track_info(track_url)
            details = extract_track_details(track_data)

            if details:
                self.wfile.write(json.dumps({"status": "success", "details": details}).encode())
            else:
                self.wfile.write(json.dumps({"status": "error", "message": "Không tìm thấy thông tin bài hát. Hãy chắc chắn link hợp lệ."}).encode())

    def do_POST(self):
        if self.path == "/api/download":
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            params = json.loads(post_data.decode('utf-8'))

            raw_data = params.get("raw_data")
            if not raw_data:
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "error", "message": "Missing raw_data"}).encode())
                return

            # Download locally to current execution directory
            filepath = download_track(raw_data, output_dir=os.getcwd())

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()

            if filepath:
                self.wfile.write(json.dumps({"status": "success", "filepath": filepath}).encode())
            else:
                self.wfile.write(json.dumps({"status": "error", "message": "Lỗi khi tải file nhạc"}).encode())


def run_server():
    server_address = ('', PORT)
    httpd = ThreadingHTTPServer(server_address, WebUIHandler)
    print(f"[*] Web Server started on: http://localhost:{PORT}")
    print("[*] Open browser and enjoy!")

    # Auto open browser
    try:
        webbrowser.open(f"http://localhost:{PORT}")
    except Exception:
        pass

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Server stopped.")
        sys.exit(0)


def main():
    if len(sys.argv) < 2:
        # Defaults to web server mode when no CLI argument is supplied
        run_server()
        sys.exit(0)

    url_or_slug = sys.argv[1]

    if url_or_slug in ("--server", "-s"):
        run_server()
        sys.exit(0)

    track_data = get_track_info(url_or_slug)
    if track_data:
        download_track(track_data)
    else:
        print("[-] Failed to process track.")

if __name__ == "__main__":
    main()
