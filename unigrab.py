from __future__ import annotations

import argparse
import base64
import hashlib
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import parse_qs, parse_qsl, urlencode, urlparse, urlunparse
from urllib.request import Request, urlopen
import socket

# Force IPv4 globally to bypass broken regional IPv6 paths
_orig_getaddrinfo = socket.getaddrinfo
def _getaddrinfo_ipv4(host, port, family=0, type=0, proto=0, flags=0):
    if family == 0 or family == socket.AF_UNSPEC:
        family = socket.AF_INET
    return _orig_getaddrinfo(host, port, family, type, proto, flags)
socket.getaddrinfo = _getaddrinfo_ipv4


# Reconfigure stdout/stderr to avoid UnicodeEncodeErrors on Windows terminals with cp1252
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        try:
            sys.stdout.reconfigure(errors="replace")
        except Exception:
            pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        try:
            sys.stderr.reconfigure(errors="replace")
        except Exception:
            pass



class UniGrabError(Exception):
    """Base error for expected application failures."""


class DependencyMissingError(UniGrabError):
    """Raised when a required local executable or API credential is missing."""


class UnsupportedSourceError(UniGrabError):
    """Raised when a source cannot be resolved by the configured resolvers."""


class MetadataResolutionError(UniGrabError):
    """Raised when metadata lookup fails for a supported source."""


DEFAULT_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"


def remove_emojis(text: str, fallback: str = "") -> str:
    if not text:
        return text
    import unicodedata
    cleaned = "".join(
        c for c in text
        if unicodedata.category(c) not in {"So", "Cs"} and ord(c) <= 0xFFFF
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or fallback


@dataclass(slots=True)
class Track:
    title: str
    artist: str | None = None
    album: str | None = None
    duration_seconds: int | None = None
    isrc: str | None = None
    source_url: str | None = None
    platform: str | None = None
    track_number: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.title = remove_emojis(self.title, fallback="Unknown Title")
        if self.artist:
            self.artist = remove_emojis(self.artist, fallback="Unknown Artist")
        if self.album:
            self.album = remove_emojis(self.album, fallback="Unknown Album")
        if self.duration_seconds is not None:
            try:
                self.duration_seconds = int(round(float(self.duration_seconds)))
            except (ValueError, TypeError):
                self.duration_seconds = None

    @property
    def query(self) -> str:
        parts = [self.artist, self.title, self.album]
        return " ".join(part for part in parts if part).strip()

    def to_dict(self) -> dict[str, Any]:
        thumb = self.metadata.get("thumbnail") or self.metadata.get("thumbnail_url")
        return {
            "title": self.title,
            "artist": self.artist,
            "album": self.album,
            "duration_seconds": self.duration_seconds,
            "thumbnail_url": thumb,
            "isrc": self.isrc,
            "source_url": self.source_url,
            "platform": self.platform,
            "track_number": self.track_number,
            "metadata": self.metadata,
        }


@dataclass(slots=True)
class ResolvedSource:
    source: str
    kind: str
    platform: str
    tracks: list[Track]
    title: str | None = None

    def __post_init__(self) -> None:
        if self.title:
            self.title = remove_emojis(self.title, fallback="Unknown Show")

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "kind": self.kind,
            "platform": self.platform,
            "title": self.title,
            "tracks": [track.to_dict() for track in self.tracks],
        }

WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def is_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def hostname(value: str) -> str:
    return (urlparse(value).hostname or "").lower().removeprefix("www.")


ADULT_KEYWORDS = {
    "pornhub", "xvideos", "xnxx", "xhamster", "redtube", "youporn", "tube8",
    "spankbang", "eporner", "tnaflix", "porntrex", "hqporner", "txxx",
    "drtuber", "pornone", "youjizz", "motherless", "4tube", "beeg",
    "alohatube", "thumbzilla", "fapello", "coomer", "rule34", "nhentai",
    "hanime", "hentaihaven"
}

def is_adult_site(source: str) -> bool:
    if not is_url(source):
        return False
    host = hostname(source)
    for keyword in ADULT_KEYWORDS:
        if keyword in host:
            return True
    return False

def ensure_prebuilt_cookies(source_url: str | None = None) -> str:
    path = Path("cookies.txt")
    existing_lines = []
    if path.exists():
        try:
            existing_lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            pass
    existing_domains = set()
    for line in existing_lines:
        line = line.strip()
        if line and not line.startswith('#'):
            parts = line.split('\t')
            if parts:
                existing_domains.add(parts[0])
    new_cookies = []
    base_cookies = [
        (".pornhub.com", "age_verified", "1"),
        (".pornhub.org", "age_verified", "1"),
        (".pornhub.net", "age_verified", "1"),
        (".xvideos.com", "verified", "1"),
        (".xvideos.net", "verified", "1"),
        (".xnxx.com", "verified", "1"),
        (".xnxx.net", "verified", "1"),
        (".xhamster.com", "age_verified", "1"),
        (".xhamster.one", "age_verified", "1"),
        (".redtube.com", "age_verified", "1"),
        (".youporn.com", "age_verified", "1"),
    ]
    for domain, name, val in base_cookies:
        if domain not in existing_domains:
            new_cookies.append(f"{domain}\tTRUE\t/\tFALSE\t2000000000\t{name}\t{val}")
            existing_domains.add(domain)
    if source_url and is_url(source_url):
        host = hostname(source_url)
        for keyword in ADULT_KEYWORDS:
            if keyword in host:
                cookie_name = "age_verified"
                cookie_val = "1"
                if keyword in ("xvideos", "xnxx"):
                    cookie_name = "verified"
                domain_to_add = f".{host}" if not host.startswith('.') else host
                if domain_to_add not in existing_domains:
                    new_cookies.append(f"{domain_to_add}\tTRUE\t/\tFALSE\t2000000000\t{cookie_name}\t{cookie_val}")
                    existing_domains.add(domain_to_add)
                break
    if new_cookies or not path.exists():
        content = []
        if not path.exists():
            content.extend([
                "# Netscape HTTP Cookie File",
                "# This file is generated automatically by UniGrab.",
                "",
            ])
            content.extend(new_cookies)
        else:
            content.extend(existing_lines)
            content.extend(new_cookies)
        path.write_text("\n".join(content) + "\n", encoding="utf-8")
    return str(path.resolve())

def ensure_environment_cookies() -> str | None:
    cookie_content = (
        os.environ.get("YOUTUBE_COOKIES") or 
        os.environ.get("COOKIES_TEXT") or 
        os.environ.get("COOKIES_CONTENT")
    )
    if not cookie_content or len(cookie_content.strip()) < 10:
        return None
    target = Path.cwd() / "cookies.txt"
    try:
        lines = []
        for line in cookie_content.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                lines.append(line)
                continue
            parts = re.split(r"\t+|\s{2,}", line)
            if len(parts) >= 7:
                lines.append("\t".join(parts[:7]))
            elif "\t" in line:
                lines.append(line)
            else:
                p = line.split()
                if len(p) >= 7:
                    domain, flag, path, secure, exp, name = p[:6]
                    val = " ".join(p[6:])
                    lines.append("\t".join([domain, flag, path, secure, exp, name, val]))
                else:
                    lines.append(line)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(target.resolve())
    except Exception:
        return None

def get_cookies_file(specified_cookies: str | None = None, source_url: str | None = None) -> str | None:
    # 1. If explicitly a valid local file path that exists, return it
    if specified_cookies and Path(specified_cookies).exists():
        return specified_cookies

    # 2. Check local cookies.txt or ~/.unigrab/cookies.txt
    for candidate in [
        Path.cwd() / "cookies.txt",
        Path.home() / ".unigrab" / "cookies.txt",
        Path.cwd() / "downloads" / "user_cookies.txt",
    ]:
        try:
            if candidate.exists() and candidate.stat().st_size > 0:
                return str(candidate.resolve())
        except Exception:
            pass

    # 3. Check environment cookies text or file
    env_target = ensure_environment_cookies()
    if env_target:
        return env_target

    # 3. If running locally with an installed browser name (chrome, firefox, edge, etc.)
    if specified_cookies and specified_cookies.lower() in ("chrome", "firefox", "edge", "opera", "safari", "vivaldi", "brave"):
        return specified_cookies.lower()

    # 4. Check environment cookies file
    env_cookies = os.environ.get("UNIGRAB_COOKIES") or os.environ.get("YOUTUBE_COOKIES_FILE")
    if env_cookies and Path(env_cookies).exists():
        return env_cookies

    # 5. Prebuilt adult cookies are only for adult sites, never YouTube
    if source_url and YtDlpMetadataResolver._is_youtube_host(source_url):
        return None
    try:
        return ensure_prebuilt_cookies(source_url)
    except Exception:
        return None

def needs_age_verification(resolved: ResolvedSource, source: str) -> bool:
    if is_adult_site(source):
        return True
    for track in resolved.tracks:
        age_limit = track.metadata.get("age_limit")
        if age_limit is not None and isinstance(age_limit, (int, float)) and age_limit >= 18:
            return True
    return False




def clean_url(url: str) -> str:
    if not is_url(url):
        return url

    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().removeprefix("www.")

        # Parse query parameters
        query_params = parse_qsl(parsed.query, keep_blank_values=True)

        # Define parameters we want to keep based on the domain
        keep_params = set()

        if host in {"youtube.com", "music.youtube.com"}:
            keep_params = {"v", "list", "t"}
        elif host == "youtu.be":
            keep_params = {"t"}
        elif host in {"apple.com", "music.apple.com", "itunes.apple.com"}:
            keep_params = {"i"}
        elif host in {
            "jiosaavn.com", "open.spotify.com", "suno.com", "suno.ai", "udio.com",
            "soundcloud.com", "bandcamp.com", "twitch.tv", "vimeo.com", "kick.com",
            "reddit.com", "redd.it", "pinterest.com", "threads.net", "dailymotion.com",
        }:
            # These URLs don't need query parameters
            keep_params = set()
        elif host in {"facebook.com", "fb.watch"}:
            keep_params = {"v"}
        elif host == "bilibili.com":
            keep_params = {"p"}
        else:
            # For other hosts, keep all parameters except standard tracking/referral ones
            block_tracking = {
                "utm_source", "utm_medium", "utm_campaign", "utm_term",
                "utm_content", "si", "feature", "gclid", "fbclid",
                "referral", "shareid", "sp_cid", "nd"
            }
            filtered_params = [
                (k, v) for k, v in query_params
                if k.lower() not in block_tracking
            ]
            new_query = urlencode(filtered_params)
            return urlunparse(parsed._replace(query=new_query, fragment=""))

        # Filter the query params for known platforms
        filtered_params = [
            (k, v) for k, v in query_params
            if k in keep_params
        ]

        new_query = urlencode(filtered_params)
        # Also clean fragments (like #...) which might contain referral tracking
        return urlunparse(parsed._replace(query=new_query, fragment=""))
    except Exception:
        # If any parsing fails, return the original URL fallback
        return url


def clean_filename(value: str, fallback: str = "download") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        cleaned = fallback
    if cleaned.upper() in WINDOWS_RESERVED_NAMES:
        cleaned = f"{cleaned}_"
    return cleaned[:180]


def title_from_url_slug(value: str) -> str | None:
    parsed = urlparse(value)
    parts = [part for part in parsed.path.split("/") if part and not re.fullmatch(r"id\d+", part)]
    if not parts:
        return None
    slug = parts[-1]
    slug = re.sub(r"[-_]+", " ", slug).strip()
    return slug or None


def run_json_command(args: list[str]) -> dict:
    try:
        completed = subprocess.run(
            args,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError as exc:
        raise DependencyMissingError(f"Missing `{args[0]}` on PATH.") from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip() or (exc.stdout or "").strip()
        raise MetadataResolutionError(stderr or f"`{args[0]}` exited with {exc.returncode}.") from exc

    try:
        return json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise MetadataResolutionError(f"`{args[0]}` did not return valid JSON.") from exc

def http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = 20,
) -> dict:
    req_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        req_headers.update(headers)
    request = Request(url, data=body, headers=req_headers, method=method)
    try:
        with urlopen(request, timeout=timeout) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return json.loads(response.read().decode(charset))
    except Exception as exc:
        raise MetadataResolutionError(f"HTTP metadata request failed for {url}: {exc}") from exc


