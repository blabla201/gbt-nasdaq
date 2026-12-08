"""
GBT NASDAQ - Alpaca IEX 1-minute alert bot
Alerts only: this program DOES NOT place orders.

Setup:
1) Copy .env.example to .env and add your Alpaca paper API key/secret.
2) Install requirements: pip install -r requirements.txt
3) Run: python live_alert_bot.py
"""

import asyncio
import logging
import os
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque, Dict, Optional

import requests
from dotenv import load_dotenv
from alpaca.data.live import StockDataStream
from alpaca.data.enums import DataFeed

load_dotenv()

API_KEY = os.getenv("ALPACA_API_KEY", "").strip()
API_SECRET = os.getenv("ALPACA_API_SECRET", "").strip()
FEED_NAME = os.getenv("ALPACA_DATA_FEED", "iex").strip().lower()
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "").strip()
WATCHLIST = [
    s.strip().upper()
    for s in os.getenv(
        "WATCHLIST", "RETO,PLCE,AIXI,ANTW, NVDA,TSLA,AMD,SOFI"
    ).split(",")
    if s.strip()
]
MIN_PRICE = float(os.getenv("MIN_PRICE", "0.50"))
MAX_PRICE = float(os.getenv("MAX_PRICE", "30"))
MIN_SCORE = int(os.getenv("MIN_SCORE", "70"))
COOLDOWN_SECONDS = int(os.getenv("COOLDOWN_SECONDS", "900"))

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("gbt-nasdaq")


@dataclass
class BarPoint:
    close: float
    high: float
    low: float
    volume: float
    timestamp: float


history: Dict[str, Deque[BarPoint]] = defaultdict(lambda: deque(maxlen=100))
last_alert: Dict[str, float] = {}


def ema(values, period: int) -> Optional[float]:
    if len(values) < period:
        return None
    alpha = 2 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = alpha * value + (1 - alpha) * result
    return result


def calculate_signal(symbol: str):
    bars = list(history[symbol])
    if len(bars) < 22:
        return None

    closes = [b.close for b in bars]
    highs = [b.high for b in bars]
    volumes = [b.volume for b in bars]
    last = bars[-1]

    ema9 = ema(closes, 9)
    ema20 = ema(closes, 20)
    if ema9 is None or ema20 is None:
        return None

    # Approximate intraday VWAP using the bars retained in memory.
    total_volume = sum(b.volume for b in bars)
    vwap = (
        sum(b.close * b.volume for b in bars) / total_volume
        if total_volume > 0 else last.close
    )

    prior_high = max(highs[-21:-1])
    prior_avg_volume = sum(volumes[-21:-1]) / 20 if len(volumes) >= 21 else 0
    relative_volume = last.volume / prior_avg_volume if prior_avg_volume > 0 else 0

    score = 0
    reasons = []
    if last.close > ema9 > ema20:
        score += 25
        reasons.append("EMA9>EMA20")
    if last.close > vwap:
        score += 15
        reasons.append("VWAP üstü")
    if last.close > prior_high:
        score += 30
        reasons.append("20 bar tepe kırılımı")
    if relative_volume >= 2:
        score += 20
        reasons.append(f"Hacim {relative_volume:.1f}x")
    elif relative_volume >= 1.5:
        score += 10
        reasons.append(f"Hacim {relative_volume:.1f}x")
    if len(closes) >= 6 and last.close > closes[-6]:
        score += 10
        reasons.append("5 bar momentum")

    if not (MIN_PRICE <= last.close <= MAX_PRICE):
        return None
    if score < MIN_SCORE:
        return None

    # Simple volatility-based reference levels; not trade instructions.
    recent_ranges = [b.high - b.low for b in bars[-14:]]
    atr_proxy = sum(recent_ranges) / len(recent_ranges)
    stop = max(0.01, last.close - 1.5 * atr_proxy)
    risk = max(0.01, last.close - stop)
    target1 = last.close + 2 * risk
    target2 = last.close + 3 * risk

    return {
        "score": score,
        "price": last.close,
        "stop": stop,
        "target1": target1,
        "target2": target2,
        "rvol": relative_volume,
        "reasons": ", ".join(reasons),
    }


def send_alert(symbol: str, signal: dict):
    now = time.time()
    if now - last_alert.get(symbol, 0) < COOLDOWN_SECONDS:
        return

    message = (
        f"GBT NASDAQ | {symbol}\n"
        f"Fiyat: ${signal['price']:.2f} | Skor: {signal['score']}/100\n"
        f"Referans stop: ${signal['stop']:.2f}\n"
        f"2R hedef: ${signal['target1']:.2f} | 3R hedef: ${signal['target2']:.2f}\n"
        f"Neden: {signal['reasons']}\n"
        "Bilgi amaçlı alarmdır; otomatik emir gönderilmez."
    )
    log.info("\n%s", message)

    if NTFY_TOPIC:
        try:
            response = requests.post(
                f"https://ntfy.sh/{NTFY_TOPIC}",
                data=message.encode("utf-8"),
                headers={"Title": f"NASDAQ alarm: {symbol}", "Priority": "high"},
                timeout=10,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            log.error("ntfy gönderilemedi (%s): %s", symbol, exc)
            return

    last_alert[symbol] = now


async def on_bar(bar):
    symbol = bar.symbol
    point = BarPoint(
        close=float(bar.close),
        high=float(bar.high),
        low=float(bar.low),
        volume=float(bar.volume),
        timestamp=bar.timestamp.timestamp(),
    )
    history[symbol].append(point)
    signal = calculate_signal(symbol)
    if signal:
        send_alert(symbol, signal)


def main():
    if not API_KEY or not API_SECRET:
        raise SystemExit(
            "ALPACA_API_KEY veya ALPACA_API_SECRET eksik. "
            ".env.example dosyasını .env olarak kopyalayıp bilgileri ekle."
        )
    if not WATCHLIST:
        raise SystemExit("WATCHLIST boş. .env dosyasına sembol ekle.")

    feed = DataFeed.IEX if FEED_NAME == "iex" else DataFeed.SIP
    stream = StockDataStream(API_KEY, API_SECRET, feed=feed)
    stream.subscribe_bars(on_bar, *WATCHLIST)

    log.info("GBT NASDAQ başlatıldı | Feed=%s | İzlenen hisseler=%s", FEED_NAME, WATCHLIST)
    log.info("Bu sürüm yalnızca alarm üretir; emir göndermez.")
    stream.run()


if __name__ == "__main__":
    main()
