#!/usr/bin/env python3
import datetime
import json
import os
import random
import re
import threading
import time
import pymysql
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, urlparse

DATA_FILE = "/var/lib/learnpark/codes.json"
BOARD_FILE = "/var/lib/learnpark/leaderboard.json"
ANALYTICS_FILE = "/var/lib/learnpark/analytics.json"

def _load_env_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())
    except Exception:
        pass


_load_env_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
DAILY_REWARD_CAP = int(os.environ.get("DAILY_REWARD_CAP", "10"))
IP_24H_CAP = int(os.environ.get("IP_24H_CAP", "2"))
ADMIN_PWD = os.environ.get("LEARNPARK_ADMIN_PWD", "learnboy2026")
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LOCK = threading.Lock()
BJ_TZ = datetime.timezone(datetime.timedelta(hours=8))

BOT_KEYWORDS = (
    "googlebot",
    "bingbot",
    "baiduspider",
    "bytespider",
    "yandexbot",
    "ahrefsbot",
    "semrushbot",
    "petalbot",
)

GAME_LABELS = {
    "home": "🏠 乐园大厅主页",
    "melon-merge": "🍉 萌果大合成",
    "star-survivor": "💠 星穹幸存者",
    "poetry-feihua": "🏮 古诗飞花令",
    "chinese-idiom": "📜 成语小状元",
    "math-defense": "🏰 算力防线",
    "english-raiden": "✈️ 语音英语",
    "typing": "🚀 雷电太空打字",
}