def http_text(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 20,
) -> str:
    req_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        req_headers.update(headers)
    request = Request(url, headers=req_headers)
    try:
        with urlopen(request, timeout=timeout) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read().decode(charset, errors="replace")
    except Exception as exc:
        raise MetadataResolutionError(f"HTTP metadata request failed for {url}: {exc}") from exc


def ensure_directory(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path

def yt_dlp_command(*, required: bool = True) -> list[str]:
    if importlib.util.find_spec("yt_dlp") is None:
        if required:
            raise DependencyMissingError(
                "Missing Python package `yt-dlp`. Run `python -m pip install -r requirements.txt` from the project folder."
            )
    return [sys.executable, "-m", "yt_dlp"]


def bundled_ffmpeg_path(*, required: bool = False) -> str | None:
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        if required:
            raise DependencyMissingError(
                "Missing FFmpeg. Install FFmpeg on PATH (e.g. `pkg install ffmpeg` on Termux) or install imageio-ffmpeg."
            ) from exc
        return None


def python_package_status(module_name: str) -> str:
    return "installed" if importlib.util.find_spec(module_name) else "missing"


_IMPERSONATE_AVAILABLE: bool | None = None

def is_impersonate_available() -> bool:
    global _IMPERSONATE_AVAILABLE
    if _IMPERSONATE_AVAILABLE is not None:
        return _IMPERSONATE_AVAILABLE
    try:
        import curl_cffi
        _IMPERSONATE_AVAILABLE = True
    except ImportError:
        _IMPERSONATE_AVAILABLE = False
    return _IMPERSONATE_AVAILABLE


class Resolver(Protocol):
    def can_resolve(self, source: str) -> bool:
        ...

    def resolve(self, source: str, proxy: str | None = None, cookies: str | None = None) -> ResolvedSource:
        ...


class AutoProxyResolver:
    """Automatically fetches, tests, and caches a working SOCKS5/HTTP proxy."""
    _working_proxy: str | None = None
    _failed_proxies: set[str] = set()
    _target_host: str | None = None

    PROXY_LIST_URLS = [
        ("socks5", "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=socks5&timeout=5000&country=US"),
        ("http", "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=5000&country=US"),
        ("socks5", "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/socks5.txt"),
        ("socks5", "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/socks5/data.txt"),
        ("socks4", "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/socks4.txt"),
        ("http", "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt"),
    ]

    @classmethod
    def get_proxy(cls, target_url: str | None = None, force_refresh: bool = False) -> str | None:
        if cls._working_proxy and not force_refresh:
            return cls._working_proxy
        target_host = None
        if target_url:
            try:
                target_host = urlparse(target_url).hostname
            except Exception:
                pass
        cls._target_host = target_host

        print("[AutoProxy] Searching for a working proxy (with real HTTPS verification)...")
        usa_candidates = []
        global_candidates = []
        for protocol, url in cls.PROXY_LIST_URLS:
            fetched = cls._fetch_list(url, protocol)
            if "country=US" in url:
                usa_candidates.extend(fetched)
            else:
                global_candidates.extend(fetched)
            if len(usa_candidates) + len(global_candidates) >= 400:
                break
        if not usa_candidates and not global_candidates:
            print("[AutoProxy] Could not fetch any proxy lists.")
            return None

        import random
        random.shuffle(usa_candidates)
        random.shuffle(global_candidates)
        all_candidates = usa_candidates + global_candidates

        MAX_WAVES = 3
        WAVE_SIZE = 30
        for wave_idx in range(MAX_WAVES):
            start = wave_idx * WAVE_SIZE
            batch = all_candidates[start:start + WAVE_SIZE]
            if not batch:
                break
            print(f"[AutoProxy] Wave {wave_idx + 1}/{MAX_WAVES}: testing {len(batch)} proxies against {target_host or 'httpbin.org'}...")
            winner = cls._test_batch(batch, target_url)
            if winner:
                print(f"[AutoProxy] ✓ Verified working proxy: {winner}")
                cls._working_proxy = winner
                return winner
            for proto, addr in batch:
                cls._failed_proxies.add(f"{proto}://{addr}")
        print("[AutoProxy] ✗ Could not find a working proxy after testing all waves.")
        return None

    @classmethod
    def _fetch_list(cls, url: str, protocol: str) -> list[tuple[str, str]]:
        results = []
        try:
            req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'})
            with urlopen(req, timeout=8) as resp:
                content = resp.read().decode('utf-8', errors='ignore')
                for line in content.splitlines():
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    if ':' in line:
                        parts = line.split(':')
                        if len(parts) == 2 and parts[1].isdigit():
                            proxy_id = f"{protocol}://{line}"
                            if proxy_id not in cls._failed_proxies:
                                results.append((protocol, line))
        except Exception as e:
            print(f"[AutoProxy]   Skipped {url.split('/')[-1]}: {e}")
        return results

    @classmethod
    def _test_batch(cls, batch: list[tuple[str, str]], target_url: str | None) -> str | None:
        import concurrent.futures
        test_url = target_url if target_url else "https://httpbin.org/ip"

        def _socks_handshake_ok(addr: str, protocol: str) -> bool:
            ip, port_str = addr.split(':')
            port = int(port_str)
            try:
                sock = socket.create_connection((ip, port), timeout=3)
                try:
                    if protocol == "socks5":
                        sock.sendall(b'\x05\x01\x00')
                        resp = sock.recv(2)
                        return len(resp) == 2 and resp[0] == 0x05
                    elif protocol == "socks4":
                        sock.sendall(b'\x04\x01\x00\x50\x00\x00\x00\x01\x00')
                        resp = sock.recv(8)
                        return len(resp) >= 2 and resp[0] == 0x00
                    else:
                        return True
                finally:
                    sock.close()
            except Exception:
                return False

        def verify_proxy(item: tuple[str, str]) -> str | None:
            protocol, addr = item
            proxy_url = f"{protocol}://{addr}"
            if protocol in ("socks5", "socks4"):
                if not _socks_handshake_ok(addr, protocol):
                    return None
            cookies_file = get_cookies_file(source_url=test_url)
            cmd = [
                *yt_dlp_command(),
                "--dump-single-json",
                "--no-warnings",
                "--socket-timeout", "12",
                "--retries", "0",
                "--no-check-certificates",
                "--legacy-server-connect",
                "--proxy", proxy_url,
            ]
            if cookies_file:
                if cookies_file.lower() in ("chrome", "firefox", "edge", "opera", "safari", "vivaldi", "brave"):
                    cmd.extend(["--cookies-from-browser", cookies_file.lower()])
                else:
                    cmd.extend(["--cookies", cookies_file])
            cmd.append(test_url)
            try:
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=18, errors="replace")
                if result.returncode == 0:
                    return proxy_url
                stderr_lower = (result.stderr or "").lower()
                stdout_lower = (result.stdout or "").lower()
                combined = stderr_lower + stdout_lower
                if target_url and target_url == test_url:
                    return None
                if "unsupported url" in combined or "no video" in combined:
                    return proxy_url
                BAD_PROXY_TERMS = [
                    "timed out", "timeout", "connection aborted", "connection reset",
                    "transport error", "10054", "refused", "proxyerror", "proxy error",
                    "socks5 response", "socks4", "curl", "unreachable",
                    "unable to download webpage",
                ]
                if any(t in combined for t in BAD_PROXY_TERMS):
                    return None
                return proxy_url
            except (subprocess.TimeoutExpired, Exception):
                return None

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = {executor.submit(verify_proxy, item): item for item in batch}
            for future in concurrent.futures.as_completed(futures):
                result = future.result()
                if result:
                    for f in futures:
                        f.cancel()
                    return result
        return None

    @classmethod
    def invalidate_proxy(cls) -> None:
        if cls._working_proxy:
            print(f"[AutoProxy] Invalidating proxy: {cls._working_proxy}")
            cls._failed_proxies.add(cls._working_proxy)
            cls._working_proxy = None



class ResolverRegistry:
    def __init__(self, resolvers: list[Resolver] | None = None, *, media_type: str = "music") -> None:
        default_resolvers = [
            BlockedSourceResolver(),
            SpotifyResolver(),
            AppleMusicResolver(),
            ArchiveOrgResolver(),
            M3UPlaylistResolver(),
            YtDlpMetadataResolver(),
            QueryResolver(),
        ]
        self.resolvers = resolvers or default_resolvers

    def resolve(self, source: str, proxy: str | None = None, cookies: str | None = None) -> ResolvedSource:
        source = clean_url(source)
        last_error = None
        for resolver in self.resolvers:
            if resolver.can_resolve(source):
                try:
                    import inspect
                    sig = inspect.signature(resolver.resolve)
                    kwargs = {}
                    if "proxy" in sig.parameters:
                        kwargs["proxy"] = proxy
                    if "cookies" in sig.parameters:
                        kwargs["cookies"] = cookies
                    return resolver.resolve(source, **kwargs)
                except UnsupportedSourceError as exc:
                    last_error = exc
                    continue
        if last_error:
            raise last_error
        raise UnsupportedSourceError(f"No resolver available for: {source}")


class BlockedSourceResolver:
    BLOCKED_HOSTS: set[str] = set()

    def can_resolve(self, source: str) -> bool:
        return hostname(source) in self.BLOCKED_HOSTS

    def resolve(self, source: str) -> ResolvedSource:
        raise UnsupportedSourceError("This source is not supported by this app.")


class QueryResolver:
    def can_resolve(self, source: str) -> bool:
        return not is_url(source)

    def resolve(self, source: str) -> ResolvedSource:
        return ResolvedSource(
            source=source,
            kind="track",
            platform="query",
            title=source,
            tracks=[Track(title=source, platform="query")],
        )


class M3UPlaylistResolver:
    """Resolver for M3U/M3U8 playlists (IPTV streams, HLS playlists, local media lists)."""

    def can_resolve(self, source: str) -> bool:
        if not source:
            return False
        lower = source.lower()
        if lower.endswith((".m3u", ".m3u8")):
            return True
        if is_url(source):
            path = urlparse(source).path.lower()
            return path.endswith((".m3u", ".m3u8"))
        return False

    def resolve(self, source: str) -> ResolvedSource:
        content = self._read_playlist(source)
        tracks = self._parse_m3u(content, source)
        if not tracks:
            raise MetadataResolutionError("M3U playlist is empty or contains no valid stream URLs.")
        title = self._playlist_title(source)
        return ResolvedSource(
            source=source,
            kind="playlist",
            platform="m3u",
            title=title,
            tracks=tracks,
        )

    @staticmethod
    def _read_playlist(source: str) -> str:
        if is_url(source):
            return http_text(source)
        path = Path(source)
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace")
        raise MetadataResolutionError(f"M3U file not found: {source}")

    @staticmethod
    def _parse_m3u(content: str, source: str) -> list[Track]:
        lines = content.splitlines()
        tracks: list[Track] = []
        pending_title: str | None = None
        pending_duration: int | None = None
        pending_group: str | None = None

        for line in lines:
            line = line.strip()
            if not line or line.startswith("#EXTM3U"):
                continue
            if line.startswith("#EXTINF:"):
                info = line[8:]
                comma = info.find(",")
                if comma >= 0:
                    duration_str = info[:comma].strip().split()[0]
                    pending_title = info[comma + 1:].strip() or None
                    try:
                        dur = int(duration_str)
                        pending_duration = dur if dur > 0 else None
                    except ValueError:
                        pending_duration = None
                group_match = re.search(r'group-title="([^"]*)"', line)
                if group_match:
                    pending_group = group_match.group(1) or None
                continue
            if line.startswith("#"):
                continue
            url = line
            if not is_url(url) and not Path(url).is_absolute():
                if is_url(source):
                    parsed = urlparse(source)
                    base = parsed._replace(path=parsed.path.rsplit("/", 1)[0] + "/" + url)
                    url = urlunparse(base)
                else:
                    url = str(Path(source).parent / url)

            title = pending_title or Path(urlparse(url).path).stem or "Stream"
            tracks.append(Track(
                title=title,
                duration_seconds=pending_duration,
                source_url=url,
                platform="m3u",
                metadata={
                    "group": pending_group,
                    "playlist_source": source,
                },
            ))
            pending_title = None
            pending_duration = None
            pending_group = None

        return tracks

    @staticmethod
    def _playlist_title(source: str) -> str:
        if is_url(source):
            path = urlparse(source).path
            name = Path(path).stem
        else:
            name = Path(source).stem
        return name or "M3U Playlist"


class ArchiveOrgResolver:
    """Resolver for Internet Archive items (archive.org/details/...)."""

    VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".webm", ".ogv", ".mov", ".mpeg", ".mpg"}
    AUDIO_EXTENSIONS = {".mp3", ".ogg", ".flac", ".wav", ".m4a", ".aac", ".opus"}

    def can_resolve(self, source: str) -> bool:
        return hostname(source) == "archive.org" and "/details/" in urlparse(source).path

    def resolve(self, source: str) -> ResolvedSource:
        identifier = self._extract_identifier(source)
        metadata = self._fetch_metadata(identifier)
        item_metadata = metadata.get("metadata", {})
        files = metadata.get("files", [])

        title = item_metadata.get("title") or identifier
        creator = item_metadata.get("creator")
        if isinstance(creator, list):
            creator = ", ".join(creator)
        description = item_metadata.get("description", "")
        if isinstance(description, list):
            description = " ".join(description)
        date = item_metadata.get("date") or item_metadata.get("publicdate")
        item_media_type = item_metadata.get("mediatype", "")
        license_url = item_metadata.get("licenseurl", "")

        media_files = self._filter_media_files(files, item_media_type)
        if not media_files:
            raise MetadataResolutionError(
                f"No downloadable media files found in archive.org item `{identifier}`. "
                "The item may contain only metadata, images, or unsupported formats."
            )

        tracks = []
        for idx, file_info in enumerate(media_files, start=1):
            file_name = file_info.get("name", "")
            file_title = file_info.get("title") or Path(file_name).stem or f"File {idx}"
            file_url = f"https://archive.org/download/{identifier}/{file_name}"
            duration = None
            if file_info.get("length"):
                try:
                    duration = round(float(file_info["length"]))
                except (ValueError, TypeError):
                    pass

            tracks.append(Track(
                title=file_title,
                artist=creator,
                album=title,
                duration_seconds=duration,
                source_url=file_url,
                platform="archive.org",
                track_number=idx,
                metadata={
                    "archive_identifier": identifier,
                    "file_name": file_name,
                    "file_format": file_info.get("format", ""),
                    "file_size": file_info.get("size"),
                    "description": description[:500] if description else None,
                    "date": date,
                    "license": license_url,
                    "artists": normalize_artist_values(creator),
                },
            ))

        kind = "playlist" if len(tracks) > 1 else "track"
        return ResolvedSource(
            source=source,
            kind=kind,
            platform="archive.org",
            title=title,
            tracks=tracks,
        )

    @staticmethod
    def _extract_identifier(source: str) -> str:
        parsed = urlparse(source)
        match = re.search(r"/details/([^/?#]+)", parsed.path)
        if not match:
            raise UnsupportedSourceError("Could not extract archive.org item identifier from URL.")
        return match.group(1)

    @staticmethod
    def _fetch_metadata(identifier: str) -> dict:
        return http_json(
            f"https://archive.org/metadata/{identifier}",
        )

    @classmethod
    def _filter_media_files(cls, files: list[dict], media_type: str) -> list[dict]:
        allowed = cls.VIDEO_EXTENSIONS | cls.AUDIO_EXTENSIONS
        if media_type in {"movies", "video"}:
            preferred = cls.VIDEO_EXTENSIONS
        elif media_type in {"audio", "music"}:
            preferred = cls.AUDIO_EXTENSIONS
        else:
            preferred = allowed

        preferred_files = [
            f for f in files
            if Path(f.get("name", "")).suffix.lower() in preferred
            and f.get("source", "") == "original"
        ]
        if preferred_files:
            return preferred_files

        original_media = [
            f for f in files
            if Path(f.get("name", "")).suffix.lower() in allowed
            and f.get("source", "") == "original"
        ]
        if original_media:
            return original_media

        return [
            f for f in files
            if Path(f.get("name", "")).suffix.lower() in allowed
        ]