def norm_code(raw):
    return re.sub(r"[^A-Z0-9]", "", str(raw or "").upper())


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_db():
    if not os.path.exists(DATA_FILE):
        seed = {
            "codes": {
                "LP2026VIP": {
                    "display": "LP-2026-VIP",
                    "note": "默认测试/自用码",
                    "maxUses": 10,
                    "usedCount": 0,
                    "devices": [],
                    "createdAt": int(time.time() * 1000),
                    "lastUsedAt": None,
                }
            }
        }
        save_json(DATA_FILE, seed)
        return seed
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def load_board():
    if not os.path.exists(BOARD_FILE):
        empty = {"records": [], "profiles": {}}
        save_json(BOARD_FILE, empty)
        return empty
    with open(BOARD_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
        data.setdefault("records", [])
        data.setdefault("profiles", {})
        return data


def load_analytics():
    if not os.path.exists(ANALYTICS_FILE):
        empty = {
            "days": {},
            "totals": {"pv": 0, "dwellSec": 0},
            "allDevices": [],
            "recent": [],
        }
        save_json(ANALYTICS_FILE, empty)
        return empty
    try:
        with open(ANALYTICS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    data.setdefault("days", {})
    data.setdefault("totals", {"pv": 0, "dwellSec": 0})
    data.setdefault("allDevices", [])
    data.setdefault("recent", [])
    return data


def ensure_day_bucket(an, date_str):
    days = an.setdefault("days", {})
    if date_str not in days:
        days[date_str] = {
            "pv": 0,
            "dwellSec": 0,
            "uvDevices": [],
            "sessions": [],
            "games": {},
        }
    d = days[date_str]
    d.setdefault("pv", 0)
    d.setdefault("dwellSec", 0)
    d.setdefault("uvDevices", [])
    d.setdefault("sessions", [])
    d.setdefault("games", {})
    return d


def ensure_game_bucket(day_bucket, game):
    games = day_bucket.setdefault("games", {})
    if game not in games:
        games[game] = {
            "pv": 0,
            "dwellSec": 0,
            "uvDevices": [],
        }
    g = games[game]
    g.setdefault("pv", 0)
    g.setdefault("dwellSec", 0)
    g.setdefault("uvDevices", [])
    return g


def add_unique_capped(arr, item, cap=25000):
    if not item:
        return
    if item not in arr and len(arr) < cap:
        arr.append(item)


def detect_device_type(ua):
    low = (ua or "").lower()
    if "ipad" in low or "tablet" in low:
        return "平板"
    if any(k in low for k in ("iphone", "android", "mobile", "harmony")):
        return "手机"
    return "电脑"


def is_crawler(ua):
    low = (ua or "").lower()
    return any(k in low for k in BOT_KEYWORDS)


def compute_analytics_summary(an, profiles):
    now_dt = datetime.datetime.now(BJ_TZ)
    today_date = now_dt.date()
    today_str = today_date.strftime("%Y-%m-%d")
    yesterday_str = (today_date - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    days_map = an.get("days", {})

    def summarize_dates(date_list):
        pv = 0
        dwell = 0
        uv_set = set()
        sess_set = set()
        games_agg = {}
        for ds in date_list:
            b = days_map.get(ds)
            if not b:
                continue
            pv += int(b.get("pv", 0))
            dwell += int(b.get("dwellSec", 0))
            uv_set.update(b.get("uvDevices", []))
            sess_set.update(b.get("sessions", []))
            for gk, gb in b.get("games", {}).items():
                ga = games_agg.setdefault(
                    gk, {"pv": 0, "dwellSec": 0, "uvSet": set()}
                )
                ga["pv"] += int(gb.get("pv", 0))
                ga["dwellSec"] += int(gb.get("dwellSec", 0))
                ga["uvSet"].update(gb.get("uvDevices", []))

        uv_cnt = len(uv_set)
        ranking = []
        for gk, ga in games_agg.items():
            guv = len(ga["uvSet"])
            gpv = ga["pv"]
            gdwell = ga["dwellSec"]
            ranking.append(
                {
                    "game": gk,
                    "label": GAME_LABELS.get(gk, gk),
                    "pv": gpv,
                    "uv": guv,
                    "dwellSec": gdwell,
                    "avgDwellSec": round(gdwell / guv, 1) if guv > 0 else 0,
                }
            )
        ranking.sort(key=lambda x: (x["pv"], x["dwellSec"]), reverse=True)
        return {
            "pv": pv,
            "uv": uv_cnt,
            "sessions": len(sess_set),
            "dwellSec": dwell,
            "avgDwellSec": round(dwell / uv_cnt, 1) if uv_cnt > 0 else 0,
            "games": ranking,
        }

    last7_dates = [
        (today_date - datetime.timedelta(days=i)).strftime("%Y-%m-%d")
        for i in range(7)
    ]
    last30_dates = [
        (today_date - datetime.timedelta(days=i)).strftime("%Y-%m-%d")
        for i in range(30)
    ]
    all_dates = sorted(days_map.keys())

    today_sum = summarize_dates([today_str])
    yesterday_sum = summarize_dates([yesterday_str])
    last7_sum = summarize_dates(last7_dates)
    last30_sum = summarize_dates(last30_dates)
    all_sum = summarize_dates(all_dates)

    # Lifetime totals include any pruned dates older than 90 days
    lifetime_pv = max(int(an.get("totals", {}).get("pv", 0)), all_sum["pv"])
    lifetime_dwell = max(
        int(an.get("totals", {}).get("dwellSec", 0)), all_sum["dwellSec"]
    )
    lifetime_uv = max(len(an.get("allDevices", [])), all_sum["uv"])
    all_sum["pv"] = lifetime_pv
    all_sum["dwellSec"] = lifetime_dwell
    all_sum["uv"] = lifetime_uv
    all_sum["avgDwellSec"] = (
        round(lifetime_dwell / lifetime_uv, 1) if lifetime_uv > 0 else 0
    )

    # 14-day daily chart series (oldest -> newest)
    daily_series = []
    for i in range(13, -1, -1):
        d_obj = today_date - datetime.timedelta(days=i)
        ds = d_obj.strftime("%Y-%m-%d")
        b = days_map.get(ds, {})
        dpv = int(b.get("pv", 0))
        duv = len(b.get("uvDevices", []))
        ddwell = int(b.get("dwellSec", 0))
        daily_series.append(
            {
                "date": ds,
                "label": "{}/{}".format(d_obj.month, d_obj.day),
                "pv": dpv,
                "uv": duv,
                "dwellSec": ddwell,
                "avgDwellSec": round(ddwell / duv, 1) if duv > 0 else 0,
            }
        )

    recent_out = []
    for item in reversed(an.get("recent", [])[-50:]):
        did = item.get("deviceId", "")
        short_id = did[-6:] if len(did) > 6 else (did or "anon")
        nick = profiles.get(did, "")
        gk = item.get("game", "home")
        recent_out.append(
            {
                "ts": item.get("ts", 0),
                "lastTs": item.get("lastTs", item.get("ts", 0)),
                "game": gk,
                "gameLabel": GAME_LABELS.get(gk, gk),
                "deviceShort": short_id,
                "nickname": nick,
                "dwellSec": int(item.get("dwellSec", 0)),
                "screen": item.get("screen", ""),
                "deviceType": item.get("deviceType", "设备"),
            }
        )

    return {
        "ok": True,
        "serverTime": now_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "todayDate": today_str,
        "yesterday": yesterday_sum,
        "ranges": {
            "today": today_sum,
            "7d": last7_sum,
            "30d": last30_sum,
            "all": all_sum,
        },
        "dailySeries": daily_series,
        "recent": recent_out,
    }


def db_conn():
    return pymysql.connect(
        host=os.environ.get("MYSQL_HOST", "127.0.0.1"),
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        user=os.environ.get("MYSQL_USER", "learnpark"),
        password=os.environ.get("MYSQL_PASSWORD", ""),
        database=os.environ.get("MYSQL_DATABASE", "learnpark"),
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=5,
        cursorclass=pymysql.cursors.DictCursor,
    )


def ensure_ref_user(cur, device_id, nickname=""):
    nickname = (nickname or "")[:32]
    for _ in range(8):
        cur.execute("SELECT * FROM lp_referral_users WHERE device_id=%s", (device_id,))
        row = cur.fetchone()
        if row:
            if nickname and nickname != row["nickname"]:
                cur.execute("UPDATE lp_referral_users SET nickname=%s WHERE device_id=%s", (nickname, device_id))
                row["nickname"] = nickname
            return row
        code = "".join(random.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(6))
        try:
            cur.execute(
                "INSERT INTO lp_referral_users (device_id, ref_code, nickname) VALUES (%s,%s,%s)",
                (device_id, code, nickname or "小飞侠"),
            )
        except pymysql.err.IntegrityError:
            continue
    raise RuntimeError("cannot allocate ref code")


def ref_profile_json(row, fresh=0):
    return {
        "ok": True,
        "refCode": row["ref_code"],
        "totalReferrals": int(row["total_referrals"]),
        "rewards": {
            "reviveHearts": int(row["revive_hearts"]),
            "melonUpgrade": int(row["melon_upgrade"]),
            "melonShake": int(row["melon_shake"]),
        },
        "newlyReceived": int(fresh),
    }


REWARD_COLS = {
    "reviveHearts": "revive_hearts",
    "melonUpgrade": "melon_upgrade",
    "melonShake": "melon_shake",
}


def gen_one(existing):
    for _ in range(100):
        part1 = "".join(random.choice(ALPHABET) for _ in range(4))
        part2 = "".join(random.choice(ALPHABET) for _ in range(4))
        norm = "LP" + part1 + part2
        if norm not in existing:
            return norm, "LP-{}-{}".format(part1, part2)
    raise RuntimeError("Failed to generate unique code")


def period_start_ms(period):
    now = datetime.datetime.now(BJ_TZ)
    if period == "day":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        monday = now - datetime.timedelta(days=now.weekday())
        start = monday.replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp() * 1000)


def compute_board(board_data, game, period, device_id=""):
    since_ms = period_start_ms(period)
    profiles = board_data.get("profiles", {})
    best_by_player = {}
    for rec in board_data.get("records", []):
        if rec.get("game") != game:
            continue
        if rec.get("ts", 0) < since_ms:
            continue
        did = rec.get("deviceId") or rec.get("nickname") or "anon"
        prev = best_by_player.get(did)
        if prev is None or (rec.get("score", 0), rec.get("kills", 0)) > (
            prev.get("score", 0),
            prev.get("kills", 0),
        ):
            best_by_player[did] = rec

    ranked = list(best_by_player.values())
    ranked.sort(
        key=lambda r: (r.get("score", 0), r.get("kills", 0), -r.get("ts", 0)),
        reverse=True,
    )

    items = []
    my_rank = None
    my_entry = None
    for idx, r in enumerate(ranked, 1):
        did = r.get("deviceId", "")
        nick = profiles.get(did) or r.get("nickname") or "神秘小飞侠"
        entry = {
            "rank": idx,
            "nickname": nick,
            "score": r.get("score", 0),
            "kills": r.get("kills", 0),
            "wpm": r.get("wpm", 0),
            "acc": r.get("acc", 100),
            "maxCombo": r.get("maxCombo", 0),
            "grade": r.get("grade", ""),
            "ts": r.get("ts", 0),
            "isMe": bool(device_id and did == device_id),
        }
        if idx <= 20:
            items.append(entry)
        if device_id and did == device_id:
            my_rank = idx
            my_entry = entry

    return {
        "items": items,
        "myRank": my_rank,
        "myEntry": my_entry,
        "totalPlayers": len(ranked),
    }


def sanitize_nick(raw):
    s = re.sub(r"[\r\n\t<>]", "", str(raw or "")).strip()
    return s[:12] if s else "神秘小飞侠"


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0 or length > 65536:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def check_admin(self):
        pwd = self.headers.get("X-Admin-Password", "")
        if pwd != ADMIN_PWD:
            self.send_json(401, {"ok": False, "error": "管理密码错误"})
            return False
        return True

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/health":
            return self.send_json(200, {"ok": True})

        if path == "/api/leaderboard":
            game = (qs.get("game", ["english"])[0] or "english").strip()
            if game not in (
                "english",
                "math",
                "typing",
                "chinese",
                "poetry",
                "survivor",
                "melon",
            ):
                game = "english"
            period = (qs.get("period", ["day"])[0] or "day").strip()
            if period not in ("day", "week", "month"):
                period = "day"
            device_id = (qs.get("deviceId", [""])[0] or "").strip()[:80]
            with LOCK:
                bd = load_board()
                result = compute_board(bd, game, period, device_id)
            result["ok"] = True
            result["game"] = game
            result["period"] = period
            return self.send_json(200, result)

        if path == "/api/admin/codes":
            if not self.check_admin():
                return
            with LOCK:
                db = load_db()
                items = list(db.get("codes", {}).values())
            items.sort(key=lambda x: x.get("createdAt", 0), reverse=True)
            return self.send_json(200, {"ok": True, "codes": items})

        if path == "/api/referral/me":
            device_id = (qs.get("deviceId", [""])[0] or "").strip()[:64]
            nick_raw = qs.get("nickname", [""])[0]
            nickname = sanitize_nick(nick_raw) if nick_raw else ""
            if not device_id:
                return self.send_json(400, {"ok": False, "error": "missing deviceId"})
            try:
                conn = db_conn()
                try:
                    with conn.cursor() as cur:
                        row = ensure_ref_user(cur, device_id, nickname)
                        fresh = int(row["pending_new"])
                        if fresh:
                            cur.execute("UPDATE lp_referral_users SET pending_new=0 WHERE device_id=%s", (device_id,))
                    conn.commit()
                finally:
                    conn.close()
            except Exception:
                return self.send_json(503, {"ok": False, "error": "db unavailable"})
            return self.send_json(200, ref_profile_json(row, fresh))

        if path == "/api/admin/analytics":
            if not self.check_admin():
                return
            with LOCK:
                an = load_analytics()
                bd = load_board()
                summary = compute_analytics_summary(an, bd.get("profiles", {}))
            return self.send_json(200, summary)

        self.send_json(404, {"ok": False, "error": "Not found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        body = self.read_json()

        if path == "/api/track":
            ua = self.headers.get("User-Agent", "")
            if is_crawler(ua):
                return self.send_json(200, {"ok": True, "skipped": "bot"})

            event = str(body.get("event", "") or "").strip()[:32]
            if not event:
                return self.send_json(200, {"ok": True})

            device_id = str(body.get("deviceId", "") or "").strip()[:64] or "d_anon"
            session_id = str(body.get("sessionId", "") or "").strip()[:64]
            raw_game = str(body.get("game", "home") or "home").lower()
            game = re.sub(r"[^a-z0-9_-]", "", raw_game)[:32] or "home"
            screen = str(body.get("screen", "") or "").strip()[:24]
            try:
                dwell_sec = max(
                    0, min(600, int(round(float(body.get("dwellSec", 0) or 0))))
                )
            except Exception:
                dwell_sec = 0

            device_type = detect_device_type(ua)
            now_dt = datetime.datetime.now(BJ_TZ)
            today_str = now_dt.strftime("%Y-%m-%d")
            now_ms = int(now_dt.timestamp() * 1000)

            with LOCK:
                an = load_analytics()
                day = ensure_day_bucket(an, today_str)
                g_rec = ensure_game_bucket(day, game)

                add_unique_capped(day["uvDevices"], device_id, 25000)
                add_unique_capped(g_rec["uvDevices"], device_id, 25000)
                add_unique_capped(an["allDevices"], device_id, 60000)
                if session_id:
                    add_unique_capped(day["sessions"], session_id, 30000)

                is_view = event in ("page_view", "game_open")
                if is_view:
                    day["pv"] = int(day.get("pv", 0)) + 1
                    g_rec["pv"] = int(g_rec.get("pv", 0)) + 1
                    an["totals"]["pv"] = int(an["totals"].get("pv", 0)) + 1

                if dwell_sec > 0:
                    day["dwellSec"] = int(day.get("dwellSec", 0)) + dwell_sec
                    g_rec["dwellSec"] = int(g_rec.get("dwellSec", 0)) + dwell_sec
                    an["totals"]["dwellSec"] = (
                        int(an["totals"].get("dwellSec", 0)) + dwell_sec
                    )

                recent = an.setdefault("recent", [])
                if is_view:
                    recent.append(
                        {
                            "ts": now_ms,
                            "lastTs": now_ms,
                            "event": event,
                            "game": game,
                            "deviceId": device_id,
                            "sessionId": session_id,
                            "dwellSec": dwell_sec,
                            "screen": screen,
                            "deviceType": device_type,
                        }
                    )
                elif dwell_sec > 0:
                    matched = False
                    for item in reversed(recent):
                        same_actor = (
                            session_id and item.get("sessionId") == session_id
                        ) or (item.get("deviceId") == device_id)
                        if same_actor and item.get("game") == game:
                            item["dwellSec"] = int(item.get("dwellSec", 0)) + dwell_sec
                            item["lastTs"] = now_ms
                            matched = True
                            break
                    if not matched:
                        recent.append(
                            {
                                "ts": now_ms,
                                "lastTs": now_ms,
                                "event": event,
                                "game": game,
                                "deviceId": device_id,
                                "sessionId": session_id,
                                "dwellSec": dwell_sec,
                                "screen": screen,
                                "deviceType": device_type,
                            }
                        )

                an["recent"] = recent[-80:]

                days_keys = sorted(an.get("days", {}).keys())
                while len(days_keys) > 90:
                    oldest = days_keys.pop(0)
                    an["days"].pop(oldest, None)

                save_json(ANALYTICS_FILE, an)

            return self.send_json(200, {"ok": True})

        if path == "/api/referral/activate":
            device_id = str(body.get("deviceId", "") or "").strip()[:64]
            ref_code = re.sub(r"[^a-z0-9]", "", str(body.get("refCode", "") or "").lower())[:12]
            nickname = sanitize_nick(body.get("nickname", ""))
            game = re.sub(r"[^a-z0-9_-]", "", str(body.get("game", "home") or "home").lower())[:32] or "home"
            if not device_id or not ref_code:
                return self.send_json(400, {"ok": False, "error": "missing params"})
            xff = self.headers.get("X-Real-IP") or (self.headers.get("X-Forwarded-For", "").split(",")[0].strip())
            ip = (xff or self.client_address[0])[:64]
            try:
                conn = db_conn()
                try:
                    with conn.cursor() as cur:
                        cur.execute("SELECT device_id FROM lp_referral_users WHERE ref_code=%s", (ref_code,))
                        inv = cur.fetchone()
                        if not inv:
                            conn.rollback()
                            return self.send_json(200, {"ok": False, "code": "INVALID_CODE", "error": "邀请码无效"})
                        inviter_dev = inv["device_id"]
                        if inviter_dev == device_id:
                            conn.rollback()
                            return self.send_json(200, {"ok": False, "code": "SELF_REFERRAL"})
                        ensure_ref_user(cur, device_id, nickname)
                        cur.execute(
                            "SELECT COUNT(*) AS c FROM lp_referral_events WHERE client_ip=%s AND rewarded=1 "
                            "AND created_at >= NOW() - INTERVAL 1 DAY", (ip,))
                        ip_cnt = int(cur.fetchone()["c"])
                        cur.execute(
                            "SELECT COUNT(*) AS c FROM lp_referral_events WHERE inviter_device=%s AND rewarded=1 "
                            "AND created_at >= NOW() - INTERVAL 1 DAY", (inviter_dev,))
                        inviter_cnt = int(cur.fetchone()["c"])
                        rewarded = 1 if (ip_cnt < IP_24H_CAP and inviter_cnt < DAILY_REWARD_CAP) else 0
                        try:
                            cur.execute(
                                "INSERT INTO lp_referral_events (inviter_device, invitee_device, ref_code, game_id, client_ip, rewarded) "
                                "VALUES (%s,%s,%s,%s,%s,%s)",
                                (inviter_dev, device_id, ref_code, game, ip, rewarded))
                        except pymysql.err.IntegrityError:
                            conn.rollback()
                            return self.send_json(200, {"ok": False, "code": "ALREADY_ATTRIBUTED"})
                        if rewarded:
                            cur.execute(
                                "UPDATE lp_referral_users SET total_referrals=total_referrals+1, "
                                "revive_hearts=revive_hearts+1, melon_upgrade=melon_upgrade+1, "
                                "melon_shake=melon_shake+1, pending_new=pending_new+1 WHERE device_id=%s",
                                (inviter_dev,))
                        else:
                            cur.execute(
                                "UPDATE lp_referral_users SET total_referrals=total_referrals+1 WHERE device_id=%s",
                                (inviter_dev,))
                    conn.commit()
                finally:
                    conn.close()
            except Exception:
                return self.send_json(503, {"ok": False, "error": "db unavailable"})
            return self.send_json(200, {"ok": True})

        if path == "/api/referral/consume":
            device_id = str(body.get("deviceId", "") or "").strip()[:64]
            col = REWARD_COLS.get(str(body.get("rewardType", "") or ""))
            if not col or not device_id:
                return self.send_json(400, {"ok": False, "error": "invalid"})
            try:
                conn = db_conn()
                try:
                    with conn.cursor() as cur:
                        cur.execute(
                            "UPDATE lp_referral_users SET {c}={c}-1 WHERE device_id=%s AND {c}>0".format(c=col),
                            (device_id,))
                        ok = cur.rowcount > 0
                    conn.commit()
                finally:
                    conn.close()
            except Exception:
                return self.send_json(503, {"ok": False, "error": "db unavailable"})
            return self.send_json(200, {"ok": ok})

        if path == "/api/score":
            game = str(body.get("game", "") or "").strip()
            if game not in (
                "english",
                "math",
                "typing",
                "chinese",
                "poetry",
                "survivor",
                "melon",
            ):
                return self.send_json(400, {"ok": False, "error": "invalid game"})
            try:
                score = int(body.get("score", 0) or 0)
                kills = int(body.get("kills", 0) or 0)
                wpm = int(body.get("wpm", 0) or 0)
                acc = int(body.get("acc", 100) or 100)
                max_combo = int(body.get("maxCombo", 0) or 0)
            except Exception:
                return self.send_json(400, {"ok": False, "error": "invalid numbers"})
            if score <= 0 or score > 2000000:
                return self.send_json(200, {"ok": False, "error": "score out of range"})

            device_id = str(body.get("deviceId", "") or "").strip()[:80] or "anon"
            nickname = sanitize_nick(body.get("nickname", ""))
            grade = str(body.get("grade", "") or "").strip()[:12]
            now_ms = int(time.time() * 1000)
            cutoff_ms = now_ms - 35 * 86400 * 1000

            with LOCK:
                bd = load_board()
                bd["profiles"][device_id] = nickname
                records = [
                    r for r in bd.get("records", []) if r.get("ts", 0) >= cutoff_ms
                ]
                records.append(
                    {
                        "game": game,
                        "deviceId": device_id,
                        "nickname": nickname,
                        "grade": grade,
                        "score": score,
                        "kills": max(0, min(50000, kills)),
                        "wpm": max(0, min(600, wpm)),
                        "acc": max(0, min(100, acc)),
                        "maxCombo": max(0, min(5000, max_combo)),
                        "ts": now_ms,
                    }
                )
                bd["records"] = records[-5000:]
                save_json(BOARD_FILE, bd)
                r_day = compute_board(bd, game, "day", device_id)["myRank"]
                r_week = compute_board(bd, game, "week", device_id)["myRank"]
                r_month = compute_board(bd, game, "month", device_id)["myRank"]

            return self.send_json(
                200,
                {
                    "ok": True,
                    "rankDay": r_day,
                    "rankWeek": r_week,
                    "rankMonth": r_month,
                },
            )

        if path == "/api/profile":
            device_id = str(body.get("deviceId", "") or "").strip()[:80]
            nickname = sanitize_nick(body.get("nickname", ""))
            if not device_id:
                return self.send_json(400, {"ok": False, "error": "missing deviceId"})
            with LOCK:
                bd = load_board()
                bd["profiles"][device_id] = nickname
                save_json(BOARD_FILE, bd)
            return self.send_json(200, {"ok": True, "nickname": nickname})

        if path == "/api/redeem":
            code = norm_code(body.get("code", ""))
            device_id = str(body.get("deviceId", "") or "").strip()[:80]
            if not code:
                return self.send_json(200, {"ok": False, "error": "请输入激活码"})
            with LOCK:
                db = load_db()
                entry = db.get("codes", {}).get(code)
                if not entry:
                    return self.send_json(
                        200, {"ok": False, "error": "激活码无效，请核对后重试"}
                    )
                devices = entry.setdefault("devices", [])
                if device_id and device_id in devices:
                    rem = max(0, entry.get("maxUses", 1) - entry.get("usedCount", 0))
                    return self.send_json(
                        200, {"ok": True, "alreadyUnlocked": True, "remaining": rem}
                    )
                if entry.get("usedCount", 0) >= entry.get("maxUses", 1):
                    return self.send_json(
                        200,
                        {
                            "ok": False,
                            "error": "该激活码已达到使用次数上限，请联系老师获取新码",
                        },
                    )
                entry["usedCount"] = entry.get("usedCount", 0) + 1
                if device_id:
                    devices.append(device_id)
                entry["lastUsedAt"] = int(time.time() * 1000)
                save_json(DATA_FILE, db)
                rem = max(0, entry.get("maxUses", 1) - entry.get("usedCount", 0))
            return self.send_json(200, {"ok": True, "remaining": rem})

        if path == "/api/admin/generate":
            if not self.check_admin():
                return
            count = max(1, min(30, int(body.get("count", 1) or 1)))
            max_uses = max(1, min(50, int(body.get("maxUses", 2) or 2)))
            note = str(body.get("note", "") or "").strip()[:60]
            created = []
            with LOCK:
                db = load_db()
                codes_map = db.setdefault("codes", {})
                now_ms = int(time.time() * 1000)
                for _ in range(count):
                    norm, display = gen_one(codes_map)
                    rec = {
                        "display": display,
                        "note": note,
                        "maxUses": max_uses,
                        "usedCount": 0,
                        "devices": [],
                        "createdAt": now_ms,
                        "lastUsedAt": None,
                    }
                    codes_map[norm] = rec
                    created.append(rec)
                save_json(DATA_FILE, db)
            return self.send_json(200, {"ok": True, "created": created})

        if path == "/api/admin/delete":
            if not self.check_admin():
                return
            code = norm_code(body.get("code", ""))
            with LOCK:
                db = load_db()
                codes_map = db.get("codes", {})
                if code in codes_map:
                    del codes_map[code]
                    save_json(DATA_FILE, db)
                    return self.send_json(200, {"ok": True})
            return self.send_json(200, {"ok": False, "error": "激活码不存在"})

        self.send_json(404, {"ok": False, "error": "Not found"})


if __name__ == "__main__":
    load_db()
    load_board()
    load_analytics()
    server = ThreadedHTTPServer(("127.0.0.1", 3456), Handler)
    server.serve_forever()