class YtDlpMetadataResolver:
    DIRECT_HOST_HINTS = {
        "youtube.com",
        "youtu.be",
        "music.youtube.com",
        "soundcloud.com",
        "bandcamp.com",
        "jiosaavn.com",
        "gaana.com",
        "dailymotion.com",
    }

    def can_resolve(self, source: str) -> bool:
        return is_url(source) and not SpotifyResolver.is_spotify(source) and not AppleMusicResolver.is_apple(source)

    def resolve(self, source: str, proxy: str | None = None, cookies: str | None = None) -> ResolvedSource:
        # Fast path: YouTube single video (instant 0.2s JSON resolve without subprocess)
        if self._is_youtube_single(source):
            try:
                fast = self._resolve_youtube_fast(source)
                if fast:
                    return fast
            except Exception as e:
                print(f"[Resolver] Fast YouTube resolve skipped ({e}), falling back to standard resolver.")

        metadata_source = self._single_video_url(source) if self._is_youtube_single(source) else source
        playlist_args = ["--flat-playlist"] if self._is_explicit_playlist(source) else ["--no-playlist"]
        
        host = hostname(metadata_source)
        if host in self.DIRECT_HOST_HINTS:
            retries = "5"
            extractor_retries = "3"
            timeout = "15"
        else:
            retries = "3"
            extractor_retries = "2"
            timeout = "12"

        auto_proxy_active = False
        current_proxy = proxy

        # For adult / geo-restricted sites, automatically resolve a proxy upfront if none provided
        if is_adult_site(metadata_source) and not current_proxy:
            resolved_prx = AutoProxyResolver.get_proxy(target_url=metadata_source)
            if resolved_prx:
                current_proxy = resolved_prx
                auto_proxy_active = True

        def run_resolve(prx, use_impersonate=True):
            resolve_args = [
                *yt_dlp_command(),
                "--dump-single-json",
                *playlist_args,
                "--no-warnings",
                "--retries", retries,
                "--extractor-retries", extractor_retries,
                "--socket-timeout", timeout,
                "--no-check-certificates",
                "--legacy-server-connect",
                ]
            if self._is_youtube_host(metadata_source):
                resolve_args.extend(["--extractor-args", "youtube:player_client=web_safari,web_embedded,default"])
            else:
                resolve_args.extend([
                    "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                    "--referer", "https://www.google.com/",
                ])
            if use_impersonate and is_impersonate_available():
                resolve_args.extend(["--impersonate", "chrome"])
            if prx:
                resolve_args.extend(["--proxy", prx])
            if cookies:
                if cookies.lower() in ("chrome", "firefox", "edge", "opera", "safari", "vivaldi", "brave"):
                    resolve_args.extend(["--cookies-from-browser", cookies.lower()])
                else:
                    resolve_args.extend(["--cookies", cookies])
            resolve_args.append(metadata_source)
            try:
                return run_json_command(resolve_args)
            except Exception as e:
                if use_impersonate and ("impersonate" in str(e).lower() or "curl_cffi" in str(e).lower()):
                    return run_resolve(prx, use_impersonate=False)
                raise

        try:
            info = run_resolve(current_proxy)
        except Exception as exc:
            err_msg = str(exc).lower()
            is_conn_error = any(term in err_msg for term in [
                "10054", "104", "111", "connection reset", "connection aborted", 
                "connection refused", "transport error", "timed out", "timeout", 
                "remote end closed", "recv failure", "errno", "403", "forbidden", 
                "unable to download webpage", "http error",
                "sign in to confirm", "not a bot", "bot", "confirm you're not a bot", "confirm you’re not a bot", "captcha"
            ])
            
            # YouTube is blocked by public proxies; NEVER try AutoProxy for YouTube
            if is_conn_error and not proxy and not self._is_youtube_host(metadata_source):
                print(f"[AutoProxy] Connection/Access error detected ({exc}). Retrying with automatic proxy...")
                AutoProxyResolver.invalidate_proxy()
                try:
                    current_proxy = AutoProxyResolver.get_proxy(target_url=metadata_source, force_refresh=True)
                    if current_proxy:
                        info = run_resolve(current_proxy)
                    else:
                        return self._fallback_resolved_source(metadata_source)
                except Exception as retry_exc:
                    print(f"[AutoProxy] Retry with automatic proxy failed: {retry_exc}")
                    return self._fallback_resolved_source(metadata_source)
            else:
                return self._fallback_resolved_source(metadata_source)

        entries = info.get("entries")
        if entries:
            tracks = [self._track_from_yt_info(entry, metadata_source) for entry in entries if entry]
            return ResolvedSource(
                source=metadata_source,
                kind="playlist",
                platform=hostname(metadata_source) or "yt-dlp",
                title=info.get("title"),
                tracks=tracks,
            )

        return ResolvedSource(
            source=metadata_source,
            kind="track",
            platform=hostname(metadata_source) or "yt-dlp",
            title=info.get("title"),
            tracks=[self._track_from_yt_info(info, metadata_source)],
        )

    @classmethod
    def _resolve_youtube_fast(cls, source: str) -> ResolvedSource | None:
        meta = cls._youtube_innertube_metadata(source)
        if not meta or not meta.get("title"):
            meta = cls._youtube_oembed_metadata(source)
        if not meta or not meta.get("title"):
            return None
        title = meta["title"]
        artist = meta.get("artist")
        duration = meta.get("duration")
        thumbnail = meta.get("thumbnail") or meta.get("thumbnail_url")
        vid = cls._extract_youtube_video_id(source)
        canonical_source = f"https://www.youtube.com/watch?v={vid}" if vid else source
        if not thumbnail and vid:
            thumbnail = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
        return ResolvedSource(
            source=canonical_source,
            kind="track",
            platform=hostname(source) or "youtube.com",
            title=title,
            tracks=[
                Track(
                    title=title,
                    artist=artist,
                    album=None,
                    duration_seconds=duration,
                    source_url=canonical_source,
                    platform=hostname(source) or "youtube.com",
                    metadata={
                        "id": vid,
                        "artists": [artist] if artist else [],
                        "thumbnail": thumbnail,
                        "thumbnail_url": thumbnail,
                        "duration_seconds": duration,
                        "available_resolutions": ["1080p", "720p", "480p", "360p", "240p", "144p"],
                        "metadata_source": meta.get("metadata_source", "innertube_fast"),
                    },
                )
            ],
        )

    @staticmethod
    def _is_youtube_host(source: str) -> bool:
        return hostname(source) in {"youtube.com", "youtu.be", "music.youtube.com"}

    @classmethod
    def _is_youtube_single(cls, source: str) -> bool:
        if not cls._is_youtube_host(source):
            return False
        parsed = urlparse(source)
        query = parse_qs(parsed.query)
        return parsed.netloc.endswith("youtu.be") or bool(query.get("v"))

    @classmethod
    def _is_explicit_playlist(cls, source: str) -> bool:
        if not cls._is_youtube_host(source):
            return True
        parsed = urlparse(source)
        query = parse_qs(parsed.query)
        path = parsed.path.rstrip("/")
        return path == "/playlist" or (bool(query.get("list")) and not query.get("v"))

    @classmethod
    def _single_video_url(cls, source: str) -> str:
        if not cls._is_youtube_single(source):
            return source
        parsed = urlparse(source)
        if hostname(source) == "youtu.be":
            return source
        query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True) if key in {"v", "t", "start"}]
        return urlunparse(parsed._replace(query=urlencode(query)))

    @staticmethod
    def _fallback_title(source: str) -> str:
        parsed = urlparse(source)
        query = parse_qs(parsed.query)
        for key in ("v", "viewkey", "id", "video_id", "vid", "title", "name"):
            if query.get(key):
                host = (parsed.hostname or "").removeprefix("www.")
                val = query[key][0].replace("-", " ").replace("_", " ").title()
                return f"{host} - {val}"
        for segment in reversed(parsed.path.strip("/").split("/")):
            if not segment:
                continue
            cleaned_seg = re.sub(r"\.(php|html?|jsp|asp|aspx)$", "", segment, flags=re.IGNORECASE).strip()
            cleaned_seg_lower = cleaned_seg.lower()
            if cleaned_seg_lower in {"video", "index", "default", "watch", "view", "play", "item", "media"}:
                continue
            if cleaned_seg:
                return cleaned_seg.replace("-", " ").replace("_", " ").title()
        host = (parsed.hostname or "").removeprefix("www.")
        return host or "download"

    @classmethod
    def _fallback_resolved_source(cls, source: str) -> ResolvedSource:
        platform = hostname(source) or "web"
        metadata = {}
        if cls._is_youtube_host(source):
            metadata = cls._youtube_innertube_metadata(source) or cls._youtube_oembed_metadata(source)
        metadata = metadata or cls._open_graph_metadata(source)
        title = metadata.get("title") or cls._fallback_title(source)
        artist = metadata.get("artist")
        album = metadata.get("album")
        thumbnail = metadata.get("thumbnail") or metadata.get("thumbnail_url")
        if not thumbnail and cls._is_youtube_host(source):
            vid = cls._extract_youtube_video_id(source)
            if vid:
                thumbnail = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"

        duration_sec = None
        duration_val = metadata.get("duration")
        if duration_val is not None:
            try:
                duration_sec = int(round(float(duration_val)))
            except (ValueError, TypeError):
                duration_sec = None
        if duration_sec is None and cls._is_youtube_host(source):
            duration_sec = cls._youtube_html_duration(source)

        return ResolvedSource(
            source=source,
            kind="track",
            platform=platform,
            title=title,
            tracks=[
                Track(
                    title=title,
                    artist=artist,
                    album=album,
                    duration_seconds=duration_sec,
                    source_url=source,
                    platform=platform,
                    metadata={
                        "metadata_source": metadata.get("metadata_source", "fallback"),
                        "thumbnail": thumbnail,
                        "thumbnail_url": thumbnail,
                        "duration_seconds": duration_sec,
                    },
                )
            ],
        )

    @staticmethod
    def _extract_youtube_video_id(source: str) -> str | None:
        try:
            parsed = urlparse(source)
            netloc = (parsed.netloc or "").lower()
            if "youtu.be" in netloc:
                return parsed.path.strip("/").split("/")[0]
            query = parse_qs(parsed.query)
            if query.get("v"):
                return query["v"][0]
            for seg in ("embed", "v", "shorts"):
                if f"/{seg}/" in parsed.path:
                    return parsed.path.split(f"/{seg}/")[1].split("/")[0].split("?")[0]
        except Exception:
            pass
        return None

    @classmethod
    def _youtube_innertube_metadata(cls, source: str) -> dict:
        vid = cls._extract_youtube_video_id(source)
        if not vid:
            return {}
        try:
            url = "https://www.youtube.com/youtubei/v1/player"
            payload = json.dumps({
                "videoId": vid,
                "context": {
                    "client": {
                        "clientName": "WEB",
                        "clientVersion": "2.20240101.00.00",
                        "hl": "en"
                    }
                }
            }).encode("utf-8")
            req = Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "User-Agent": DEFAULT_USER_AGENT}
            )
            with urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            vd = data.get("videoDetails", {})
            length_sec = int(vd["lengthSeconds"]) if vd.get("lengthSeconds") else None
            title = vd.get("title")
            author = vd.get("author")
            thumbnails = vd.get("thumbnail", {}).get("thumbnails", [])
            thumb_url = thumbnails[-1].get("url") if thumbnails else f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg"
            return {
                "title": title,
                "artist": author,
                "duration": length_sec,
                "thumbnail": thumb_url,
                "thumbnail_url": thumb_url,
                "metadata_source": "innertube"
            }
        except Exception:
            return {}

    @staticmethod
    def _youtube_html_duration(source: str) -> int | None:
        try:
            req = Request(
                source,
                headers={"User-Agent": DEFAULT_USER_AGENT}
            )
            with urlopen(req, timeout=8) as resp:
                html_text = resp.read().decode("utf-8", errors="ignore")
            
            m = re.search(r'"lengthSeconds":"(\d+)"', html_text)
            if m:
                return int(m.group(1))

            m = re.search(r'"approxDurationMs":"(\d+)"', html_text)
            if m:
                return int(m.group(1)) // 1000

            m = re.search(r'itemprop="duration"\s+content="([^"]+)"', html_text)
            if m:
                iso = m.group(1)
                match_iso = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
                if match_iso:
                    h = int(match_iso.group(1) or 0)
                    m_val = int(match_iso.group(2) or 0)
                    s = int(match_iso.group(3) or 0)
                    return h * 3600 + m_val * 60 + s
        except Exception:
            pass
        return None

    @staticmethod
    def _youtube_oembed_metadata(source: str) -> dict[str, str]:
        try:
            data = http_json(
                "https://www.youtube.com/oembed?" + urlencode({"url": source, "format": "json"}),
            )
        except MetadataResolutionError:
            return {}

        return {
            key: value
            for key, value in {
                "title": data.get("title"),
                "artist": data.get("author_name"),
                "thumbnail": data.get("thumbnail_url"),
                "thumbnail_url": data.get("thumbnail_url"),
                "metadata_source": "youtube_oembed",
            }.items()
            if value
        }

    @staticmethod
    def _open_graph_metadata(source: str) -> dict[str, str]:
        try:
            page = http_text(source)
        except MetadataResolutionError:
            return {}

        def meta(*names: str) -> str | None:
            for name in names:
                patterns = [
                    rf'<meta[^>]+property=["\']{re.escape(name)}["\'][^>]+content=["\']([^"\']+)["\']',
                    rf'<meta[^>]+name=["\']{re.escape(name)}["\'][^>]+content=["\']([^"\']+)["\']',
                    rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']{re.escape(name)}["\']',
                    rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']{re.escape(name)}["\']',
                ]
                for pattern in patterns:
                    match = re.search(pattern, page, flags=re.IGNORECASE)
                    if match:
                        return html.unescape(match.group(1)).strip()
            return None

        title = meta("music:song", "og:title", "twitter:title")
        artist = meta("music:musician", "music:creator", "artist", "twitter:creator")
        album = meta("music:album", "album")
        thumbnail = meta("og:image", "og:image:url", "twitter:image", "twitter:image:src")
        duration = meta("video:duration", "music:duration", "duration")

        return {
            key: value
            for key, value in {
                "title": title,
                "artist": artist,
                "album": album,
                "thumbnail": thumbnail,
                "thumbnail_url": thumbnail,
                "duration": duration,
                "metadata_source": "open_graph",
            }.items()
            if value
        }

    @staticmethod
    def _track_from_yt_info(info: dict, source: str) -> Track:
        artists = YtDlpMetadataResolver._artist_values(info)
        artist = ", ".join(artists) if artists else None
        title = info.get("track") or info.get("title") or source
        url = info.get("webpage_url") or info.get("url") or source
        if not is_url(url) and hostname(source) in {"youtube.com", "youtu.be", "music.youtube.com"}:
            video_id = info.get("id") or url
            url = f"https://www.youtube.com/watch?v={video_id}"

        # Clean title if it's a generic file like video.php or raw script name
        cleaned_title = str(title).strip()
        if cleaned_title.lower().endswith((".php", ".html", ".htm", ".jsp", ".asp")) or cleaned_title.lower() in {"video", "download", "watch", "index"}:
            fallback = YtDlpMetadataResolver._fallback_title(source)
            if fallback and not fallback.lower().endswith((".php", ".html", ".htm")):
                cleaned_title = fallback

        # Extract duration
        duration = info.get("duration")
        if duration is not None:
            try:
                duration = int(round(float(duration)))
            except (ValueError, TypeError):
                duration = None
        if duration is None and hostname(source) in {"youtube.com", "youtu.be", "music.youtube.com"}:
            inner_meta = YtDlpMetadataResolver._youtube_innertube_metadata(url or source)
            duration = inner_meta.get("duration") or YtDlpMetadataResolver._youtube_html_duration(url or source)

        # Extract thumbnail
        thumbnail = info.get("thumbnail")
        if not thumbnail and info.get("thumbnails"):
            thumbs = info.get("thumbnails")
            if isinstance(thumbs, list) and thumbs:
                thumbnail = thumbs[-1].get("url")
        if not thumbnail and hostname(source) in {"youtube.com", "youtu.be", "music.youtube.com"}:
            vid_id = info.get("id")
            if not vid_id:
                parsed_u = urlparse(url)
                q_id = parse_qs(parsed_u.query).get("v")
                vid_id = q_id[0] if q_id else (parsed_u.path.strip("/").split("/")[-1] if hostname(source) == "youtu.be" else None)
            if vid_id:
                thumbnail = f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"

        # Extract available resolutions
        available_res = []
        formats = info.get("formats") or []
        if formats:
            heights = set()
            for f in formats:
                h = f.get("height")
                if h and isinstance(h, int) and h >= 144:
                    heights.add(h)
            available_res = [f"{h}p" for h in sorted(heights, reverse=True)]

        return Track(
            title=cleaned_title,
            artist=artist,
            album=info.get("album"),
            duration_seconds=duration,
            source_url=url,
            platform=hostname(source) or "yt-dlp",
            track_number=info.get("playlist_index"),
            metadata={
                "id": info.get("id"),
                "artists": artists,
                "thumbnail": thumbnail,
                "thumbnail_url": thumbnail,
                "duration_seconds": duration,
                "available_resolutions": available_res,
            },
        )

    @staticmethod
    def _artist_values(info: dict) -> list[str]:
        candidates = [
            info.get("artists"),
            info.get("artist"),
            info.get("creators"),
            info.get("creator"),
            info.get("uploader"),
            info.get("channel"),
        ]
        for candidate in candidates:
            values = normalize_artist_values(candidate)
            if values:
                return values
        return []


@dataclass(slots=True)
class SpotifyResolver:
    token: str | None = None

    @staticmethod
    def is_spotify(source: str) -> bool:
        return hostname(source) == "open.spotify.com"

    def can_resolve(self, source: str) -> bool:
        return self.is_spotify(source)

    def resolve(self, source: str) -> ResolvedSource:
        kind, spotify_id = self._parse_url(source)
        try:
            token = self.token or self._client_credentials_token()
        except (DependencyMissingError, MetadataResolutionError):
            return self._resolve_without_api(source, kind, spotify_id)

        if kind == "track":
            track = self._get_json(f"https://api.spotify.com/v1/tracks/{spotify_id}", token)
            return ResolvedSource(source=source, kind="track", platform="spotify", title=track.get("name"), tracks=[self._track(track)])

        if kind == "album":
            album = self._get_json(f"https://api.spotify.com/v1/albums/{spotify_id}", token)
            tracks = []
            for item in album.get("tracks", {}).get("items", []):
                item["album"] = album
                tracks.append(self._track(item))
            return ResolvedSource(source=source, kind="album", platform="spotify", title=album.get("name"), tracks=tracks)

        if kind == "playlist":
            playlist = self._get_json(f"https://api.spotify.com/v1/playlists/{spotify_id}", token)
            tracks = []
            page = playlist.get("tracks", {})
            while page:
                for item in page.get("items", []):
                    track = item.get("track")
                    if track and track.get("type") == "track":
                        tracks.append(self._track(track))
                next_url = page.get("next")
                page = self._get_json(next_url, token) if next_url else None
            return ResolvedSource(source=source, kind="playlist", platform="spotify", title=playlist.get("name"), tracks=tracks)

        raise UnsupportedSourceError(f"Unsupported Spotify URL kind: {kind}")

    @staticmethod
    def _parse_url(source: str) -> tuple[str, str]:
        parsed = urlparse(source)
        match = re.search(r"/(track|album|playlist)/([A-Za-z0-9]+)", parsed.path)
        if not match:
            raise UnsupportedSourceError("Expected a Spotify track, album, or playlist URL.")
        return match.group(1), match.group(2)

    @staticmethod
    def _client_credentials_token() -> str:
        client_id = os.environ.get("SPOTIFY_CLIENT_ID")
        client_secret = os.environ.get("SPOTIFY_CLIENT_SECRET")
        if not client_id or not client_secret:
            raise DependencyMissingError(
                "Spotify metadata needs SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET. "
                "Spotify audio is not downloaded; the API is used only for metadata."
            )

        credentials = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
        payload = urlencode({"grant_type": "client_credentials"}).encode("ascii")
        data = http_json(
            "https://accounts.spotify.com/api/token",
            method="POST",
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            body=payload,
        )
        token = data.get("access_token")
        if not token:
            raise MetadataResolutionError("Spotify token response did not include access_token.")
        return token

    @staticmethod
    def _get_json(url: str, token: str) -> dict:
        return http_json(url, headers={"Authorization": f"Bearer {token}"})

    @staticmethod
    def _track(item: dict) -> Track:
        album = item.get("album") or {}
        images = album.get("images") or []
        thumbnail = images[0].get("url") if images else None
        artist_names = [artist.get("name", "") for artist in item.get("artists", []) if artist.get("name")]
        artists = ", ".join(artist_names)
        external_ids = item.get("external_ids") or {}
        duration_sec = round(item["duration_ms"] / 1000) if item.get("duration_ms") else None
        return Track(
            title=item.get("name") or "Unknown title",
            artist=artists or None,
            album=album.get("name"),
            duration_seconds=duration_sec,
            isrc=external_ids.get("isrc"),
            source_url=(item.get("external_urls") or {}).get("spotify"),
            platform="spotify",
            track_number=item.get("track_number"),
            metadata={
                "spotify_id": item.get("id"),
                "artists": artist_names,
                "thumbnail": thumbnail,
                "thumbnail_url": thumbnail,
                "duration_seconds": duration_sec,
            },
        )

    @staticmethod
    def _resolve_without_api(source: str, kind: str, spotify_id: str) -> ResolvedSource:
        try:
            data = http_json(
                f"https://open.spotify.com/oembed?{urlencode({'url': source})}",
            )
        except MetadataResolutionError:
            raise
        title = data.get("title") or "Spotify item"
        clean_title = SpotifyResolver._clean_oembed_title(title)

        if kind == "track":
            track_title, artist = SpotifyResolver._split_spotify_title(clean_title)
            thumb = data.get("thumbnail_url")
            track = Track(
                title=track_title,
                artist=artist,
                source_url=source,
                platform="spotify",
                metadata={
                    "spotify_id": spotify_id,
                    "artists": normalize_artist_values(artist),
                    "thumbnail": thumb,
                    "thumbnail_url": thumb,
                    "metadata_source": "spotify_oembed",
                },
            )
            return ResolvedSource(source=source, kind="track", platform="spotify", title=track_title, tracks=[track])

        return ResolvedSource(
            source=source,
            kind=kind,
            platform="spotify",
            title=clean_title,
            tracks=[],
        )

    @staticmethod
    def _clean_oembed_title(title: str) -> str:
        title = html.unescape(title).strip()
        return re.sub(r"\s*\|\s*Spotify\s*$", "", title, flags=re.IGNORECASE).strip()

    @staticmethod
    def _split_spotify_title(title: str) -> tuple[str, str | None]:
        patterns = [
            r"^(?P<title>.+?)\s+-\s+song and lyrics by\s+(?P<artist>.+)$",
            r"^(?P<title>.+?)\s+-\s+song by\s+(?P<artist>.+)$",
            r"^(?P<title>.+?)\s+by\s+(?P<artist>.+)$",
        ]
        for pattern in patterns:
            match = re.match(pattern, title, flags=re.IGNORECASE)
            if match:
                return match.group("title").strip(), match.group("artist").strip()
        return title, None


class AppleMusicResolver:
    @staticmethod
    def is_apple(source: str) -> bool:
        host = hostname(source)
        return host in {"music.apple.com", "itunes.apple.com"}

    def can_resolve(self, source: str) -> bool:
        return self.is_apple(source)

    def resolve(self, source: str) -> ResolvedSource:
        track_id = self._track_id(source)
        if not track_id:
            raise UnsupportedSourceError(
                "Apple Music support currently needs a track URL containing an `i=` song id. "
                "Apple playlists require a developer token and are not downloaded from Apple Music."
            )

        data = http_json(f"https://itunes.apple.com/lookup?id={track_id}&entity=song")
        songs = [item for item in data.get("results", []) if item.get("wrapperType") == "track"]
        if not songs:
            raise MetadataResolutionError("Apple/iTunes lookup did not return a song.")

        tracks = [self._track(item) for item in songs]
        return ResolvedSource(source=source, kind="track", platform="apple_music", title=tracks[0].title, tracks=tracks[:1])

    @staticmethod
    def _track_id(source: str) -> str | None:
        parsed = urlparse(source)
        query_id = parse_qs(parsed.query).get("i")
        if query_id:
            return query_id[0]
        match = re.search(r"/(\d+)(?:[/?#]|$)", parsed.path)
        return match.group(1) if match else None

    @staticmethod
    def _track(item: dict) -> Track:
        duration_sec = round(item["trackTimeMillis"] / 1000) if item.get("trackTimeMillis") else None
        thumb = item.get("artworkUrl100") or item.get("artworkUrl60")
        if thumb:
            thumb = thumb.replace("100x100bb", "600x600bb")
        return Track(
            title=item.get("trackName") or "Unknown title",
            artist=item.get("artistName"),
            album=item.get("collectionName"),
            duration_seconds=duration_sec,
            isrc=item.get("isrc"),
            source_url=item.get("trackViewUrl"),
            platform="apple_music",
            track_number=item.get("trackNumber"),
            metadata={
                "itunes_track_id": item.get("trackId"),
                "artists": normalize_artist_values(item.get("artistName")),
                "thumbnail": thumb,
                "thumbnail_url": thumb,
                "duration_seconds": duration_sec,
            },
        )


def normalize_artist_values(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        names = []
        for item in value:
            if isinstance(item, dict):
                item = item.get("name")
            names.extend(normalize_artist_values(item))
        return unique_preserving_order(names)
    if isinstance(value, tuple):
        return normalize_artist_values(list(value))
    if not isinstance(value, str):
        return []

    parts = re.split(r"\s*(?:;|,|\bfeat\.?|\bfeaturing\b|\bwith\b)\s*", value, flags=re.IGNORECASE)
    return unique_preserving_order(part.strip() for part in parts if part.strip())


def unique_preserving_order(values) -> list[str]:
    seen = set()
    result = []
    for value in values:
        key = value.casefold()
        if key not in seen:
            seen.add(key)
            result.append(value)
    return result


def normalize_match_text(value: str | None) -> str:
    value = html.unescape(value or "").casefold()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def similarity_score(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    left_words = set(left.split())
    right_words = set(right.split())
    overlap = len(left_words & right_words)
    union = len(left_words | right_words) or 1
    containment = overlap / max(min(len(left_words), len(right_words)), 1)
    jaccard = overlap / union
    return max(jaccard, containment * 0.85)


def text_or_none(element: ET.Element | None) -> str | None:
    if element is None or element.text is None:
        return None
    value = element.text.strip()
    return value or None


def parse_duration(value: str | None) -> int | None:
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return int(value)
    parts = value.split(":")
    if not all(part.isdigit() for part in parts):
        return None
    seconds = 0
    for part in parts:
        seconds = seconds * 60 + int(part)
    return seconds

SUPPORTED_FORMATS = {"aac", "alac", "flac", "m4a", "mp3", "ogg", "opus", "vorbis", "wav"}
FORMAT_CODECS = {
    "aac": "aac",
    "alac": "alac",
    "flac": "flac",
    "m4a": "m4a",
    "mp3": "mp3",
    "ogg": "vorbis",
    "opus": "opus",
    "vorbis": "vorbis",
    "wav": "wav",
}
QUALITY_VALUES = {
    "best": "0",
    "high": "2",
    "medium": "5",
    "low": "9",
}
VIDEO_QUALITY_HEIGHTS = {
    "144p": 144,
    "240p": 240,
    "360p": 360,
    "480p": 480,
    "720p": 720,
    "1080p": 1080,
    "1440p": 1440,
    "2k": 1440,
    "4k": 2160,
    "2160p": 2160,
    "8k": 4320,
    "4320p": 4320,
    "best": 0,
}


def is_termux() -> bool:
    return bool(os.environ.get("TERMUX_VERSION")) or Path("/data/data/com.termux").exists()

def get_default_download_dir() -> Path:
    if is_termux():
        shared = Path.home() / "storage" / "shared"
        if shared.exists():
            return shared / "Download" / "UniGrab"
        if Path("/sdcard/Download").exists():
            return Path("/sdcard/Download/UniGrab")
        if Path("/sdcard").exists():
            return Path("/sdcard/UniGrab")
    return Path("downloads")


@dataclass(slots=True)
class DownloadOptions:
    media_type: str = "music"
    audio_format: str = "mp3"
    video_format: str = "mp4"
    quality: str = "best"
    video_quality: str = "best"
    output_dir: Path = field(default_factory=get_default_download_dir)
    limit: int | None = None
    direct: bool = False
    dry_run: bool = False
    embed_thumbnail: bool = True
    fragment_threads: int = 4
    cookies_file: str | None = None
    geo_bypass: bool = False
    subtitles: bool = False
    proxy: str | None = None


SUPPORTED_MEDIA_TYPES = {"music", "video"}
SUPPORTED_VIDEO_FORMATS = {"mp4", "mkv", "webm"}
MEDIA_FOLDER_NAMES = {
    "music": "music",
    "video": "videos",
}


@dataclass(slots=True)
class DownloadResult:
    track: Track
    command: list[str]
    output_path: Path | None = None


class DownloadReporter(Protocol):
    def start_collection(self, resolved: ResolvedSource, output_dir: Path, total_tracks: int) -> None:
        ...

    def start_track(self, track: Track, index: int, total_tracks: int) -> None:
        ...

    def progress(self, index: int, total_tracks: int, fraction: float | None) -> None:
        ...

    def finish_track(self, result: DownloadResult, index: int, total_tracks: int) -> None:
        ...


class YtDlpDownloader:
    def download(self, resolved: ResolvedSource, options: DownloadOptions, reporter: DownloadReporter | None = None) -> list[DownloadResult]:
        self._validate_options(options)
        # Auto-inherit the working proxy only for adult / blocked sites, never for YouTube
        if not options.proxy and AutoProxyResolver._working_proxy and not YtDlpMetadataResolver._is_youtube_host(resolved.source):
            options.proxy = AutoProxyResolver._working_proxy
            print(f"[Download] Using auto-resolved proxy: {options.proxy}")
        elif not options.proxy and is_adult_site(resolved.source):
            options.proxy = AutoProxyResolver.get_proxy(target_url=resolved.source)
            if options.proxy:
                print(f"[Download] Auto-resolved proxy for adult site: {options.proxy}")

        output_dir = self.output_dir_for(resolved, options)
        if not options.dry_run:
            ensure_directory(output_dir)
        results = []
        tracks = resolved.tracks[: options.limit] if options.limit else resolved.tracks
        if reporter:
            reporter.start_collection(resolved, output_dir, len(tracks))

        for index, track in enumerate(tracks, start=1):
            if reporter and hasattr(reporter, "is_cancelled") and reporter.is_cancelled():
                break
            self._normalize_track_number(resolved, track, index)
            command = self.build_command(track, options, index=index, output_dir=output_dir)
            result = DownloadResult(track=track, command=command)
            if reporter and options.dry_run:
                reporter.start_track(track, index, len(tracks))
            if not options.dry_run:
                if reporter:
                    reporter.start_track(track, index, len(tracks))
                try:
                    result.output_path = self._run(command, reporter=reporter, index=index, total_tracks=len(tracks))
                except UniGrabError as dl_exc:
                    err_lower = str(dl_exc).lower()
                    # If proxy failed with CONNECT aborted or curl: (56) or tunnel error, drop proxy immediately and retry directly
                    if options.proxy and any(term in err_lower for term in ["proxy", "56", "connect aborted", "tunnel", "failed to perform, curl"]):
                        print(f"[Download] Proxy error ({dl_exc}), retrying directly without proxy...")
                        options.proxy = None
                        command = self.build_command(track, options, index=index, output_dir=output_dir)
                        result.command = command
                        result.output_path = self._run(command, reporter=reporter, index=index, total_tracks=len(tracks))
                    else:
                        conn_terms = [
                            "10054", "104", "111", "connection reset", "connection aborted", 
                            "connection refused", "transport error", "timed out", "timeout", 
                            "remote end closed", "recv failure", "errno", "403", "forbidden", 
                            "unable to download webpage", "http error",
                            "sign in to confirm", "not a bot", "bot", "confirm you're not a bot", 
                            "confirm you’re not a bot", "captcha"
                        ]
                        is_bot = any(t in err_lower for t in ["sign in to confirm", "not a bot", "bot", "captcha"])
                        is_yt = YtDlpMetadataResolver._is_youtube_host(track.source_url or "") or (track.platform in {"youtube.com", "youtu.be", "music.youtube.com"})
                        if is_bot and is_yt:
                            raise
                        elif any(t in err_lower for t in conn_terms) and not is_yt:
                            print(f"[Download] Connection/Access error ({dl_exc}), retrying track with auto-proxy...")
                            AutoProxyResolver.invalidate_proxy()
                            auto_proxy = AutoProxyResolver.get_proxy(
                                target_url=track.source_url, force_refresh=True
                            )
                            if auto_proxy:
                                options.proxy = auto_proxy
                                command = self.build_command(track, options, index=index, output_dir=output_dir)
                                result.command = command
                                result.output_path = self._run(command, reporter=reporter, index=index, total_tracks=len(tracks))
                            else:
                                raise
                        else:
                            raise
                self._tag_file(result.output_path, track)
                if options.media_type == "video":
                    self._download_subtitles(track, options, output_dir, index)
                self._burn_subtitles(result.output_path, options)
                if result.output_path and shutil.which("termux-media-scan"):
                    try:
                        subprocess.run(["termux-media-scan", str(result.output_path)], capture_output=True, timeout=5)
                    except Exception:
                        pass
            if reporter:
                reporter.finish_track(result, index, len(tracks))
            results.append(result)

        return results

    def build_command(self, track: Track, options: DownloadOptions, *, index: int = 1, output_dir: Path | None = None) -> list[str]:
        target = self._target_for_track(track, options)
        stem = self._output_stem(track, index)
        output_template = str((output_dir or options.output_dir) / f"{stem}.%(ext)s")
        is_yt = YtDlpMetadataResolver._is_youtube_host(target) or track.platform in {"youtube.com", "youtu.be", "music.youtube.com"}

        args = [
            *yt_dlp_command(required=not options.dry_run),
            "--ignore-errors",
            "--no-playlist",
            "--format",
            self._format_selector(options),
            "--output",
            output_template,
            "--embed-metadata",
            "--no-mtime",
            "--no-warnings",
            "--progress",
            "--newline",
            "--print",
            "after_move:filepath",
            # Connection robustness flags — match what the metadata resolver uses
            "--no-check-certificates",
            "--legacy-server-connect",
            "--force-ipv4",
            "--retries", "5",
            "--fragment-retries", "5",
            "--socket-timeout", "30",
        ]
        if is_yt:
            args.extend(["--extractor-args", "youtube:player_client=web_safari,web_embedded,default"])
        else:
            args.extend([
                "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                "--referer", "https://www.google.com/",
            ])

        if is_impersonate_available():
            args.extend(["--impersonate", "chrome"])

        # Proxy support — use the proxy that worked during metadata resolution
        if options.proxy:
            args.extend(["--proxy", options.proxy])

        if options.embed_thumbnail and options.media_type == "music":
            args.append("--embed-thumbnail")

        if options.media_type == "music":
            args.extend(
                [
                    "--extract-audio",
                    "--audio-format",
                    self._audio_codec(options.audio_format),
                    "--audio-quality",
                    QUALITY_VALUES[options.quality],
                ]
            )
        else:
            args.extend(["--merge-output-format", options.video_format])
        args.extend(["--concurrent-fragments", str(options.fragment_threads)])

        ffmpeg_path = bundled_ffmpeg_path(required=False)
        if ffmpeg_path:
            args.extend(["--ffmpeg-location", ffmpeg_path])

        if options.cookies_file:
            if options.cookies_file.lower() in ("chrome", "firefox", "edge", "opera", "safari", "vivaldi", "brave"):
                args.extend(["--cookies-from-browser", options.cookies_file.lower()])
            else:
                args.extend(["--cookies", options.cookies_file])
        if options.geo_bypass:
            args.append("--geo-bypass")
        args.append(target)
        return args

    @staticmethod
    def output_dir_for(resolved: ResolvedSource, options: DownloadOptions) -> Path:
        media_dir = options.output_dir / MEDIA_FOLDER_NAMES[options.media_type]
        if resolved.kind in {"playlist", "album"}:
            return media_dir / clean_filename(resolved.title or resolved.kind, fallback=resolved.kind)
        return media_dir

    @staticmethod
    def _target_for_track(track: Track, options: DownloadOptions) -> str:
        if options.direct and track.source_url and is_url(track.source_url):
            return track.source_url
        if track.platform in {"spotify", "apple_music"}:
            return f"ytsearch1:{track.query or track.title}"
        if track.source_url and is_url(track.source_url):
            return track.source_url
        return f"ytsearch1:{track.query or track.title}"

    @staticmethod
    def _output_stem(track: Track, index: int) -> str:
        return clean_filename(track.title)

    @staticmethod
    def _validate_options(options: DownloadOptions) -> None:
        if options.media_type not in SUPPORTED_MEDIA_TYPES:
            raise UniGrabError(f"Unsupported media type `{options.media_type}`. Use one of: {', '.join(sorted(SUPPORTED_MEDIA_TYPES))}.")
        if options.media_type == "music" and options.audio_format not in SUPPORTED_FORMATS:
            raise UniGrabError(f"Unsupported format `{options.audio_format}`. Use one of: {', '.join(sorted(SUPPORTED_FORMATS))}.")
        if options.media_type == "video" and options.video_format not in SUPPORTED_VIDEO_FORMATS:
            raise UniGrabError(f"Unsupported video format `{options.video_format}`. Use one of: {', '.join(sorted(SUPPORTED_VIDEO_FORMATS))}.")
        if options.quality not in QUALITY_VALUES:
            raise UniGrabError(f"Unsupported quality `{options.quality}`. Use one of: {', '.join(QUALITY_VALUES)}.")
        if options.video_quality not in VIDEO_QUALITY_HEIGHTS:
            raise UniGrabError(f"Unsupported video quality `{options.video_quality}`. Use one of: {', '.join(VIDEO_QUALITY_HEIGHTS)}.")
        if options.fragment_threads < 1:
            raise UniGrabError("Download threads must be at least 1.")
        if not options.dry_run:
            yt_dlp_command()
            bundled_ffmpeg_path(required=True)

    @staticmethod
    def _run(
        command: list[str],
        *,
        reporter: DownloadReporter | None = None,
        index: int = 1,
        total_tracks: int = 1,
    ) -> Path | None:
        downloaded_path = YtDlpDownloader._exec_command(command, reporter=reporter, index=index, total_tracks=total_tracks)

        # Detect m3u8/HLS manifests masquerading as video files.
        # Some sites (e.g. pornhat.one) serve HLS playlists from URLs that
        # look like direct .mp4 downloads.  yt-dlp's generic extractor saves
        # the playlist text verbatim, producing a tiny file that isn't playable.
        if downloaded_path and downloaded_path.exists():
            hls_url = YtDlpDownloader._extract_hls_url_if_manifest(downloaded_path)
            if hls_url:
                print(f"[Download] Detected HLS manifest disguised as video — re-downloading from stream...")
                downloaded_path.unlink(missing_ok=True)
                # Rebuild the command replacing the original URL with the HLS URL
                hls_command = YtDlpDownloader._replace_target_url(command, hls_url)
                downloaded_path = YtDlpDownloader._exec_command(hls_command, reporter=reporter, index=index, total_tracks=total_tracks)

        return downloaded_path

    @staticmethod
    def _exec_command(
        command: list[str],
        *,
        reporter: DownloadReporter | None = None,
        index: int = 1,
        total_tracks: int = 1,
    ) -> Path | None:
        """Run a yt-dlp command and return the path of the downloaded file."""
        try:
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
        except FileNotFoundError as exc:
            raise DependencyMissingError("Could not start the Python yt-dlp runner.") from exc

        if reporter and hasattr(reporter, "register_process"):
            reporter.register_process(process)

        output_lines: list[str] = []
        assert process.stdout is not None
        while True:
            if reporter and hasattr(reporter, "is_cancelled") and reporter.is_cancelled():
                try:
                    process.kill()
                except Exception:
                    pass
                break

            line = process.stdout.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            output_lines.append(line)
            if reporter and hasattr(reporter, "log"):
                reporter.log(line)
            fraction = YtDlpDownloader._progress_fraction(line)
            if reporter and fraction is not None:
                reporter.progress(index, total_tracks, fraction)

        return_code = process.wait()
        if reporter and hasattr(reporter, "unregister_process"):
            reporter.unregister_process()

        downloaded_path = None
        for line in reversed(output_lines):
            path = Path(line)
            if path.exists():
                downloaded_path = path
                break

        if not downloaded_path:
            message = "\n".join(output_lines[-20:]).strip()
            if "--impersonate" in command and ("impersonate target" in message.lower() or "curl_cffi" in message.lower()):
                new_cmd = []
                skip_next = False
                for arg in command:
                    if skip_next:
                        skip_next = False
                        continue
                    if arg == "--impersonate":
                        skip_next = True
                        continue
                    new_cmd.append(arg)
                return YtDlpDownloader._exec_command(new_cmd, reporter=reporter, index=index, total_tracks=total_tracks)
            raise UniGrabError(message or f"`yt-dlp` failed; no output file was created (exit code {return_code}).")

        return downloaded_path

    @staticmethod
    def _extract_hls_url_if_manifest(path: Path, max_manifest_bytes: int = 8192) -> str | None:
        """If *path* is a small file whose content is an HLS/m3u8 manifest,
        return the master playlist URL (the redirect target).  Otherwise None."""
        try:
            size = path.stat().st_size
            if size > max_manifest_bytes or size == 0:
                return None
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                head = f.read(max_manifest_bytes)
            if not head.lstrip().startswith("#EXTM3U"):
                return None
            # The file is an m3u8 manifest. Find the first https:// URL in it
            # — that's the real stream URL we need to re-download.
            for line in head.splitlines():
                line = line.strip()
                if line.startswith("http"):
                    return line
            return None
        except Exception:
            return None

    @staticmethod
    def _replace_target_url(command: list[str], new_url: str) -> list[str]:
        """Return a copy of *command* with the trailing URL argument replaced."""
        new_cmd = list(command)
        # The target URL is always the last argument
        if new_cmd:
            new_cmd[-1] = new_url
        return new_cmd

    @staticmethod
    def _progress_fraction(line: str) -> float | None:
        match = re.search(r"\[download\]\s+(\d+(?:\.\d+)?)%", line)
        if not match:
            return None
        return min(float(match.group(1)) / 100, 1.0)

    @staticmethod
    def _normalize_track_number(resolved: ResolvedSource, track: Track, index: int) -> None:
        if resolved.kind == "playlist":
            track.track_number = index
        elif resolved.kind == "album" and track.track_number is None:
            track.track_number = index
        elif resolved.kind == "track":
            track.track_number = None

    @staticmethod
    def _artist_values_from_track(track: Track) -> list[str]:
        metadata_artists = track.metadata.get("artists")
        values = YtDlpDownloader._normalize_artist_values(metadata_artists)
        if values:
            return values
        return YtDlpDownloader._normalize_artist_values(track.artist)

    @staticmethod
    def _normalize_artist_values(value) -> list[str]:
        if not value:
            return []
        if isinstance(value, list):
            names = []
            for item in value:
                if isinstance(item, dict):
                    item = item.get("name")
                names.extend(YtDlpDownloader._normalize_artist_values(item))
            return YtDlpDownloader._unique_values(names)
        if isinstance(value, tuple):
            return YtDlpDownloader._normalize_artist_values(list(value))
        if not isinstance(value, str):
            return []

        parts = re.split(r"\s*(?:;|,|\bfeat\.?|\bfeaturing\b|\bwith\b)\s*", value, flags=re.IGNORECASE)
        return YtDlpDownloader._unique_values(part.strip() for part in parts if part.strip())

    @staticmethod
    def _unique_values(values) -> list[str]:
        seen = set()
        result = []
        for value in values:
            key = value.casefold()
            if key not in seen:
                seen.add(key)
                result.append(value)
        return result

    @staticmethod
    def _audio_codec(audio_format: str) -> str:
        return FORMAT_CODECS[audio_format]

    @staticmethod
    def _format_selector(options: DownloadOptions) -> str:
        if options.media_type == "video":
            height = VIDEO_QUALITY_HEIGHTS[options.video_quality]
            if height == 0:
                return "bestvideo+bestaudio/best"
            return f"bv*[height<={height}]+ba/best[height<={height}]/best"
        return "bestaudio/best"

    @staticmethod
    def _tag_file(output_path: Path | None, track: Track) -> None:
        if not output_path or not output_path.exists():
            return

        try:
            from mutagen import File
        except ImportError:
            return

        try:
            audio = File(output_path, easy=True)
            if audio is None:
                return

            artist_values = YtDlpDownloader._artist_values_from_track(track)
            tags = {
                "title": [track.title],
                "artist": artist_values or None,
                "album": [track.album] if track.album else None,
                "tracknumber": [str(track.track_number)] if track.track_number else None,
                "isrc": [track.isrc] if track.isrc else None,
            }

            changed = False
            for key, value in tags.items():
                if value:
                    try:
                        audio[key] = value
                        changed = True
                    except Exception:
                        continue
                elif key == "tracknumber" and key in audio:
                    try:
                        del audio[key]
                        changed = True
                    except Exception:
                        continue

            if changed:
                audio.save()
        except Exception as exc:
            print(f"Warning: Could not tag audio file: {exc}")

    @staticmethod
    def _download_subtitles(track: Track, options: DownloadOptions, output_dir: Path, index: int) -> None:
        target = YtDlpDownloader._target_for_track(track, options)
        stem = YtDlpDownloader._output_stem(track, index)
        output_template = str(output_dir / f"{stem}.%(ext)s")

        args = [
            *yt_dlp_command(required=False),
            "--skip-download",
            "--write-subs",
            "--output",
            output_template,
            "--no-warnings",
        ]
        ffmpeg_path = bundled_ffmpeg_path(required=False)
        if ffmpeg_path:
            args.extend(["--ffmpeg-location", ffmpeg_path])
        if options.cookies_file:
            if options.cookies_file.lower() in ("chrome", "firefox", "edge", "opera", "safari", "vivaldi", "brave"):
                args.extend(["--cookies-from-browser", options.cookies_file.lower()])
            else:
                args.extend(["--cookies", options.cookies_file])
        if options.geo_bypass:
            args.append("--geo-bypass")
        args.append(target)

        try:
            subprocess.run(
                args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        except Exception:
            pass

    @staticmethod
    def _burn_subtitles(output_path: Path | None, options: DownloadOptions) -> None:
        if not output_path or not output_path.exists() or options.media_type != "video":
            return

        parent_dir = output_path.parent
        stem = output_path.stem

        try:
            files = os.listdir(parent_dir)
        except Exception:
            return

        sub_files = []
        for filename in files:
            name_lower = filename.lower()
            if (name_lower.startswith(stem.lower() + ".") and 
                (name_lower.endswith(".srt") or name_lower.endswith(".vtt"))):
                sub_files.append(parent_dir / filename)

        if not sub_files:
            return

        sub_file = None
        for f in sub_files:
            if ".en." in f.name.lower():
                sub_file = f
                break
        if not sub_file:
            sub_file = sub_files[0]

        import uuid
        unique_id = uuid.uuid4().hex[:8]

        temp_video_in = parent_dir / f"__temp_in_{unique_id}.mp4"
        temp_sub_in = parent_dir / f"__temp_sub_{unique_id}{sub_file.suffix.lower()}"
        temp_srt = parent_dir / f"__temp_sub_{unique_id}.srt"
        temp_video_out = parent_dir / f"__temp_out_{unique_id}.mp4"

        ffmpeg_path = bundled_ffmpeg_path(required=True)

        try:
            output_path.rename(temp_video_in)
            shutil.copy2(sub_file, temp_sub_in)

            if temp_sub_in.suffix.lower() == ".vtt":
                subprocess.run(
                    [ffmpeg_path, "-y", "-i", temp_sub_in.name, temp_srt.name],
                    cwd=parent_dir,
                    check=True,
                    capture_output=True,
                )
            else:
                shutil.copy2(temp_sub_in, temp_srt)

            subprocess.run(
                [
                    ffmpeg_path,
                    "-y",
                    "-i",
                    temp_video_in.name,
                    "-vf",
                    f"subtitles={temp_srt.name}",
                    "-c:v",
                    "libx264",
                    "-crf",
                    "23",
                    "-preset",
                    "veryfast",
                    "-c:a",
                    "copy",
                    temp_video_out.name,
                ],
                cwd=parent_dir,
                check=True,
                capture_output=True,
            )

            if temp_video_out.exists():
                temp_video_out.replace(output_path)

        except Exception as exc:
            if temp_video_in.exists() and not output_path.exists():
                try:
                    temp_video_in.rename(output_path)
                except Exception:
                    pass
            print(f"\nWarning: Failed to burn subtitles into video: {exc}")

        finally:
            for path in [temp_video_in, temp_sub_in, temp_srt, temp_video_out]:
                if path and path.exists():
                    try:
                        path.unlink()
                    except Exception:
                        pass

            for f in sub_files:
                try:
                    f.unlink()
                except Exception:
                    pass
            if sub_file.suffix.lower() == ".vtt":
                try:
                    (parent_dir / (sub_file.stem + ".srt")).unlink()
                except Exception:
                    pass

REQUIRED_PACKAGES = {
    "yt_dlp": "yt-dlp",
    "imageio_ffmpeg": "imageio-ffmpeg",
    "mutagen": "mutagen",
}


def ensure_dependencies() -> None:
    missing = [
        pip_name
        for module_name, pip_name in REQUIRED_PACKAGES.items()
        if importlib.util.find_spec(module_name) is None
    ]
    if not missing:
        return

    print(f"Installing missing dependencies: {', '.join(missing)} ...")
    try:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--quiet", *missing],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        message = (exc.stderr or exc.stdout or "").strip()
        print(f"Auto-install failed: {message}", file=sys.stderr)
        print(f"Please run manually: python -m pip install -r requirements.txt", file=sys.stderr)
        raise SystemExit(1)
    except FileNotFoundError:
        print("Could not find pip. Please run: python -m pip install -r requirements.txt", file=sys.stderr)
        raise SystemExit(1)

    importlib.invalidate_caches()
    print("Dependencies installed successfully.\n")


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        return interactive()

    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command in {"download", "metadata"}:
            ensure_dependencies()
        if args.command == "doctor":
            return doctor()
        if args.command == "formats":
            return formats()
        if args.command == "sources":
            return sources()
        if args.command == "metadata":
            return metadata(args)
        if args.command == "download":
            return download(args)
    except UniGrabError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130

    parser.print_help()
    return 1


BANNER = r"""
                _                 __    
  __  ______   (_)___ __________ _/ /_   
 / / / / __ \ / / __ `/ ___/ __ `/ __ \  
/ /_/ / / / // / /_/ / /  / /_/ / /_/ /  
\__,_/_/ /_//_/\__, /_/   \__,_/_.___/   
              /____/                     
"""


def interactive() -> int:
    print(BANNER)
    print("Enter q, quit, or exit at any prompt to close.\n")

    while True:
        try:
            mode = prompt_mode()
            if mode is None:
                return 0
            source = input(f"Enter the {source_prompt_for_mode(mode)} : ").strip()
        except EOFError:
            print()
            return 0
        except KeyboardInterrupt:
            print("\nInterrupted.")
            return 130

        if source.lower() in {"q", "quit", "exit"}:
            return 0
        if not source:
            print("No link entered.\n")
            continue

        try:
            ensure_dependencies()
            media_type = media_type_from_mode(mode)
            resolved = ResolverRegistry(media_type=media_type).resolve(source)
            print_interactive_metadata(resolved, media_type)
            options = DownloadOptions(
                media_type=media_type,
                output_dir=get_default_download_dir(),
                cookies_file=os.environ.get("UNIGRAB_COOKIES"),
            )
            reporter = ReferenceDownloadReporter(options)
            YtDlpDownloader().download(resolved, options, reporter=reporter)
        except UniGrabError as exc:
            print(f"error: {exc}")
        print()


def prompt_mode() -> str | None:
    print("Select download type:")
    print("  1. Music")
    print("  2. Video")
    choice = input("Enter choice [1-2/m/v] : ").strip().lower()
    if choice in {"q", "quit", "exit"}:
        return None
    modes = {
        "1": "m",
        "m": "m",
        "music": "m",
        "2": "v",
        "v": "v",
        "video": "v",
    }
    mode = modes.get(choice)
    if mode:
        return mode
    print("Please choose 1, 2, m, or v.\n")
    return prompt_mode()


def source_prompt_for_mode(mode: str) -> str:
    return {
        "m": "Song/Album/Playlist URL",
        "v": "Video URL",
    }[mode]


def print_interactive_metadata(resolved: ResolvedSource, media_type: str) -> None:
    print()
    if len(resolved.tracks) == 1:
        track = resolved.tracks[0]
        title_label = {
            "music": "Song name",
            "video": "Video name",
        }[media_type]
        if media_type == "video":
            lines = [
                (title_label, track.title),
                ("Channel", track.artist),
                ("Duration", format_duration(track.duration_seconds)),
            ]
        else:
            lines = [
                (title_label, track.title),
                ("Artist(s) name", track.artist),
                ("Composer", metadata_value(track, "composer", "creator")),
                ("Album name", track.album or resolved.title),
                ("Year", metadata_value(track, "year", "release_year", "release_date")),
                ("Has lyrics?", metadata_bool(track, "has_lyrics", "lyrics")),
            ]
    else:
        title_label = {
            "music": "Playlist name",
            "video": "Playlist name",
        }[media_type]
        lines = [
            (title_label, resolved.title or resolved.source),
            ("Track count", str(len(resolved.tracks))),
            ("Source", resolved.platform),
        ]

    width = max(len(label) for label, _ in lines)
    for label, value in lines:
        if value:
            print(f"{label.rjust(width)} : {value}")
    print()


def metadata_value(track: Track, *keys: str) -> str | None:
    for key in keys:
        value = track.metadata.get(key)
        if isinstance(value, list):
            value = ", ".join(str(item) for item in value if item)
        if value:
            return str(value)
    return None


def metadata_bool(track: Track, *keys: str) -> str | None:
    for key in keys:
        value = track.metadata.get(key)
        if value is not None:
            return str(bool(value)).lower()
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="unigrab",
        description="UniGrab downloads music and videos.",
        epilog="Modes: m=music, v=video",
    )
    subparsers = parser.add_subparsers(dest="command")

    metadata_parser = subparsers.add_parser("metadata", help="Resolve metadata for a URL or search query.")
    metadata_parser.add_argument("source")
    metadata_parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")

    download_parser = subparsers.add_parser(
        "download",
        help="Download music or video media.",
    )
    download_parser.add_argument("mode", choices=["m", "v"], help="What to download: m=music, v=video.")
    download_parser.add_argument("source", help="URL, playlist URL, or search text.")
    download_parser.add_argument("--format", default="mp3", choices=sorted(SUPPORTED_FORMATS), help="Output audio format.")
    download_parser.add_argument("--video-format", default="mp4", choices=sorted(SUPPORTED_VIDEO_FORMATS), help="Output video container.")
    download_parser.add_argument("--quality", default="best", choices=list(QUALITY_VALUES), help="Audio conversion quality.")
    download_parser.add_argument("--video-quality", default="best", choices=list(VIDEO_QUALITY_HEIGHTS), help="Video quality: 144p to 8k, or 'best' for highest available.")
    download_parser.add_argument("--out", default=None, help="Output directory.")
    download_parser.add_argument("--limit", type=int, help="Limit playlist/album downloads.")
    download_parser.add_argument("--direct", action="store_true", help="Download the resolved source URL directly instead of searching.")
    download_parser.add_argument("--dry-run", action="store_true", help="Preview the download command without running it.")
    download_parser.add_argument("--no-thumbnail", action="store_true", help="Do not embed thumbnails.")
    download_parser.add_argument("--threads", type=int, default=4, help="Concurrent fragment download threads.")

    download_parser.add_argument("--cookies", default=None, help="Path to cookies.txt file (Netscape format) for authenticated downloads.")
    download_parser.add_argument("--geo-bypass", action="store_true", help="Bypass geographic restrictions on content.")
    download_parser.add_argument("--proxy", default=None, help="Proxy URL for download (e.g. socks5://host:port or http://host:port).")

    subparsers.add_parser("doctor", help="Check required runtime components.")
    subparsers.add_parser("formats", help="List supported output formats and quality levels.")
    subparsers.add_parser("sources", help="List all supported sites and sources.")
    return parser


def metadata(args: argparse.Namespace) -> int:
    resolved = ResolverRegistry().resolve(args.source)
    if args.json:
        print(json.dumps(resolved.to_dict(), indent=2, ensure_ascii=False))
        return 0

    print(f"{resolved.platform} {resolved.kind}: {resolved.title or resolved.source}")
    for index, track in enumerate(resolved.tracks, start=1):
        artist = f"{track.artist} - " if track.artist else ""
        album = f" [{track.album}]" if track.album else ""
        print(f"{index:02d}. {artist}{track.title}{album}")
    return 0


def download(args: argparse.Namespace) -> int:
    media_type = media_type_from_mode(args.mode)
    resolved = ResolverRegistry(media_type=media_type).resolve(args.source)
    cookies = args.cookies or os.environ.get("UNIGRAB_COOKIES")
    options = DownloadOptions(
        audio_format=args.format,
        video_format=args.video_format,
        media_type=media_type,
        quality=args.quality,
        video_quality=args.video_quality,
        output_dir=Path(args.out) if args.out else get_default_download_dir(),
        limit=args.limit,
        direct=args.direct,
        dry_run=args.dry_run,
        embed_thumbnail=not args.no_thumbnail,
        fragment_threads=args.threads,
        cookies_file=cookies,
        geo_bypass=args.geo_bypass,
        proxy=getattr(args, "proxy", None),
    )
    reporter = None if args.dry_run else ConsoleDownloadReporter(options)
    results = YtDlpDownloader().download(resolved, options, reporter=reporter)
    if args.dry_run:
        for result in results:
            print(shell_join(result.command))
    return 0


def media_type_from_mode(mode: str) -> str:
    return {"m": "music", "v": "video"}[mode]

class ConsoleDownloadReporter:
    def __init__(self, options: DownloadOptions) -> None:
        self.options = options
        self.last_line_length = 0

    def start_collection(self, resolved: ResolvedSource, output_dir: Path, total_tracks: int) -> None:
        if self.options.media_type == "video":
            label = "Video playlist" if total_tracks > 1 else "Video"
        else:
            label = "Playlist" if total_tracks > 1 else "Song"
        print(f"{label}: {resolved.title or resolved.source}")
        print(f"Tracks: {total_tracks}")
        if self.options.media_type == "video":
            print(f"Format: {self.options.video_format} video ({self.options.video_quality})")
        else:
            print(f"Format: {self.options.audio_format} audio ({self.options.quality})")
        print(f"Folder: {output_dir}")

    def start_track(self, track: Track, index: int, total_tracks: int) -> None:
        print()
        heading = f"Track {index}/{total_tracks}" if total_tracks > 1 else "Track"
        print(heading)
        self._metadata_line("Title", track.title)
        self._metadata_line("Artist", track.artist)
        self._metadata_line("Album", track.album)
        self._metadata_line("#", str(track.track_number) if track.track_number else None)
        self._metadata_line("Duration", format_duration(track.duration_seconds))
        self._metadata_line("ISRC", track.isrc)
        self.progress(index, total_tracks, 0.0)

    def progress(self, index: int, total_tracks: int, fraction: float | None) -> None:
        columns = shutil.get_terminal_size().columns
        if total_tracks > 1:
            bar_width = max(10, min(100, (columns - 33) // 2))
            current = progress_bar(fraction, width=bar_width)
            current_fraction = fraction or 0.0
            overall_fraction = ((index - 1) + current_fraction) / total_tracks
            line = f"Current {current}  Overall {progress_bar(overall_fraction, width=bar_width)}"
        else:
            bar_width = max(10, min(100, columns - 16))
            current = progress_bar(fraction, width=bar_width)
            line = f"Current {current}"
        self._rewrite_line(line)

    def finish_track(self, result: DownloadResult, index: int, total_tracks: int) -> None:
        self.progress(index, total_tracks, 1.0)
        print()
        if result.output_path:
            print(f"Downloaded: {result.output_path}")
        else:
            print("Downloaded")

    def _metadata_line(self, label: str, value: str | None) -> None:
        if value:
            print(f"  {label}: {value}")

    def _rewrite_line(self, line: str) -> None:
        padding = " " * max(self.last_line_length - len(line), 0)
        sys.stdout.write(f"\r{line}{padding}")
        sys.stdout.flush()
        self.last_line_length = len(line)


class ReferenceDownloadReporter:
    def __init__(self, options: DownloadOptions) -> None:
        self.options = options
        self.last_line_length = 0

    def start_collection(self, resolved: ResolvedSource, output_dir: Path, total_tracks: int) -> None:
        if self.options.media_type == "music" and self.options.embed_thumbnail:
            print("Downloading the cover...")
            print()

    def start_track(self, track: Track, index: int, total_tracks: int) -> None:
        label = "Downloading"
        if total_tracks > 1:
            print(f"{label} : {index}. {track.title}...")
        else:
            print(f"{label} : {track.title}...")
        self.last_line_length = 0
        self.progress(index, total_tracks, 0.0)

    def progress(self, index: int, total_tracks: int, fraction: float | None) -> None:
        columns = shutil.get_terminal_size().columns
        if total_tracks > 1:
            bar_width = max(10, min(100, (columns - 35) // 2))
            current = progress_bar(fraction, width=bar_width)
            current_fraction = fraction or 0.0
            overall_fraction = ((index - 1) + current_fraction) / total_tracks
            line = f"  Current {current}  Overall {progress_bar(overall_fraction, width=bar_width)}"
        else:
            bar_width = max(10, min(100, columns - 18))
            current = progress_bar(fraction, width=bar_width)
            line = f"  Current {current}"
        self._rewrite_line(line)

    def finish_track(self, result: DownloadResult, index: int, total_tracks: int) -> None:
        self.progress(index, total_tracks, 1.0)
        print()
        if self.options.media_type == "music":
            print("Tagging metadata...")
        print("Done.")

    def _rewrite_line(self, line: str) -> None:
        padding = " " * max(self.last_line_length - len(line), 0)
        sys.stdout.write(f"\r{line}{padding}")
        sys.stdout.flush()
        self.last_line_length = len(line)


def progress_bar(fraction: float | None, width: int = 100) -> str:
    if fraction is None:
        return f"[{'?' * width}]   --%"
    fraction = max(0.0, min(fraction, 1.0))
    filled = round(width * fraction)
    empty = width - filled
    percent = round(fraction * 100)
    return f"[{'#' * filled}{'-' * empty}] {percent:3d}%"


def format_duration(seconds: int | float | None) -> str | None:
    if seconds is None:
        return None
    seconds = round(seconds)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def doctor() -> int:
    yt_dlp_status = python_package_status("yt_dlp")
    ffmpeg_path = bundled_ffmpeg_path(required=False)
    ffmpeg_status = ffmpeg_path or "missing"

    print(f"download engine: {yt_dlp_status}")
    print(f"bundled ffmpeg: {ffmpeg_status}")

    return 0 if yt_dlp_status == "installed" and ffmpeg_path else 1


def formats() -> int:
    print("Audio formats: " + ", ".join(sorted(SUPPORTED_FORMATS)))
    print("Video formats: " + ", ".join(sorted(SUPPORTED_VIDEO_FORMATS)))
    print("Audio quality: " + ", ".join(QUALITY_VALUES))
    print("Video quality: " + ", ".join(VIDEO_QUALITY_HEIGHTS))
    return 0


def shell_join(command: list[str]) -> str:
    return " ".join(quote_arg(part) for part in command)


def quote_arg(value: str) -> str:
    if not value or any(char.isspace() or char in '"&()[]{}^=;!+\',' for char in value):
        return "'" + value.replace("'", "''") + "'"
    return value



def sources() -> int:
    """List all supported sites and sources."""
    print("UniGrab Supported Sources")
    print("=" * 50)
    print()
    print("Built-in Resolvers:")
    print("  - Spotify          (tracks, albums, playlists)")
    print("  - Apple Music      (tracks via iTunes API)")
    print("  - Internet Archive (archive.org public domain media)")
    print("  - M3U/M3U8         (IPTV playlists, HLS streams, local files)")
    print()

    try:
        import yt_dlp
        extractors = yt_dlp.list_extractors()
        site_names = sorted({
            e.IE_NAME.split(":")[0]
            for e in extractors
            if hasattr(e, "IE_NAME")
            and e.IE_NAME not in {"generic", "Generic"}
            and not e.IE_NAME.startswith("generic:")
        })
        print(f"yt-dlp Supported Sites ({len(site_names)} extractors):")
        col_width = max(len(name) for name in site_names) + 2
        cols = max(1, 80 // col_width)
        for i in range(0, len(site_names), cols):
            row = site_names[i:i + cols]
            print("  " + "".join(name.ljust(col_width) for name in row))
    except ImportError:
        print("yt-dlp Sites: (install yt-dlp to see full list)")
        print("  Supports 1,800+ public websites including YouTube, Suno AI, Udio,")
        print("  SoundCloud, Bandcamp, Vimeo, Twitch, Reddit, Twitter/X, TikTok, and more.")
    print()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
