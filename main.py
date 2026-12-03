import os
import io
import re
import json
import warnings
import traceback
import math
import requests
import zipfile
import numpy as np
import pandas as pd
import yfinance as yf
# pandas_ta is optional in GitHub Actions.
# Fallback keeps RSI / MACD running when pandas_ta is not installed.
try:
    import pandas_ta as ta
except ModuleNotFoundError:
    ta = None

import scipy.optimize as sco
from supabase import create_client, Client
from google import genai
from google.genai import types
from scripts.jensen_alpha import compute_jensen_alpha_regression
from scripts.tail_inference import compute_tail_bootstrap_ci
from scripts.evt_robustness import compute_evt_robustness

warnings.filterwarnings('ignore')


def generate_gemini_json(client, model_name, prompt):
    """Generate JSON with model-compatible reasoning controls."""
    if str(model_name).startswith(("gemini-3", "gemini-4")):
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            thinking_config=types.ThinkingConfig(thinking_level="high"),
        )
    else:
        # Gemini 2.5 does not support thinking_level; retain dynamic thinking.
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            thinking_config=types.ThinkingConfig(thinking_budget=-1),
        )
    return client.models.generate_content(model=model_name, contents=prompt, config=config)

# ==========================================
# Optional technical-analysis fallback
# ==========================================
class _TAFallback:
    """Minimal pandas_ta-compatible fallback for the RSI/MACD indicators used here."""

    @staticmethod
    def rsi(close, length=14):
        try:
            raw = pd.Series(close)
            series = pd.Series(close, dtype="float64").dropna()
            if len(series) < max(length + 1, 3):
                return pd.Series([50.0] * len(raw), index=raw.index)

            delta = series.diff()
            gain = delta.clip(lower=0)
            loss = -delta.clip(upper=0)

            avg_gain = gain.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()
            avg_loss = loss.ewm(alpha=1 / length, min_periods=length, adjust=False).mean()

            rs = avg_gain / avg_loss.replace(0, np.nan)
            out = 100 - (100 / (1 + rs))
            out = out.replace([np.inf, -np.inf], np.nan).fillna(50.0)
            return out
        except Exception:
            raw = pd.Series(close)
            return pd.Series([50.0] * len(raw), index=raw.index)

    @staticmethod
    def macd(close, fast=12, slow=26, signal=9):
        try:
            raw = pd.Series(close)
            series = pd.Series(close, dtype="float64").dropna()
            if len(series) < max(slow + signal, 3):
                return pd.DataFrame({
                    "MACD_12_26_9": [0.0] * len(raw),
                    "MACDh_12_26_9": [0.0] * len(raw),
                    "MACDs_12_26_9": [0.0] * len(raw),
                }, index=raw.index)

            ema_fast = series.ewm(span=fast, adjust=False).mean()
            ema_slow = series.ewm(span=slow, adjust=False).mean()
            macd_line = ema_fast - ema_slow
            signal_line = macd_line.ewm(span=signal, adjust=False).mean()
            hist = macd_line - signal_line

            return pd.DataFrame({
                "MACD_12_26_9": macd_line,
                "MACDh_12_26_9": hist,
                "MACDs_12_26_9": signal_line,
            })
        except Exception:
            raw = pd.Series(close)
            return pd.DataFrame({
                "MACD_12_26_9": [0.0] * len(raw),
                "MACDh_12_26_9": [0.0] * len(raw),
                "MACDs_12_26_9": [0.0] * len(raw),
            }, index=raw.index)


if ta is None:
    ta = _TAFallback()

# ==========================================
# Google Sheet ticker whitelist
# ==========================================
GOOGLE_SHEET_TICKER_CSV_URL_DEFAULT = "https://docs.google.com/spreadsheets/d/1cVoE67-mR9lQQLn4FE_GYftAOAR2RjvaL3MgqIUQ880/export?format=csv&gid=0"

def normalize_ticker_symbol(value):
    """Return one canonical portfolio ticker across ledger, Sheet, and analytics."""
    if value is None:
        return ""
    t = str(value).strip().upper()
    if not t or t in {"NAN", "NONE", "NULL", "-"}:
        return ""
    if t.startswith("__") and t.endswith("__"):
        return ""

    # Google Finance-style Taiwan symbols are aliases, not distinct assets.
    # Support 4-6 digit Taiwan stock/ETF codes plus optional suffix letters
    # (e.g. 2317, 00981A, 00675L) and keep one canonical portfolio namespace.
    for prefix in ("TPE:", "TWSE:", "TPEX:"):
        if t.startswith(prefix):
            candidate = t.split(":", 1)[1].strip()
            if re.fullmatch(r"\d{4,6}[A-Z]?", candidate):
                t = candidate
            break

    match = re.fullmatch(r"(\d{4,6}[A-Z]?)\.(TW|TWO)", t)
    if match:
        t = match.group(1)
    return t

def load_google_sheet_ticker_whitelist():
    """
    Load a one-column Google Sheet ticker whitelist.

    Expected sheet:
    - Column name can be `ticker`, `Ticker`, `代號`, `標的`, or no header.
    - Values are normalized to uppercase strings.
    - This controls the active universe only; shares/current weight still come from Supabase ledger.
    """
    url = os.getenv("GOOGLE_SHEET_TICKER_CSV_URL", "").strip() or GOOGLE_SHEET_TICKER_CSV_URL_DEFAULT
    if not url:
        print("📄 Google Sheet ticker whitelist disabled: no URL", flush=True)
        return []

    try:
        df = pd.read_csv(url)
        if df.empty:
            print("📄 Google Sheet ticker whitelist empty", flush=True)
            return []

        normalized_cols = {str(c).strip().lower(): c for c in df.columns}
        col = None
        for candidate in ["ticker", "symbol", "代號", "標的"]:
            if candidate.lower() in normalized_cols:
                col = normalized_cols[candidate.lower()]
                break

        if col is None:
            # If the sheet has a single column but no recognized header, use the first column.
            if len(df.columns) == 1:
                col = df.columns[0]
            else:
                print(
                    "⚠️ Google Sheet ticker whitelist ignored: missing ticker column. "
                    f"columns={list(df.columns)}",
                    flush=True
                )
                return []

        tickers = []
        for value in df[col].tolist():
            t = normalize_ticker_symbol(value)
            if t:
                tickers.append(t)

        # Stable de-duplication while preserving sheet order.
        seen = set()
        unique = []
        for t in tickers:
            if t not in seen:
                unique.append(t)
                seen.add(t)

        print(
            "📄 Google Sheet ticker whitelist loaded: "
            + (", ".join(unique) if unique else "NONE"),
            flush=True
        )
        return unique

    except Exception as exc:
        print(f"⚠️ Google Sheet ticker whitelist failed, fallback to ledger active holdings: {exc}", flush=True)
        return []



import shutil
try:
    # 針對 GitHub Actions (Linux) 或 Mac 的快取路徑
    cache_path = os.path.join(os.path.expanduser('~'), '.cache', 'yfinance')
    if os.path.exists(cache_path):
        shutil.rmtree(cache_path)

    # 針對 Windows 系統的快取路徑
    windows_cache = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'yfinance')
    if os.path.exists(windows_cache):
        shutil.rmtree(windows_cache)
except Exception:
    pass

# ==========================================
# 1. 讀取環境變數與初始化
# ==========================================
try:
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        raise ValueError("環境變數遺失：SUPABASE_URL 或 SUPABASE_SERVICE_ROLE_KEY 未設定")
    supabase: Client = create_client(url, key)
except Exception as e:
    print(f"🔥 初始化失敗:\n{traceback.format_exc()}", flush=True)
    exit(1)

# ==========================================
# 1.5 總經規則引擎
# ==========================================
def _is_missing(x):
    if x is None: return True
    try:
        if isinstance(x, str) and not x.strip(): return True
        v = float(x)
        return math.isnan(v)
    except Exception: return True

def _num(x, default=None):
    if _is_missing(x): return default
    try: return float(x)
    except Exception: return default

def score_yield_curve(v): return 2 if _num(v)>1 else 1 if _num(v)>0 else -1 if _num(v)>-0.5 else -2
def score_hy_spread(v): return -2 if _num(v)>5 else -1 if _num(v)>=3 else 1 if _num(v)>=1.5 else 2
def score_vix(v, z=0): return -2 if _num(v)>30 or _num(z)>2.5 else -1 if _num(v)>=20 or _num(z)>1.5 else 1 if _num(v)>=12 else 2
def score_dxy(v): return -1 if _num(v)>105 else 1 if _num(v)<95 else 0
def score_btc_mom(v): return 2 if _num(v)>10 else 1 if _num(v)>=0 else -1 if _num(v)>-10 else -2
def score_oil(v): return -1 if _num(v)>90 else 1 if _num(v)<60 else 0
def score_copper_gold_ratio(v): return 1 if _num(v)>=0.25 else 0 if _num(v)>=0.15 else -1
def score_move(v, z=0): return -2 if _num(v)>120 or _num(z)>2.5 else -1 if _num(v)>=100 or _num(z)>1.5 else 1 if _num(v)>=80 else 2
def score_iwm_spy(v): return 2 if _num(v)>3 else 1 if _num(v)>=0 else -1 if _num(v)>-3 else -2
def score_xlu_xly(v): return -2 if _num(v)>3 else -1 if _num(v)>=0 else 1 if _num(v)>-3 else 2
def score_vxn(v, z=0): return -2 if _num(v)>35 or _num(z)>2.5 else -1 if _num(v)>=25 or _num(z)>1.5 else 1 if _num(v)>=15 else 2
def score_vvix(v, z=0): return -2 if _num(v)>115 or _num(z)>2.5 else -1 if _num(v)>=100 or _num(z)>1.5 else 1 if _num(v)>=80 else 2
def score_hyg_tlt(v): return -2 if _num(v)<-3 else -1 if _num(v)<0 else 1 if _num(v)<3 else 2
def score_dbc_mom(v): return -2 if _num(v)>8 else -1 if _num(v)>3 else 1 if _num(v)>-5 else 2
def score_soxx_spy(v): return 2 if _num(v)>5 else 1 if _num(v)>0 else -1 if _num(v)>-3 else -2
def score_liquidity(v): return -2 if _num(v)>0.5 else -1 if _num(v)>0.2 else 1 if _num(v)>-0.1 else 2
def score_rsp_spy(v): return 2 if _num(v)>2 else 1 if _num(v)>0 else -1 if _num(v)>-2 else -2
def score_kre_spy(v): return 1 if _num(v)>1 else -2 if _num(v)<-5 else -1 if _num(v)<-2 else 0
def score_aud_jpy(v): return 2 if _num(v)>3 else 1 if _num(v)>0 else -2 if _num(v)<-3 else -1
def score_pcr(v, z=0): return -2 if _num(v)>1.2 or _num(z)>2.0 else -1 if _num(v)>1.0 or _num(z)>1.0 else 2 if _num(v)<0.8 else 1
def score_sys_corr(v): return -3 if _num(v)>0.85 else -1 if _num(v)>0.70 else 2 if _num(v)<0.30 else 0


MACRO_SIGNAL_SPECS = {
    "move_index": {"label": "利率隱含波動率（MOVE）", "raw": "move_index", "z": "move_z", "domain": "rates", "domain_label": "利率", "unit": ""},
    "yield_curve": {"label": "殖利率曲線", "raw": "yield_curve", "domain": "rates", "domain_label": "利率", "unit": "pp"},
    "sys_corr": {"label": "跨資產系統相關性", "raw": "sys_corr", "domain": "correlation", "domain_label": "相關性", "unit": ""},
    "vix": {"label": "權益隱含波動率（VIX）", "raw": "vix", "z": "vix_z", "domain": "volatility", "domain_label": "波動率", "unit": ""},
    "vxn": {"label": "Nasdaq 隱含波動率（VXN）", "raw": "vxn", "z": "vxn_z", "domain": "volatility", "domain_label": "波動率", "unit": ""},
    "vvix": {"label": "波動率的波動率（VVIX）", "raw": "vvix", "z": "vvix_z", "domain": "volatility", "domain_label": "波動率", "unit": ""},
    "put_call_ratio": {"label": "Put/Call Ratio", "raw": "put_call_ratio", "z": "pcr_z", "domain": "volatility", "domain_label": "波動率", "unit": ""},
    "rsp_spy_mom": {"label": "市場廣度（RSP/SPY）", "raw": "rsp_spy_mom", "domain": "breadth", "domain_label": "市場廣度", "unit": "%"},
    "soxx_spy_mom": {"label": "半導體相對動能（SOXX/SPY）", "raw": "soxx_spy_mom", "domain": "breadth", "domain_label": "市場廣度", "unit": "%"},
    "iwm_spy_mom": {"label": "小型股相對動能（IWM/SPY）", "raw": "iwm_spy_mom", "domain": "breadth", "domain_label": "市場廣度", "unit": "%"},
    "kre_spy_mom": {"label": "區域銀行相對動能（KRE/SPY）", "raw": "kre_spy_mom", "domain": "breadth", "domain_label": "市場廣度", "unit": "%"},
    "xlu_xly_mom": {"label": "防禦/循環相對動能（XLU/XLY）", "raw": "xlu_xly_mom", "domain": "breadth", "domain_label": "市場廣度", "unit": "%"},
    "hy_spread": {"label": "高收益債信用利差", "raw": "hy_spread", "domain": "credit", "domain_label": "信用", "unit": "%"},
    "hyg_tlt_mom": {"label": "信用/長債相對動能（HYG/TLT）", "raw": "hyg_tlt_mom", "domain": "credit", "domain_label": "信用", "unit": "%"},
    "liquidity_spread": {"label": "流動性利差", "raw": "liquidity_spread", "domain": "liquidity", "domain_label": "流動性/美元", "unit": ""},
    "dxy": {"label": "美元指數（DXY）", "raw": "dxy", "domain": "liquidity", "domain_label": "流動性/美元", "unit": ""},
    "aud_jpy_mom": {"label": "風險貨幣動能（AUD/JPY）", "raw": "aud_jpy_mom", "domain": "liquidity", "domain_label": "流動性/美元", "unit": "%"},
    "oil_price": {"label": "原油價格", "raw": "oil_price", "domain": "growth", "domain_label": "成長/通膨", "unit": ""},
    "dbc_mom": {"label": "商品動能（DBC）", "raw": "dbc_mom", "domain": "growth", "domain_label": "成長/通膨", "unit": "%"},
    "copper_gold_ratio": {"label": "銅金比", "raw": "copper_gold_ratio", "domain": "growth", "domain_label": "成長/通膨", "unit": ""},
    "btc_1m_mom": {"label": "比特幣 1M 動能", "raw": "btc_1m_mom", "domain": "crypto", "domain_label": "加密資產", "unit": "%"},
}

MACRO_DOMAIN_ORDER = {"rates": 0, "correlation": 1, "volatility": 2, "breadth": 3, "credit": 4, "liquidity": 5, "growth": 6, "crypto": 7}

def _signal_status(key, value, z_score, score):
    if key == "sys_corr" and value is not None:
        if value < 0.30:
            return "低相關・分散環境有利"
        if value > 0.85:
            return "高相關・集中風險高"
        if value > 0.70:
            return "相關性偏高・分散效益下降"
        return "相關性中性"
    if z_score is not None:
        if z_score >= 2:
            return "異常偏高"
        if z_score >= 1:
            return "偏高"
        if z_score <= -2:
            return "異常偏低"
        if z_score <= -1:
            return "偏低"
    if score >= 2:
        return "風險資產環境偏正向（強）"
    if score == 1:
        return "風險資產環境偏正向"
    if score == 0:
        return "模型中性"
    if score == -1:
        return "風險資產環境承壓"
    return "風險資產壓力高"


def _clamp01(value):
    try:
        return max(0.0, min(float(value), 1.0))
    except Exception:
        return 0.0


def _portfolio_relevance_from_row(row):
    """Build portfolio relevance from the best current-weight source available.

    Source order:
    1) synthetic portfolio risk coverage current_weight_pct (authoritative current weights)
    2) per-ticker stock_meta.market_value_twd
    3) active ledger shares * stock_meta last_price * settings.exchangeRate fallback

    Unavailable is represented explicitly; it must never be silently coerced to 0% relevance.
    """
    empty = {
        "available": False,
        "source": "unavailable",
        "asset_count": 0,
        "covered_asset_count": 0,
        "signal_relevance": {},
        "bucket_weights": {},
    }
    if not isinstance(row, dict):
        return empty

    ledger = row.get("ledger_data", []) or []
    raw_meta = row.get("stock_meta", {}) or {}
    settings = row.get("settings", {}) if isinstance(row.get("settings"), dict) else {}
    if not isinstance(raw_meta, dict):
        raw_meta = {}

    meta = {}
    for raw_ticker, raw_value in raw_meta.items():
        if str(raw_ticker).startswith("__") or not isinstance(raw_value, dict):
            continue
        ticker = normalize_ticker_symbol(raw_ticker)
        if ticker:
            meta.setdefault(ticker, {}).update(raw_value)

    shares = {}
    holding_category = {}
    for tx in ledger:
        if not isinstance(tx, dict):
            continue
        ticker = normalize_ticker_symbol(tx.get("ticker"))
        if not ticker:
            continue
        qty = _num(tx.get("shares"), 0.0) or 0.0
        side = str(tx.get("type", "buy")).strip().lower()
        if side in {"sell", "賣出"}:
            qty = -qty
        elif side not in {"buy", "買入", ""}:
            continue
        shares[ticker] = shares.get(ticker, 0.0) + qty
        category = str(tx.get("category") or "").strip()
        if category:
            holding_category[ticker] = category

    active = {ticker: qty for ticker, qty in shares.items() if qty > 0.0001}
    if not active:
        return {**empty, "source": "no_active_holdings"}

    # 1) Authoritative risk-engine current weights.
    weights = {}
    risk_meta = raw_meta.get("__synthetic_portfolio_risk__", {})
    coverage = risk_meta.get("coverage", {}) if isinstance(risk_meta, dict) else {}
    by_asset = coverage.get("by_asset", []) if isinstance(coverage, dict) else []
    if isinstance(by_asset, list):
        for item in by_asset:
            if not isinstance(item, dict):
                continue
            ticker = normalize_ticker_symbol(item.get("ticker"))
            if not ticker or ticker not in active:
                continue
            weight_pct = _num(item.get("current_weight_pct"))
            if weight_pct is not None and weight_pct > 0:
                weights[ticker] = weight_pct / 100.0
            if ticker not in meta:
                meta[ticker] = {}
            for key in ("category", "name", "asset_class", "currency"):
                if item.get(key) not in (None, "") and not meta[ticker].get(key):
                    meta[ticker][key] = item.get(key)

    weight_source = None
    if weights:
        total_weight = sum(weights.values())
        if total_weight > 0:
            weights = {ticker: value / total_weight for ticker, value in weights.items() if value > 0}
            weight_source = "synthetic_risk_coverage_current_weight_pct"

    # 2) Per-ticker current market value.
    if not weights:
        values = {}
        for ticker in active:
            mv = _num((meta.get(ticker) or {}).get("market_value_twd"))
            if mv is not None and mv > 0:
                values[ticker] = mv
        total_value = sum(values.values())
        if total_value > 0:
            weights = {ticker: value / total_value for ticker, value in values.items()}
            weight_source = "stock_meta_market_value_twd"

    # 3) Last-resort deterministic valuation from ledger * last_price * FX.
    if not weights:
        fx = _num(settings.get("exchangeRate"), 31.5) or 31.5
        values = {}
        for ticker, qty in active.items():
            m = meta.get(ticker) or {}
            price = _num(m.get("last_price"))
            if price is None or price <= 0:
                continue
            category = str(m.get("category") or holding_category.get(ticker) or "")
            currency = str(m.get("currency") or "").upper().strip()
            t = ticker.upper()
            is_twd = currency == "TWD" or bool(re.fullmatch(r"[0-9]{4,6}[A-Z]?", t)) or "台股" in category or "台灣" in category
            multiplier = 1.0 if is_twd else fx
            values[ticker] = qty * price * multiplier
        total_value = sum(v for v in values.values() if v > 0)
        if total_value > 0:
            weights = {ticker: value / total_value for ticker, value in values.items() if value > 0}
            weight_source = "ledger_last_price_fx_fallback"

    if not weights:
        return {
            **empty,
            "asset_count": len(active),
            "source": "unavailable_no_current_weights",
        }

    buckets = {
        "equity": 0.0, "tech": 0.0, "smallcap": 0.0, "banks": 0.0,
        "crypto": 0.0, "credit": 0.0, "rates": 0.0, "gold": 0.0,
        "commodity": 0.0, "usd": 0.0,
    }

    tech_tickers = {"QQQ", "QQQM", "SOXX", "SMH", "XLK", "VGT", "SRVR", "GRID", "2317", "2382", "00981A"}
    small_tickers = {"AVUV", "IWM", "VB", "VBR", "SCHA"}
    bank_tickers = {"KRE", "XLF", "KBE"}
    credit_tickers = {"HYG", "JNK", "LQD", "VCIT", "USHY"}
    rates_tickers = {"SHY", "BIL", "SGOV", "TLT", "IEF", "BOXX"}
    gold_tickers = {"GLDM", "GLD", "IAU"}
    commodity_tickers = {"DBC", "PICK", "COPX", "XLE", "USO", "IFRA"}

    for ticker, w in weights.items():
        m = meta.get(ticker) or {}
        category = str(m.get("category") or holding_category.get(ticker) or "")
        text = " ".join([
            category,
            str(m.get("theme_tag", "")), str(m.get("name", "")),
            str(m.get("asset_class", "")),
        ]).lower()
        t = ticker.upper()
        currency = str(m.get("currency") or "").upper().strip()

        is_crypto = t.endswith("-USD") or t in {"BTC", "ETH", "BTC-USD", "ETH-USD"} or "加密" in text or "crypto" in text
        is_gold = t in gold_tickers or "黃金" in text or "gold" in text
        is_rates = t in rates_tickers or "短債" in text or "cash" in text or "現金" in text or "treasury" in text
        is_credit = t in credit_tickers or "high yield" in text or "信用債" in text or "高收益" in text
        is_tech = t in tech_tickers or any(k in text for k in ["科技", "半導體", "technology", "semiconductor", "人工智慧"])
        is_small = t in small_tickers or "small cap" in text or "小型" in text
        is_bank = t in bank_tickers or any(k in text for k in ["銀行", "bank", "金融"])
        is_commodity = t in commodity_tickers or any(k in text for k in ["商品", "commodity", "礦業", "金屬", "能源", "基礎建設"])
        is_twd = currency == "TWD" or bool(re.fullmatch(r"[0-9]{4,6}[A-Z]?", t)) or "台股" in text or "台灣" in text
        is_equity = not (is_crypto or is_gold or is_rates or is_credit)

        if is_equity: buckets["equity"] += w
        if is_tech: buckets["tech"] += w
        if is_small: buckets["smallcap"] += w
        if is_bank: buckets["banks"] += w
        if is_crypto: buckets["crypto"] += w
        if is_credit: buckets["credit"] += w
        if is_rates: buckets["rates"] += w
        if is_gold: buckets["gold"] += w
        if is_commodity: buckets["commodity"] += w
        if not is_twd: buckets["usd"] += w

    e = buckets["equity"]
    tech = buckets["tech"]
    small = buckets["smallcap"]
    banks = buckets["banks"]
    crypto = buckets["crypto"]
    credit = buckets["credit"]
    rates = buckets["rates"]
    gold = buckets["gold"]
    commodity = buckets["commodity"]
    usd = buckets["usd"]
    risk_assets = _clamp01(e + crypto)

    relevance = {
        "move_index": _clamp01(0.20 + 0.45 * e + 0.35 * tech + 0.45 * rates + 0.20 * gold),
        "yield_curve": _clamp01(0.15 + 0.35 * e + 0.30 * tech + 0.55 * rates + 0.15 * gold),
        "sys_corr": 1.0,
        "vix": _clamp01(e + 0.35 * crypto),
        "vxn": _clamp01(tech + 0.20 * e),
        "vvix": _clamp01(0.75 * e + 0.30 * crypto),
        "put_call_ratio": _clamp01(0.80 * e + 0.20 * crypto),
        "rsp_spy_mom": _clamp01(e),
        "soxx_spy_mom": _clamp01(tech + 0.20 * e),
        "iwm_spy_mom": _clamp01(small + 0.15 * e),
        "kre_spy_mom": _clamp01(banks + 0.10 * e),
        "xlu_xly_mom": _clamp01(0.75 * e),
        "hy_spread": _clamp01(credit + 0.50 * risk_assets),
        "hyg_tlt_mom": _clamp01(credit + 0.55 * risk_assets),
        "liquidity_spread": _clamp01(0.60 * usd + 0.45 * risk_assets),
        "dxy": _clamp01(usd + 0.20 * crypto),
        "aud_jpy_mom": _clamp01(0.45 * risk_assets + 0.35 * usd),
        "oil_price": _clamp01(commodity + 0.20 * e),
        "dbc_mom": _clamp01(commodity + 0.15 * e),
        "copper_gold_ratio": _clamp01(commodity + 0.35 * gold + 0.10 * e),
        "btc_1m_mom": _clamp01(crypto),
    }

    bucket_labels = {
        "equity": "股票", "tech": "科技/半導體", "smallcap": "小型股", "banks": "金融",
        "crypto": "加密資產", "credit": "信用債", "rates": "利率/短債", "gold": "黃金",
        "commodity": "商品/實物資產", "usd": "非台幣資產",
    }
    ranked_buckets = sorted(buckets.items(), key=lambda kv: kv[1], reverse=True)
    top_bucket_text = "、".join(
        f"{bucket_labels[k]} {v*100:.1f}%" for k, v in ranked_buckets[:3] if v > 0.01
    ) or "持倉曝險資料有限"

    signal_relevance = {
        key: {
            "score": round(_clamp01(score), 4),
            "reason": f"來源={weight_source}；主要持倉桶：{top_bucket_text}",
        }
        for key, score in relevance.items()
    }
    return {
        "available": True,
        "source": weight_source,
        "asset_count": len(active),
        "covered_asset_count": len(weights),
        "signal_relevance": signal_relevance,
        "bucket_weights": {k: round(v, 4) for k, v in buckets.items()},
    }


def load_portfolio_relevance_context():
    try:
        resp = supabase.table("portfolio_db").select("ledger_data,stock_meta,settings").limit(1).execute()
        if not resp.data:
            return _portfolio_relevance_from_row({})
        return _portfolio_relevance_from_row(resp.data[0])
    except Exception as exc:
        print(f"⚠️ Portfolio relevance snapshot unavailable: {exc}", flush=True)
        return {
            "available": False,
            "source": "supabase_read_failed",
            "asset_count": 0,
            "covered_asset_count": 0,
            "signal_relevance": {},
            "bucket_weights": {},
        }


def build_signal_audit(raw, scores, portfolio_context=None):
    portfolio_context = portfolio_context or {}
    relevance_map = portfolio_context.get("signal_relevance", {}) if isinstance(portfolio_context, dict) else {}
    rows = []
    for key, spec in MACRO_SIGNAL_SPECS.items():
        value = _num(raw.get(spec["raw"]))
        if value is None:
            continue
        z_score = _num(raw.get(spec.get("z"))) if spec.get("z") else None
        score = float(scores.get(key, 0) or 0)
        signal_strength = abs(score) + (min(abs(z_score), 3.0) if z_score is not None else 0.0)
        relevance_item = relevance_map.get(key) if isinstance(relevance_map, dict) else None
        portfolio_relevance = None
        relevance_reason = ""
        if isinstance(relevance_item, dict):
            raw_relevance = _num(relevance_item.get("score"))
            if raw_relevance is not None:
                portfolio_relevance = _clamp01(raw_relevance)
            relevance_reason = str(relevance_item.get("reason", ""))
        elif relevance_item is not None:
            raw_relevance = _num(relevance_item)
            if raw_relevance is not None:
                portfolio_relevance = _clamp01(raw_relevance)
        relevance_bonus = None if portfolio_relevance is None else 0.35 * portfolio_relevance
        selection_score = signal_strength + (relevance_bonus or 0.0)
        if portfolio_relevance is None and not relevance_reason:
            relevance_reason = "持倉關聯資料不足，本輪不加分。"
        unit = spec.get("unit", "")
        rows.append({
            "key": key,
            "label": spec["label"],
            "domain": spec["domain"],
            "domain_label": spec["domain_label"],
            "value": round(value, 6),
            "value_display": f"{value:.2f}{unit}",
            "z_score": None if z_score is None else round(z_score, 3),
            "model_score": score,
            "priority": round(signal_strength, 3),
            "portfolio_relevance": None if portfolio_relevance is None else round(portfolio_relevance, 3),
            "portfolio_relevance_bonus": None if relevance_bonus is None else round(relevance_bonus, 3),
            "portfolio_relevance_reason": relevance_reason,
            "selection_score": round(selection_score, 3),
            "status": _signal_status(key, value, z_score, score),
            "selected_top4": False,
            "selection_rank": None,
            "selection_reason": "",
        })

    # First choose one representative per domain, then choose Top 4 domains.
    # Portfolio relevance is deliberately capped at +0.35 so it is a tie-break / small nudge,
    # never a substitute for signal severity or Z-score abnormality.
    domain_best = {}
    for row in sorted(
        rows,
        key=lambda r: (-r["selection_score"], -r["priority"], -abs(r["model_score"]), r["label"]),
    ):
        domain_best.setdefault(row["domain"], row)

    representatives = sorted(
        domain_best.values(),
        key=lambda r: (-r["selection_score"], -r["priority"], MACRO_DOMAIN_ORDER.get(r["domain"], 99), r["label"]),
    )
    selected = representatives[:4]
    selected_keys = [row["key"] for row in selected]
    selected_by_domain = {row["domain"]: row for row in selected}
    cutoff = selected[-1]["selection_score"] if selected else 0

    for rank, row in enumerate(selected, 1):
        row["selected_top4"] = True
        row["selection_rank"] = rank
        bonus = row.get("portfolio_relevance_bonus")
        bonus_text = f"{bonus:.2f}" if bonus is not None else "—（資料不足）"
        row["selection_reason"] = (
            f"Top {rank}：{row['domain_label']}代表；訊號強度 {row['priority']:.2f} + "
            f"持倉關聯加分 {bonus_text} = 選擇分數 {row['selection_score']:.2f}。"
        )

    for row in rows:
        if row["selected_top4"]:
            continue
        peer = selected_by_domain.get(row["domain"])
        if peer:
            row["selection_reason"] = (
                f"未選入：同類別由「{peer['label']}」以選擇分數 {peer['selection_score']:.2f} 代表，避免重複計票。"
            )
        else:
            row["selection_reason"] = (
                f"未選入：選擇分數 {row['selection_score']:.2f}；本輪 Top 4 排序基準 {cutoff:.2f}，未進入前四。"
            )

    rows = sorted(
        rows,
        key=lambda r: (0 if r["selected_top4"] else 1, r["selection_rank"] or 99, -r["selection_score"], -r["priority"], r["label"]),
    )
    secondary_keys = [
        r["key"]
        for r in sorted(
            (r for r in rows if not r["selected_top4"]),
            key=lambda r: (-r["selection_score"], -r["priority"], r["label"]),
        )[:6]
    ]
    return rows, selected_keys, secondary_keys

def choose_stage(scores):
    vals = list(scores.values())
    total = sum(vals)
    pos, neg = sum(1 for s in vals if s>0), sum(1 for s in vals if s<0)

    # 1. 優先判定明確的結構性狀態 (Extreme Regimes)
    if scores["yield_curve"]<=-1 and scores["hy_spread"]<=-1 and scores["vix"]<=-1: return "recession_risk"
    # 你原本的狂牛條件
    if scores["yield_curve"]>0 and scores["hy_spread"]>0 and scores["vix"]>0 and scores["btc_1m_mom"]>0: return "expansion"

    # 2. 總分暴力壓制 (強烈多空)
    if total >= 10: return "expansion"
    if total <= -13: return "stagflation"
    if -12 <= total <= -6: return "recession_risk"

    # 3. 局部指標拉警報
    if scores["dxy"]<=-1 and scores["hy_spread"]<=-1: return "tight_liquidity"
    if (scores.get("oil_price",0)<0 or scores.get("dbc_mom",0)<0) and (scores["yield_curve"]<=0 or scores["vix"]<=0): return "stagflation"

    # 4. 多空極度分歧才判定為 Mixed
    if pos >= 5 and neg >= 5: return "mixed"

    # 5. 一般狀態
    if 3 <= total <= 9: return "neutral"
    if -5 <= total <= 2: return "tight_liquidity"

    return "mixed"

def build_regime_packet(macro_payload, portfolio_context=None):
    raw = {k: macro_payload.get(k) for k in [
        "yield_curve", "hy_spread", "vix", "vix_z", "dxy", "btc_1m_mom", "oil_price", "copper_gold_ratio", "move_index", "move_z",
        "iwm_spy_mom", "xlu_xly_mom", "vxn", "vxn_z", "vvix", "vvix_z", "hyg_tlt_mom", "dbc_mom", "soxx_spy_mom", "liquidity_spread",
        "rsp_spy_mom", "kre_spy_mom", "aud_jpy_mom", "put_call_ratio", "pcr_z", "sys_corr"]}
    scores = {
        "yield_curve": score_yield_curve(raw["yield_curve"]), "hy_spread": score_hy_spread(raw["hy_spread"]),
        "vix": score_vix(raw["vix"], raw["vix_z"]), "dxy": score_dxy(raw["dxy"]), "btc_1m_mom": score_btc_mom(raw["btc_1m_mom"]),
        "oil_price": score_oil(raw["oil_price"]), "copper_gold_ratio": score_copper_gold_ratio(raw["copper_gold_ratio"]),
        "move_index": score_move(raw["move_index"], raw["move_z"]), "iwm_spy_mom": score_iwm_spy(raw["iwm_spy_mom"]),
        "xlu_xly_mom": score_xlu_xly(raw["xlu_xly_mom"]), "vxn": score_vxn(raw["vxn"], raw["vxn_z"]),
        "vvix": score_vvix(raw["vvix"], raw["vvix_z"]), "hyg_tlt_mom": score_hyg_tlt(raw["hyg_tlt_mom"]),
        "dbc_mom": score_dbc_mom(raw["dbc_mom"]), "soxx_spy_mom": score_soxx_spy(raw["soxx_spy_mom"]),
        "liquidity_spread": score_liquidity(raw["liquidity_spread"]), "rsp_spy_mom": score_rsp_spy(raw["rsp_spy_mom"]),
        "kre_spy_mom": score_kre_spy(raw["kre_spy_mom"]), "aud_jpy_mom": score_aud_jpy(raw["aud_jpy_mom"]),
        "put_call_ratio": score_pcr(raw["put_call_ratio"], raw["pcr_z"]), "sys_corr": score_sys_corr(raw["sys_corr"])
    }
    stage = choose_stage(scores)
    signal_audit, top_signal_keys, secondary_signal_keys = build_signal_audit(raw, scores, portfolio_context=portfolio_context)
    return {"raw": raw, "scores": scores, "stage_candidate": stage, "total_score": sum(scores.values()), "confidence_hint": 0.85, "top_signal_keys": top_signal_keys, "secondary_signal_keys": secondary_signal_keys, "signal_audit": signal_audit, "portfolio_relevance": portfolio_context or {}}

DEFAULT_MACRO = {
    "y10": 4.2,
    "y3m": 5.0,
    "hyg_yield": 7.5,
    "btc_mom": 0.0,
    "spy_cagr": 0.10,
    "spy_vol": 0.15,
    "vix": 20.0,
    "vix_z": 0.0,
    "vxn": 22.0,
    "vxn_z": 0.0,
    "vvix": 90.0,
    "vvix_z": 0.0,
    "dxy": 100.0,
    "gold": 2000.0,
    "copper": 4.0,
    "oil": 75.0,
    "copper_gold_ratio": 0.2,
    "pcr": 1.0,
    "pcr_z": 0.0,
    "aud_jpy_mom": 0.0,
    "move_idx": 100.0,
    "move_z": 0.0,
    "iwm_spy_mom": 0.0,
    "xlu_xly_mom": 0.0,
    "hyg_tlt_mom": 0.0,
    "dbc_mom": 0.0,
    "soxx_spy_mom": 0.0,
    "liquidity_spread": 0.0,
    "rsp_spy_mom": 0.0,
    "kre_spy_mom": 0.0,
    "sys_corr": 0.3,
}

# ==========================================
# 2. 抓取總經數據與市場參數
# ==========================================
print("🌍 啟動量化大腦：開始透過 Yahoo API 抓取市場參數...", flush=True)

def calc_z_score(series):
    if series.empty or len(series) < 20: return 0.0
    std = series.std()
    return (series.iloc[-1] - series.mean()) / std if std != 0 else 0.0

def safe_download_close(symbols, period="1mo", progress=False, interval=None):
    try:
        kwargs = {
            "period": period,
            "progress": progress
        }
        if interval:
            kwargs["interval"] = interval

        raw = yf.download(symbols, **kwargs)

        if isinstance(raw, pd.DataFrame):
            if "Close" in raw.columns:
                close = raw["Close"]
            else:
                close = raw
        else:
            close = raw

        if isinstance(close, pd.Series):
            if isinstance(symbols, (list, tuple, set)):
                col_name = list(symbols)[0] if len(symbols) == 1 else (close.name or "Close")
            else:
                col_name = str(symbols)
            close = close.to_frame(name=col_name)

        return close.dropna(how="all")
    except Exception as e:
        print(f"⚠️ yfinance 下載失敗 ({symbols}): {e}", flush=True)
        return pd.DataFrame()


def safe_last(series_or_df, default=None):
    try:
        if isinstance(series_or_df, pd.DataFrame):
            if series_or_df.empty or series_or_df.shape[1] == 0:
                return default
            s = series_or_df.iloc[:, 0].dropna()
        else:
            s = pd.Series(series_or_df).dropna()
        return float(s.iloc[-1]) if len(s) > 0 else default
    except Exception:
        return default


def simple_momentum_pct(series_or_df, default=0.0):
    try:
        if isinstance(series_or_df, pd.DataFrame):
            if series_or_df.empty or series_or_df.shape[1] == 0:
                return default
            s = series_or_df.iloc[:, 0].dropna()
        else:
            s = pd.Series(series_or_df).dropna()

        if len(s) < 2:
            return default

        return float(((s.iloc[-1] / s.iloc[0]) - 1) * 100)
    except Exception:
        return default


def relative_momentum_pct(df, lhs, rhs=None, default=0.0):
    try:
        if lhs not in df.columns:
            return default
        s1 = df[lhs].dropna()
        if len(s1) < 2:
            return default

        r1 = (s1.iloc[-1] / s1.iloc[0]) - 1

        if rhs is None:
            return float(r1 * 100)

        if rhs not in df.columns:
            return default
        s2 = df[rhs].dropna()
        if len(s2) < 2:
            return default

        r2 = (s2.iloc[-1] / s2.iloc[0]) - 1
        return float((r1 - r2) * 100)
    except Exception:
        return default


# ==========================================
# 🌟 方案 A: 淨化 Proxy，確保每一檔都是獨一無二的 Ticker
# ==========================================
PROXY_TICKER_MAP = {
    "統一奔騰": "0052.TW",        # 替換為富邦科技，避免跟 00981A 撞車，解決奇異矩陣與權重破表
    "安聯台灣科技": "0053.TW",    # 替換為元大電子，避開 0052 可能的資料失真與 83.4% 波動率 Bug
    "加密貨幣": "ETH-USD",       # 替換為以太幣，避免跟 BTC-USD 撞車
}

def normalize_ticker(raw):
    return normalize_ticker_symbol(raw)


def is_tw_numeric_ticker(ticker):
    return bool(re.match(r'^\d+[A-Z]*$', ticker))


def is_chinese_label(ticker):
    return bool(re.search(r'[一-鿿]', ticker))


def map_to_yf_ticker(ticker, tw_bench="^TWII"):
    t = normalize_ticker(ticker)

    if not t:
        return ""

    if t in PROXY_TICKER_MAP:
        return PROXY_TICKER_MAP[t]

    if is_chinese_label(t):
        return tw_bench

    if is_tw_numeric_ticker(t):
        return f"{t}.TW"

    return t


def build_factor_market_value_weights(active_tickers, valid_yf_tickers, ticker_to_yf, current_shares, stock_meta, prices_df, settings):
    """Build normalized current TWD market-value weights for the factor-return proxy."""
    valid_set = set(valid_yf_tickers or [])
    settings = settings if isinstance(settings, dict) else {}
    fx = _num(settings.get("exchangeRate"), None)
    values = {}
    missing = []
    source_counts = {"stock_meta_market_value_twd": 0, "price_fx_fallback": 0}

    for original in active_tickers or []:
        yf_ticker = ticker_to_yf.get(original, "")
        if not yf_ticker or yf_ticker not in valid_set or yf_ticker not in prices_df.columns:
            continue
        shares = max(0.0, _num(current_shares.get(original), 0.0) or 0.0)
        if shares <= 0:
            continue

        meta = stock_meta.get(original, {}) if isinstance(stock_meta.get(original, {}), dict) else {}
        market_value_twd = _num(meta.get("market_value_twd"), None)
        if market_value_twd is not None and market_value_twd > 0:
            source_counts["stock_meta_market_value_twd"] += 1
        else:
            series = prices_df[yf_ticker].dropna()
            if series.empty:
                missing.append(original)
                continue
            native_price = _num(series.iloc[-1], None)
            is_twd = str(yf_ticker).upper().endswith((".TW", ".TWO"))
            if native_price is None or native_price <= 0 or (not is_twd and (fx is None or fx <= 0)):
                missing.append(original)
                continue
            price_twd = native_price if is_twd else native_price * fx
            market_value_twd = shares * price_twd
            source_counts["price_fx_fallback"] += 1

        if market_value_twd is not None and market_value_twd > 0:
            values[yf_ticker] = values.get(yf_ticker, 0.0) + float(market_value_twd)

    total = float(sum(values.values()))
    diagnostics = {
        "market_value_twd_sum": round(total, 2),
        "asset_count": len(values),
        "missing_tickers": sorted(set(missing)),
        "source_counts": source_counts,
    }
    if total <= 0:
        return pd.Series(dtype=float), diagnostics
    weights = pd.Series({ticker: value / total for ticker, value in values.items()}, dtype=float).sort_index()
    return weights, diagnostics


def sigmoid(x):
    try:
        return 1.0 / (1.0 + math.exp(-x))
    except Exception:
        return 0.5


def clamp(x, lo, hi):
    return max(lo, min(hi, x))

HARD_BUFFER_TICKERS = {"SHY", "BOXX"}

def is_hard_buffer_ticker(ticker: str) -> bool:
    return str(ticker or "").strip().upper() in HARD_BUFFER_TICKERS


def infer_theme_tag(ticker, meta):
    t = str(ticker).upper()
    category = str(meta.get("category", ""))

    if "BTC" in t or "ETH" in t or "加密" in category:
        return "crypto"
    if t.endswith(".TW") or "台股" in category:
        return "tw_equity"
    if "SOXX" in t or "NVDA" in t or "TSM" in t or "科技" in category or "半導體" in category:
        return "tech"
    if "SPY" in t or "QQQ" in t or "VOO" in t or "IVV" in t:
        return "us_index"
    if "基金" in category:
        return "fund"
    return "other"


def compute_liquidity_score(original_ticker, yf_ticker, stock_meta_row):
    t = str(original_ticker).upper()
    category = str(stock_meta_row.get("category", ""))

    if "BTC" in t or "ETH" in t or "加密" in category:
        return 0.90
    if str(yf_ticker).endswith(".TW"):
        return 0.55
    if "SOXX" in t or "QQQ" in t or "NVDA" in t or "TSM" in t:
        return 0.45
    if "SPY" in t or "VOO" in t or "IVV" in t:
        return 0.20
    if "基金" in category:
        return 0.35
    return 0.40


def compute_contagion_scores(active_tickers, corr_matrix, stock_meta, ticker_to_yf=None):
    scores = {}

    if not active_tickers:
        return scores

    ticker_to_yf = ticker_to_yf or {}

    for t in active_tickers:
        row_key = ticker_to_yf.get(t, t)
        row = corr_matrix.get(row_key, {}) if isinstance(corr_matrix, dict) else {}
        liq_t = float(stock_meta.get(t, {}).get("liquidity_score", 0.4))
        theme_t = stock_meta.get(t, {}).get("theme_tag", "other")

        total = 0.0
        for other in active_tickers:
            if other == t:
                continue

            other_key = ticker_to_yf.get(other, other)
            corr_val = 0.0
            if isinstance(row, dict):
                corr_val = abs(float(row.get(other_key, 0.0) or 0.0))

            liq_o = float(stock_meta.get(other, {}).get("liquidity_score", 0.4))
            theme_o = stock_meta.get(other, {}).get("theme_tag", "other")
            same_theme_boost = 1.15 if theme_t == theme_o else 1.0

            total += corr_val * ((liq_t + liq_o) / 2.0) * same_theme_boost

        denom = max(1, len(active_tickers) - 1)
        scores[t] = round(total / denom, 4)

    return scores


def build_chaos_packet(macro_payload, active_tickers, asset_values, stock_meta, liquidity_buffer_ratio=0.0, ticker_to_yf=None):
    if not active_tickers:
        return {
            "liquidity_run_probability": 0.0,
            "stressed_var95": 0.0,
            "stressed_es95": 0.0,
            "contagion_loss_pct": 0.0,
            "fire_sale_loss_pct": 0.0,
            "scenario": {
                "corr_spike": 0.0,
                "vix_shock": 0.0,
                "hy_spread_shock": 0.0
            },
            "fragile_nodes": []
        }

    total_value = sum(max(0.0, float(v)) for v in asset_values.values())
    if total_value <= 0:
        total_value = 1.0

    hy_spread = float(macro_payload.get("hy_spread", 0.0) or 0.0)
    vix = float(macro_payload.get("vix", 0.0) or 0.0)
    pcr = float(macro_payload.get("put_call_ratio", 1.0) or 1.0)
    sys_corr_val = float(macro_payload.get("sys_corr", 0.0) or 0.0)

    liquidity_buffer = float(liquidity_buffer_ratio or 0.0) / 100.0

    run_raw = (
        -2.2
        + 0.55 * max(0.0, hy_spread - 3.0)
        + 0.08 * max(0.0, vix - 18.0)
        + 1.20 * max(0.0, pcr - 0.95)
        + 2.50 * sys_corr_val
        - 3.50 * liquidity_buffer
    )
    liquidity_run_probability = round(sigmoid(run_raw) * 100, 2)

    weighted_liq = 0.0
    for t in active_tickers:
        w = float(asset_values.get(t, 0.0)) / total_value
        liq = float(stock_meta.get(t, {}).get("liquidity_score", 0.4))
        weighted_liq += w * liq

    fire_sale_loss_pct = round(
        max(0.0, weighted_liq * (0.8 + sys_corr_val) * (liquidity_run_probability / 100.0) * 12.0),
        2
    )

    corr_matrix = macro_payload.get("corr_matrix", {}) or {}
    contagion_scores = compute_contagion_scores(active_tickers, corr_matrix, stock_meta, ticker_to_yf=ticker_to_yf)

    weighted_contagion = 0.0
    for t in active_tickers:
        w = float(asset_values.get(t, 0.0)) / total_value
        weighted_contagion += w * float(contagion_scores.get(t, 0.0))

    contagion_loss_pct = round(weighted_contagion * (0.5 + sys_corr_val) * 18.0, 2)

    stressed_var95 = round(
        5.0 + 0.18 * max(0.0, vix - 15.0) + 0.9 * max(0.0, hy_spread - 2.5) + 5.0 * sys_corr_val,
        2
    )
    stressed_es95 = round(stressed_var95 + fire_sale_loss_pct + contagion_loss_pct, 2)

    fragile_nodes = [
        k for k, _ in sorted(contagion_scores.items(), key=lambda x: x[1], reverse=True)[:3]
    ]

    return {
        "liquidity_run_probability": liquidity_run_probability,
        "stressed_var95": stressed_var95,
        "stressed_es95": stressed_es95,
        "contagion_loss_pct": contagion_loss_pct,
        "fire_sale_loss_pct": fire_sale_loss_pct,
        "scenario": {
            "corr_spike": round(sys_corr_val, 2),
            "vix_shock": round(vix, 2),
            "hy_spread_shock": round(hy_spread, 2)
        },
        "fragile_nodes": fragile_nodes
    }


def safe_corr(a, b):
    try:
        s1 = pd.Series(a).dropna()
        s2 = pd.Series(b).dropna()
        aligned = pd.concat([s1, s2], axis=1).dropna()
        if len(aligned) < 3:
            return None
        val = aligned.iloc[:, 0].corr(aligned.iloc[:, 1])
        if pd.isna(val):
            return None
        return float(val)
    except Exception:
        return None


def compute_cvar(series, q=0.05):
    try:
        s = pd.Series(series).dropna().astype(float)
        if len(s) == 0:
            return None
        cutoff = s.quantile(q)
        tail = s[s <= cutoff]
        if len(tail) == 0:
            return float(cutoff)
        return float(tail.mean())
    except Exception:
        return None


def compute_var_es(series, alpha=0.95):
    """Empirical lower-tail VaR/ES for a return series."""
    try:
        s = pd.Series(series).dropna().astype(float)
        if len(s) == 0:
            return {"var": None, "es": None, "sample_count": 0}
        q = max(0.0, min(1.0, 1.0 - float(alpha)))
        var_value = float(s.quantile(q))
        tail = s[s <= var_value]
        es_value = float(tail.mean()) if len(tail) else var_value
        return {"var": var_value, "es": es_value, "sample_count": int(len(s))}
    except Exception:
        return {"var": None, "es": None, "sample_count": 0}


def rolling_compounded_returns(series, window):
    """Overlapping compounded returns over a fixed number of periods."""
    try:
        s = pd.Series(series).dropna().astype(float)
        window = int(window)
        if window <= 0 or len(s) < window:
            return pd.Series(dtype=float)
        return (1.0 + s).rolling(window).apply(np.prod, raw=True).dropna() - 1.0
    except Exception:
        return pd.Series(dtype=float)


def compute_drawdown_series(return_series):
    try:
        s = pd.Series(return_series).dropna().astype(float)
        if len(s) == 0:
            return pd.Series(dtype=float)
        wealth = (1 + s).cumprod()
        peak = wealth.cummax()
        dd = wealth / peak - 1.0
        return dd
    except Exception:
        return pd.Series(dtype=float)

def get_jump_params_for_ticker(ticker, meta):
    t = str(ticker or "").strip().upper()
    category = str(meta.get("category", ""))

    is_crypto = t.endswith("-USD") or "加密" in category or "BTC" in t or "ETH" in t
    is_leveraged = t in {"SSO", "00631L", "00675L"}
    is_defensive = t in {"USMV"}

    if is_hard_buffer_ticker(t):
        return {"lambda": 0.4, "mean": -0.03, "std": 0.02}

    if is_defensive:
        return {"lambda": 0.7, "mean": -0.05, "std": 0.03}

    if is_crypto or is_leveraged:
        return {"lambda": 2.0, "mean": -0.18, "std": 0.08}

    return {"lambda": 1.2, "mean": -0.10, "std": 0.05}


def simulate_jump_diffusion_tail(port_returns, active_tickers, asset_values, stock_meta, horizon_weeks=13, n_sims=20000, seed=42):
    """
    Asset-level heuristic jump stress scenario.

    Jump parameters are policy assumptions by asset class, not parameters fitted
    from the portfolio's historical return series. Each asset receives its own
    Poisson jump process and its weighted jump is aggregated at portfolio level.
    The diffusion drift is compensated for the assumed expected jump drag so the
    historical weekly mean is not counted once in the diffusion and again in the
    jump overlay.
    """
    crash_threshold = -0.10
    base = {
        "jd_var95": None,
        "jd_es95": None,
        "jd_crash_prob": None,
        "jd_tail_loss": None,
        "jd_horizon_weeks": int(horizon_weeks),
        "jd_effective_lambda": None,
        "jd_effective_jump_mean": None,
        "jd_effective_jump_std": None,
        "jd_crash_threshold_pct": round(crash_threshold * 100, 2),
        "jd_model_type": "asset_level_heuristic_jump_stress",
        "jd_parameter_source": "asset_class_policy_assumptions_not_historically_fitted",
        "jd_jump_aggregation": "independent_asset_level_poisson_weighted_to_portfolio",
        "jd_drift_compensated": True,
        "jd_expected_jump_drag_weekly_pct": None,
        "jd_simulation_count": int(n_sims)
    }

    try:
        s = pd.Series(port_returns).dropna().astype(float)
        if len(s) < 12:
            return base

        total_value = sum(float(asset_values.get(t, 0.0) or 0.0) for t in active_tickers)
        if total_value <= 0:
            return base

        jump_specs = []
        eff_lambda = 0.0
        eff_jump_mean = 0.0
        eff_jump_var = 0.0
        expected_jump_drag_weekly = 0.0

        for t in active_tickers:
            w = float(asset_values.get(t, 0.0) or 0.0) / total_value
            if w <= 0:
                continue
            jp = get_jump_params_for_ticker(t, stock_meta.get(t, {}))
            lambda_annual = max(0.0, float(jp["lambda"]))
            jump_mean = float(jp["mean"])
            jump_std = max(0.0, float(jp["std"]))
            lambda_week = lambda_annual / 52.0

            jump_specs.append({
                "weight": w,
                "lambda_week": lambda_week,
                "mean": jump_mean,
                "std": jump_std
            })
            eff_lambda += w * lambda_annual
            eff_jump_mean += w * jump_mean
            eff_jump_var += (w * jump_std) ** 2
            expected_jump_drag_weekly += w * lambda_week * jump_mean

        if not jump_specs:
            return base

        mu_w = float(s.mean())
        sigma_w = float(s.std())
        if not np.isfinite(sigma_w) or sigma_w <= 0:
            sigma_w = 0.01

        # Preserve the observed unconditional weekly mean after adding the
        # negative jump overlay. This avoids counting historical crash drag twice.
        diffusion_mu_w = mu_w - expected_jump_drag_weekly

        rng = np.random.default_rng(seed)
        wealth = np.ones(int(n_sims), dtype=float)

        for _ in range(int(horizon_weeks)):
            jump_component = np.zeros(int(n_sims), dtype=float)

            for spec in jump_specs:
                jump_counts = rng.poisson(spec["lambda_week"], int(n_sims))
                has_jump = jump_counts > 0
                if not np.any(has_jump):
                    continue
                k = jump_counts[has_jump].astype(float)
                asset_jump = (
                    k * spec["mean"]
                    + np.sqrt(k) * spec["std"] * rng.normal(0.0, 1.0, has_jump.sum())
                )
                jump_component[has_jump] += spec["weight"] * asset_jump

            z = rng.normal(0.0, 1.0, int(n_sims))
            step_ret = diffusion_mu_w + sigma_w * z + jump_component
            step_ret = np.clip(step_ret, -0.95, 3.0)
            wealth *= (1.0 + step_ret)

        horizon_ret = wealth - 1.0
        q05 = float(np.quantile(horizon_ret, 0.05))
        tail = horizon_ret[horizon_ret <= q05]
        es05 = float(np.mean(tail)) if len(tail) else q05
        crash_prob = float(np.mean(horizon_ret <= crash_threshold) * 100)

        base.update({
            "jd_var95": round(q05 * 100, 2),
            "jd_es95": round(es05 * 100, 2),
            # Backward-compatible absolute ES field; not an independent metric.
            "jd_tail_loss": round(abs(es05) * 100, 2),
            "jd_crash_prob": round(crash_prob, 2),
            "jd_effective_lambda": round(eff_lambda, 4),
            "jd_effective_jump_mean": round(eff_jump_mean, 4),
            "jd_effective_jump_std": round(math.sqrt(max(0.0, eff_jump_var)), 4),
            "jd_expected_jump_drag_weekly_pct": round(expected_jump_drag_weekly * 100, 4)
        })
        return base
    except Exception as e:
        print(f"⚠️ simulate_jump_diffusion_tail 失敗: {e}", flush=True)
        return base



def compute_xray_meta(active_tickers, asset_values, stock_meta, returns_df, ticker_to_yf=None):
    ticker_to_yf = ticker_to_yf or {}
    base = {
        "mrc_table": [],
        "pca": {
            "pc1_explained": None,
            "pc3_cum_explained": None
        },
        "fx": {
            "net_fx_exposure_pct": None,
            "usd_nav_impact_1pct_twd": None,
            "usd_exposure_value_twd": None
        },
        "lookthrough_overlap": {
            "status": "missing_holdings_source",
            "note": "ETF constituent holdings source not connected yet."
        }
    }

    try:
        total_value = sum(float(asset_values.get(t, 0.0) or 0.0) for t in active_tickers)
        if total_value <= 0:
            return base

        usd_value = 0.0
        for t in active_tickers:
            meta = stock_meta.get(t, {})
            cat = str(meta.get("category", ""))
            yf_t = ticker_to_yf.get(t, t)
            is_usd = (
                "美股" in cat or "加密" in cat or
                str(t).upper().endswith("-USD") or
                str(yf_t).upper().endswith("-USD")
            )
            if is_usd:
                usd_value += float(asset_values.get(t, 0.0) or 0.0)

        base["fx"] = {
            "net_fx_exposure_pct": round((usd_value / total_value) * 100, 2),
            "usd_nav_impact_1pct_twd": round(usd_value * 0.01, 2),
            "usd_exposure_value_twd": round(usd_value, 2)
        }

        grouped_values = {}
        label_map = {}
        for t in active_tickers:
            val = float(asset_values.get(t, 0.0) or 0.0)
            if val <= 0:
                continue
            yf_t = ticker_to_yf.get(t, t)
            if yf_t not in returns_df.columns:
                continue
            grouped_values[yf_t] = grouped_values.get(yf_t, 0.0) + val
            label_map.setdefault(yf_t, []).append(t)

        yf_cols = [c for c in grouped_values.keys() if c in returns_df.columns]
        if len(yf_cols) < 2:
            return base

        sub_returns = returns_df[yf_cols].dropna(how="all")
        if sub_returns.empty:
            return base

        cov_df = sub_returns.cov() * 252.0
        corr_df = sub_returns.corr().replace([np.inf, -np.inf], np.nan).fillna(0.0)

        values = np.array([float(grouped_values[c]) for c in yf_cols], dtype=float)
        weight_sum = values.sum()
        if weight_sum <= 0:
            return base
        weights = values / weight_sum

        cov = cov_df.values
        sigma_w = cov.dot(weights)
        port_var = float(weights.T.dot(sigma_w))
        port_vol = math.sqrt(port_var) if port_var > 0 else 0.0

        mrc_table = []
        if port_vol > 0:
            for i, yf_t in enumerate(yf_cols):
                mrc = float(sigma_w[i] / port_vol)
                rc = float(weights[i] * mrc)
                risk_pct = float((rc / port_vol) * 100) if port_vol > 0 else None
                display_name = "/".join(label_map.get(yf_t, [yf_t]))
                mrc_table.append({
                    "ticker": display_name,
                    "yf_ticker": yf_t,
                    "weight_pct": round(float(weights[i] * 100), 2),
                    "risk_pct": round(risk_pct, 2) if risk_pct is not None else None,
                    "mrc": round(mrc * 100, 4),
                    "rc": round(rc * 100, 4)
                })
            mrc_table = sorted(mrc_table, key=lambda x: x.get("risk_pct") or 0, reverse=True)

        eigvals = np.linalg.eigvalsh(corr_df.values)
        eigvals = np.array(sorted([float(v) for v in eigvals if not np.isnan(v)], reverse=True))
        if len(eigvals) > 0 and eigvals.sum() > 0:
            pc1 = float(eigvals[0] / eigvals.sum() * 100)
            pc3 = float(eigvals[:min(3, len(eigvals))].sum() / eigvals.sum() * 100)
        else:
            pc1 = None
            pc3 = None

        base["mrc_table"] = mrc_table
        base["pca"] = {
            "pc1_explained": round(pc1, 2) if pc1 is not None else None,
            "pc3_cum_explained": round(pc3, 2) if pc3 is not None else None
        }
        return base
    except Exception as e:
        print(f"⚠️ compute_xray_meta 失敗: {e}", flush=True)
        return base

def compute_tail_meta(active_tickers, asset_values, prices_df, stock_meta, ticker_to_yf=None, tw_bench="^TWII", us_bench="SPY"):
    ticker_to_yf = ticker_to_yf or {}
    horizon_weeks = 13
    base = {
        "benchmark": None,
        "sample_weeks": 0,
        "conditional_correlation": None,
        "crisis_window_correlation": None,
        "downside_beta": None,
        "joint_downside_hit_rate": None,
        "co_drawdown_frequency": None,
        "rolling_cvar_26w": None,
        "rolling_cvar_52w": None,
        "stressed_cvar": None,
        "tail_dependence_lite": None,
        "crisis_window_label": None,
        "tail_sample_count": 0,
        "crisis_sample_count": 0,
        "co_drawdown_threshold": -10.0,
        "tail_threshold_quantile": 0.05,
        "tail_inference": {
            "status": "not_computed",
            "method": "circular_moving_block_bootstrap_percentile_ci",
            "ci_level": 0.95,
            "bootstrap_replicates_requested": 2000,
            "block_length_weeks": 4,
            "seed": 42,
            "sample_count": 0,
            "downside_sample_count": 0,
            "conditional_corr_ci95_low": None,
            "conditional_corr_ci95_high": None,
            "conditional_corr_valid_reps": 0,
            "crisis_corr_ci95_low": None,
            "crisis_corr_ci95_high": None,
            "crisis_corr_valid_reps": 0,
            "downside_beta_ci95_low": None,
            "downside_beta_ci95_high": None,
            "downside_beta_valid_reps": 0
        },

        # Same fixed-current-weight portfolio, empirical history.
        "historical_var95_1w": None,
        "historical_es95_1w": None,
        "historical_sample_count_1w": 0,
        "historical_var95_horizon": None,
        "historical_es95_horizon": None,
        "historical_horizon_weeks": horizon_weeks,
        "historical_horizon_sample_count": 0,
        "historical_horizon_method": "overlapping_compounded_current_weight_returns",

        # Asset-level jump stress scenario.
        "jd_var95": None,
        "jd_es95": None,
        "jd_crash_prob": None,
        "jd_tail_loss": None,
        "jd_horizon_weeks": horizon_weeks,
        "jd_effective_lambda": None,
        "jd_effective_jump_mean": None,
        "jd_effective_jump_std": None,
        "jd_crash_threshold_pct": -10.0,
        "jd_model_type": "asset_level_heuristic_jump_stress",
        "jd_parameter_source": "asset_class_policy_assumptions_not_historically_fitted",
        "jd_jump_aggregation": "independent_asset_level_poisson_weighted_to_portfolio",
        "jd_drift_compensated": True,
        "jd_expected_jump_drag_weekly_pct": None,
        "jd_simulation_count": 20000,

        # EVT is a one-day POT-GPD diagnostic built from a current-weight
        # daily portfolio proxy. Threshold sensitivity + block-bootstrap CIs
        # are stored under evt_robustness. It is not directly comparable with
        # the 13-week jump stress result.
        "evt_var95": None,
        "evt_es95": None,
        "evt_shape_xi": None,
        "evt_scale_beta": None,
        "evt_threshold": None,
        "evt_exceedance_count": 0,
        "evt_alpha_conf": 0.95,
        "evt_return_frequency": "daily",
        "evt_horizon_days": 1,
        "evt_horizon_weeks": None,
        "evt_comparable_to_jd": False,
        "evt_comparison_note": "one_day_evt_not_directly_comparable_to_13_week_jump_stress",
        "evt_robustness": None
    }

    try:
        tw_value = 0.0
        non_tw_value = 0.0
        grouped_values = {}

        for t in active_tickers:
            val = float(asset_values.get(t, 0.0) or 0.0)
            if val <= 0:
                continue
            yf_t = ticker_to_yf.get(t, t)
            if yf_t not in prices_df.columns:
                continue
            grouped_values[yf_t] = grouped_values.get(yf_t, 0.0) + val

            if str(yf_t).endswith(".TW") or "台股" in str(stock_meta.get(t, {}).get("category", "")):
                tw_value += val
            else:
                non_tw_value += val

        if len(grouped_values) < 1:
            return base

        bench = tw_bench if tw_value > non_tw_value else us_bench
        if bench not in prices_df.columns:
            bench = us_bench if us_bench in prices_df.columns else (tw_bench if tw_bench in prices_df.columns else None)
        if bench is None:
            return base

        yf_cols = [c for c in grouped_values.keys() if c in prices_df.columns and c != bench]
        if len(yf_cols) < 1:
            return base

        weekly_prices = prices_df[yf_cols + [bench]].resample("W-FRI").last().dropna(how="all")
        weekly_returns = weekly_prices.pct_change().dropna(how="any")
        if len(weekly_returns) < 8:
            return base

        weights = pd.Series({c: float(grouped_values[c]) for c in yf_cols}, dtype=float)
        weight_sum = float(weights.sum())
        if weight_sum <= 0:
            return base
        weights = weights / weight_sum

        ret_sub = weekly_returns[yf_cols].copy()
        port = ret_sub.mul(weights.reindex(ret_sub.columns).fillna(0.0), axis=1).sum(axis=1)
        bench_s = weekly_returns[bench]

        aligned = pd.concat([port.rename("port"), bench_s.rename("bench")], axis=1).dropna()
        print(f"DEBUG: 對齊後的有效週資料為 {len(aligned)} 週")
        if len(aligned) < 8:
            return base

        port = aligned["port"]
        bench_s = aligned["bench"]

        historical_1w = compute_var_es(port, alpha=0.95)
        port_horizon = rolling_compounded_returns(port, horizon_weeks)
        historical_horizon = compute_var_es(port_horizon, alpha=0.95)

        q20_b = float(bench_s.quantile(0.20))
        q10_b = float(bench_s.quantile(0.10))
        q05_b = float(bench_s.quantile(0.05))
        q20_p = float(port.quantile(0.20))
        q05_p = float(port.quantile(0.05))

        cond_mask = bench_s <= q20_b
        crisis_mask = bench_s <= q10_b
        downside_mask = bench_s < 0
        tail_b_mask = bench_s <= q05_b

        tail_sample_count = int(tail_b_mask.sum())
        crisis_sample_count = int(crisis_mask.sum())
        co_drawdown_threshold = -10.0
        tail_threshold_quantile = 0.05

        conditional_corr = safe_corr(port[cond_mask], bench_s[cond_mask])
        crisis_corr = safe_corr(port[crisis_mask], bench_s[crisis_mask])

        downside_beta = None
        if downside_mask.sum() >= 3:
            bench_down = bench_s[downside_mask]
            port_down = port[downside_mask]
            bench_var = float(bench_down.var())
            if bench_var > 0:
                downside_beta = float(port_down.cov(bench_down) / bench_var)

        joint_hit = float((((bench_s <= q20_b) & (port <= q20_p)).mean()) * 100)

        dd_port = compute_drawdown_series(port)
        dd_bench = compute_drawdown_series(bench_s)
        co_dd = float((((dd_port <= -0.10) & (dd_bench <= -0.10)).mean()) * 100)

        rolling_26 = compute_cvar(port.tail(26), q=0.05)
        rolling_52 = compute_cvar(port.tail(52), q=0.05)
        stressed = compute_cvar(port[crisis_mask], q=0.05) if crisis_mask.sum() >= 3 else compute_cvar(port.tail(52), q=0.05)

        tail_dependence = None
        if tail_sample_count >= 1:
            tail_dependence = float(((port[tail_b_mask] <= q05_p).mean()) * 100)

        base.update({
            "benchmark": bench,
            "sample_weeks": int(len(aligned)),
            "conditional_correlation": round(conditional_corr, 4) if conditional_corr is not None else None,
            "crisis_window_correlation": round(crisis_corr, 4) if crisis_corr is not None else None,
            "downside_beta": round(downside_beta, 4) if downside_beta is not None else None,
            "joint_downside_hit_rate": round(joint_hit, 2),
            "co_drawdown_frequency": round(co_dd, 2),
            "rolling_cvar_26w": round(rolling_26 * 100, 2) if rolling_26 is not None else None,
            "rolling_cvar_52w": round(rolling_52 * 100, 2) if rolling_52 is not None else None,
            "stressed_cvar": round(stressed * 100, 2) if stressed is not None else None,
            "tail_dependence_lite": round(tail_dependence, 2) if tail_dependence is not None else None,
            "crisis_window_label": f"{bench} <= P10 weekly return",
            "tail_sample_count": tail_sample_count,
            "crisis_sample_count": crisis_sample_count,
            "co_drawdown_threshold": co_drawdown_threshold,
            "tail_threshold_quantile": tail_threshold_quantile,
            "historical_var95_1w": round(historical_1w["var"] * 100, 2) if historical_1w["var"] is not None else None,
            "historical_es95_1w": round(historical_1w["es"] * 100, 2) if historical_1w["es"] is not None else None,
            "historical_sample_count_1w": historical_1w["sample_count"],
            "historical_var95_horizon": round(historical_horizon["var"] * 100, 2) if historical_horizon["var"] is not None else None,
            "historical_es95_horizon": round(historical_horizon["es"] * 100, 2) if historical_horizon["es"] is not None else None,
            "historical_horizon_sample_count": historical_horizon["sample_count"]
        })

        tail_inference = compute_tail_bootstrap_ci(
            port_returns=port,
            benchmark_returns=bench_s,
            n_boot=2000,
            block_weeks=4,
            seed=42
        )
        base["tail_inference"] = tail_inference

        jd_meta = simulate_jump_diffusion_tail(
            port_returns=port,
            active_tickers=active_tickers,
            asset_values=asset_values,
            stock_meta=stock_meta,
            horizon_weeks=horizon_weeks,
            n_sims=20000,
            seed=42
        )
        base.update(jd_meta)

        # Daily current-weight portfolio proxy for EVT. Use a union calendar
        # with limited forward-fill so closed markets contribute zero price
        # movement for short closures while crypto/weekend observations can
        # still be represented. This is an approximation for mixed markets.
        daily_prices = prices_df[yf_cols].sort_index().ffill(limit=3)
        daily_returns = daily_prices.pct_change(fill_method=None).replace([np.inf, -np.inf], np.nan).dropna(how="any")
        daily_port = daily_returns.mul(weights.reindex(daily_returns.columns).fillna(0.0), axis=1).sum(axis=1)

        evt_robustness = compute_evt_robustness(
            port_returns=daily_port,
            alpha=0.95,
            primary_tail_fraction=0.10,
            threshold_grid=(0.075, 0.10, 0.125, 0.15),
            min_exceedances=20,
            n_boot=500,
            block_days=5,
            seed=42
        )
        evt_robustness["calendar_alignment_method"] = "outer_join_prices_ffill_limit_3_then_complete_case_daily_returns"
        evt_robustness["weight_method"] = "current_capital_weights_backcast_not_historical_weights"
        base["evt_robustness"] = evt_robustness

        if evt_robustness.get("status") in {"available", "partial"}:
            base.update({
                "evt_var95": evt_robustness.get("var95_pct"),
                "evt_es95": evt_robustness.get("es95_pct"),
                "evt_shape_xi": evt_robustness.get("shape_xi"),
                "evt_scale_beta": evt_robustness.get("scale_beta"),
                "evt_threshold": -abs(float(evt_robustness.get("threshold_loss_pct") or 0.0))
                    if evt_robustness.get("threshold_loss_pct") is not None else None,
                "evt_exceedance_count": evt_robustness.get("exceedance_count", 0),
                "evt_alpha_conf": evt_robustness.get("alpha_conf", 0.95),
                "evt_return_frequency": "daily",
                "evt_horizon_days": 1,
                "evt_horizon_weeks": None,
                "evt_comparison_note": "one_day_evt_not_directly_comparable_to_13_week_jump_stress"
            })

        return base
    except Exception as e:
        print(f"⚠️ compute_tail_meta 失敗: {e}", flush=True)
        return base


try:
    print("   ⏳ 正在抓取公債殖利率...", flush=True)
    try:
        bonds = safe_download_close(["^TNX", "^IRX"], period="1mo", progress=False)
        y10 = float(bonds["^TNX"].dropna().iloc[-1])
        y3m = float(bonds["^IRX"].dropna().iloc[-1])
    except Exception as e:
        print(f"⚠️ 抓取公債殖利率失敗，改用預設值: {e}", flush=True)
        y10, y3m = DEFAULT_MACRO["y10"], DEFAULT_MACRO["y3m"]

    print("   ⏳ 正在計算信用利差...", flush=True)
    try:
        hyg_yield = yf.Ticker("HYG").info.get('yield', 0.05) * 100
    except Exception as e:
        print(f"⚠️ 抓取 HYG yield 失敗，改用預設值: {e}", flush=True)
        hyg_yield = DEFAULT_MACRO["hyg_yield"]
    hy_spread = max(0.1, hyg_yield - y10)

    print("   ⏳ 正在計算加密貨幣動能...", flush=True)
    try:
        btc_data = safe_download_close("BTC-USD", period="1mo", progress=False)
        btc_mom = simple_momentum_pct(btc_data, default=0.0)
    except Exception as e:
        print(f"⚠️ 抓取 BTC 動能失敗，改用預設值: {e}", flush=True)
        btc_mom = DEFAULT_MACRO["btc_mom"]

    print("   ⏳ 正在計算 SPY 長期報酬與短期波動...", flush=True)
    try:
        spy = safe_download_close("SPY", period="10y", progress=False)
        spy_clean = spy.iloc[:, 0].dropna()
        if len(spy_clean) > 10:
            years = max(1, (spy_clean.index[-1] - spy_clean.index[0]).days / 365.25)
            spy_cagr = (spy_clean.iloc[-1] / spy_clean.iloc[0]) ** (1 / years) - 1
            spy_vol = spy_clean.tail(252).pct_change().std() * np.sqrt(252)
        else:
            spy_cagr, spy_vol = DEFAULT_MACRO["spy_cagr"], DEFAULT_MACRO["spy_vol"]
    except Exception as e:
        print(f"⚠️ 抓取 SPY 長期報酬/波動失敗，改用預設值: {e}", flush=True)
        spy_cagr, spy_vol = DEFAULT_MACRO["spy_cagr"], DEFAULT_MACRO["spy_vol"]

    print("   ⏳ 正在抓取跨資產期貨、情緒指標、PCR與AUD/JPY...", flush=True)
    try:
        vix_family = safe_download_close(["^VIX", "^VXN", "^VVIX"], period="1y", progress=False)
        vix_s = vix_family["^VIX"].dropna() if "^VIX" in vix_family.columns else pd.Series([DEFAULT_MACRO["vix"]])
        vxn_s = vix_family["^VXN"].dropna() if "^VXN" in vix_family.columns else pd.Series([DEFAULT_MACRO["vxn"]])
        vvix_s = vix_family["^VVIX"].dropna() if "^VVIX" in vix_family.columns else pd.Series([DEFAULT_MACRO["vvix"]])

        vix, vix_z = float(vix_s.iloc[-1]), float(calc_z_score(vix_s))
        vxn, vxn_z = float(vxn_s.iloc[-1]), float(calc_z_score(vxn_s))
        vvix, vvix_z = float(vvix_s.iloc[-1]), float(calc_z_score(vvix_s))

        dxy = safe_last(safe_download_close("DX-Y.NYB", period="5d", progress=False), default=DEFAULT_MACRO["dxy"])
        gold = safe_last(safe_download_close("GC=F", period="5d", progress=False), default=DEFAULT_MACRO["gold"])
        copper = safe_last(safe_download_close("HG=F", period="5d", progress=False), default=DEFAULT_MACRO["copper"])
        oil = safe_last(safe_download_close("CL=F", period="5d", progress=False), default=DEFAULT_MACRO["oil"])
        copper_gold_ratio = (copper / gold) * 100
    except Exception as e:
        print(f"⚠️ 抓取跨資產期貨/情緒指標失敗，改用預設值: {e}", flush=True)
        vix = DEFAULT_MACRO["vix"]
        vxn = DEFAULT_MACRO["vxn"]
        vvix = DEFAULT_MACRO["vvix"]
        dxy = DEFAULT_MACRO["dxy"]
        gold = DEFAULT_MACRO["gold"]
        copper = DEFAULT_MACRO["copper"]
        oil = DEFAULT_MACRO["oil"]
        copper_gold_ratio = DEFAULT_MACRO["copper_gold_ratio"]
        vix_z = DEFAULT_MACRO["vix_z"]
        vxn_z = DEFAULT_MACRO["vxn_z"]
        vvix_z = DEFAULT_MACRO["vvix_z"]

    try:
        pcr_data = yf.Ticker("^PCR").history(period="1y")['Close'].dropna()
        if pcr_data.empty:
            raise ValueError("^PCR data is empty")
        pcr, pcr_z = float(pcr_data.iloc[-1]), float(calc_z_score(pcr_data))
    except Exception as e:
        print(f"   ⚠️ ^PCR 可能已下市或抓取失敗: {e}", flush=True)
        pcr, pcr_z = DEFAULT_MACRO["pcr"], DEFAULT_MACRO["pcr_z"]

    try:
        aud_jpy_data = safe_download_close("AUDJPY=X", period="1mo", progress=False)
        aud_jpy_mom = simple_momentum_pct(aud_jpy_data, default=0.0)
    except Exception as e:
        print(f"⚠️ 抓取 AUD/JPY 動能失敗，改用預設值: {e}", flush=True)
        aud_jpy_mom = DEFAULT_MACRO["aud_jpy_mom"]

    print("   ⏳ 正在抓取 MOVE 指數與板塊輪動指標...", flush=True)
    try:
        try:
            move_data = yf.Ticker("^MOVE").history(period="1y")['Close'].dropna()
            if move_data.empty:
                raise ValueError("^MOVE empty")
            move_idx, move_z = float(move_data.iloc[-1]), float(calc_z_score(move_data))
        except Exception:
            tlt = safe_download_close("TLT", period="1y", progress=False)
            tlt_series = tlt.iloc[:, 0].dropna()
            move_data = (tlt_series.pct_change().rolling(20).std() * np.sqrt(252) * 100 * 5).dropna()
            move_idx = float(move_data.iloc[-1]) if not move_data.empty else DEFAULT_MACRO["move_idx"]
            move_z = float(calc_z_score(move_data)) if not move_data.empty else DEFAULT_MACRO["move_z"]

        target_etfs = ["IWM", "SPY", "XLU", "XLY", "HYG", "TLT", "DBC", "SOXX", "BIL", "SHY", "RSP", "KRE"]
        etfs = safe_download_close(target_etfs, period="1mo", progress=False)

        iwm_spy_mom = relative_momentum_pct(etfs, "IWM", "SPY")
        xlu_xly_mom = relative_momentum_pct(etfs, "XLU", "XLY")
        hyg_tlt_mom = relative_momentum_pct(etfs, "HYG", "TLT")
        soxx_spy_mom = relative_momentum_pct(etfs, "SOXX", "SPY")
        dbc_mom = relative_momentum_pct(etfs, "DBC")
        liquidity_spread = relative_momentum_pct(etfs, "BIL", "SHY")
        rsp_spy_mom = relative_momentum_pct(etfs, "RSP", "SPY")
        kre_spy_mom = relative_momentum_pct(etfs, "KRE", "SPY")
    except Exception as e:
        print(f"⚠️ 抓取 MOVE / 板塊輪動指標失敗，改用預設值: {e}", flush=True)
        move_idx = DEFAULT_MACRO["move_idx"]
        move_z = DEFAULT_MACRO["move_z"]
        iwm_spy_mom = DEFAULT_MACRO["iwm_spy_mom"]
        xlu_xly_mom = DEFAULT_MACRO["xlu_xly_mom"]
        hyg_tlt_mom = DEFAULT_MACRO["hyg_tlt_mom"]
        dbc_mom = DEFAULT_MACRO["dbc_mom"]
        soxx_spy_mom = DEFAULT_MACRO["soxx_spy_mom"]
        liquidity_spread = DEFAULT_MACRO["liquidity_spread"]
        rsp_spy_mom = DEFAULT_MACRO["rsp_spy_mom"]
        kre_spy_mom = DEFAULT_MACRO["kre_spy_mom"]

    print("   ⏳ 正在計算系統靜態相關性矩陣 (系統性風險)...", flush=True)
    sys_corr, corr_matrix = DEFAULT_MACRO["sys_corr"], {}
    current_shares, active_tickers = {}, []
    try:
        response = supabase.table("portfolio_db").select("*").limit(1).execute()
        if response.data:
            db_record = response.data[0]
            for tx in db_record.get("ledger_data", []):
                t = normalize_ticker_symbol(tx.get("ticker"))
                if not t:
                    continue

                # 修正：阻絕 JSON Null 穿透
                raw_shares = tx.get("shares")
                s = float(raw_shares) if raw_shares not in [None, ""] else 0.0

                if str(tx.get("type", "buy")).lower() in ["sell", "賣出"]:
                    s = -s
                current_shares[t] = current_shares.get(t, 0) + s

            active_tickers = [t for t, s in current_shares.items() if s > 0.0001]

            if len(active_tickers) > 1:
                tw_bench = "^TWII"
                mapped_tickers = list(set(map_to_yf_ticker(t, tw_bench=tw_bench) for t in active_tickers))
                port_df = safe_download_close(mapped_tickers, period="6mo", progress=False)
                port_returns = port_df.pct_change().dropna()

                corr_df = port_returns.corr()
                mask = np.triu(np.ones_like(corr_df, dtype=bool), k=1)
                raw_sys_corr = float(corr_df.where(mask).mean().mean())
                sys_corr = raw_sys_corr if not np.isnan(raw_sys_corr) else 0.0
                corr_matrix = port_returns.corr().replace([np.inf, -np.inf], np.nan).fillna(0.0).to_dict()
    except Exception as e:
        print(f"⚠️ 相關性計算失敗: {e}", flush=True)

    macro_payload = {
        "yield_10y": float(round(y10, 2)), "yield_2y": float(round(y3m, 2)), "yield_curve": float(round(y10 - y3m, 2)),
        "hy_spread": float(round(hy_spread, 2)), "btc_1m_mom": float(round(btc_mom, 2)), "market_rf": float(round(y10, 2)),
        "market_rm": float(round(spy_cagr * 100, 2)), "market_sm": float(round(spy_vol * 100, 2)),
        "vix": float(round(vix, 2)), "vix_z": float(round(vix_z, 2)), "vxn": float(round(vxn, 2)), "vxn_z": float(round(vxn_z, 2)),
        "vvix": float(round(vvix, 2)), "vvix_z": float(round(vvix_z, 2)),
        "dxy": float(round(dxy, 2)), "gold_price": float(round(gold, 2)), "oil_price": float(round(oil, 2)), "copper_gold_ratio": float(round(copper_gold_ratio, 4)),
        "move_index": float(round(move_idx, 2)), "move_z": float(round(move_z, 2)),
        "iwm_spy_mom": float(round(iwm_spy_mom, 2)), "xlu_xly_mom": float(round(xlu_xly_mom, 2)),
        "hyg_tlt_mom": float(round(hyg_tlt_mom, 2)), "dbc_mom": float(round(dbc_mom, 2)),
        "soxx_spy_mom": float(round(soxx_spy_mom, 2)), "liquidity_spread": float(round(liquidity_spread, 2)),
        "rsp_spy_mom": float(round(rsp_spy_mom, 2)), "kre_spy_mom": float(round(kre_spy_mom, 2)), "aud_jpy_mom": float(round(aud_jpy_mom, 2)),
        "put_call_ratio": float(round(pcr, 2)), "pcr_z": float(round(pcr_z, 2)),
        "sys_corr": float(round(sys_corr, 2)), "corr_matrix": corr_matrix
    }

    # ==========================================
    # Gemini AI 總結
    # ==========================================
    portfolio_relevance_context = load_portfolio_relevance_context()
    regime_packet = build_regime_packet(macro_payload, portfolio_context=portfolio_relevance_context)
    print(f"🤖 喚醒 Gemini AI 進行格式化 (內部判定階段: {regime_packet['stage_candidate']})...", flush=True)
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
    if GEMINI_API_KEY:
        try:
            client = genai.Client(api_key=GEMINI_API_KEY)
            prompt = f"""
            [SYSTEM_DIRECTIVE]
            Task: Transform deterministic macro signals into evidence-grounded portfolio diagnostic metadata.
            Tone: Institutional Quant, evidence-first, concise, non-sensational. Quantitative evidence outranks narrative.
            Language: STRICTLY Traditional Chinese. ONLY output RAW JSON.

            [TRANSFORMATION_RULES]
            1. STAGE: Translate `stage_candidate` to Traditional Chinese.
            2. SUMMARY: 1 sentence. MUST START WITH "[目前總經形勢: 翻譯後的STAGE]". Describe diagnosis and portfolio implications only; do not invent trades or mispricing.
            3. DETAILS: Return EXACTLY 4 items, one for each key in `top_signal_keys`, in the same order. Include `signal_key`.
            4. DETAILS.TITLE: Traditional Chinese metric name.
            5. DETAILS.DESC: Max 45 chars. Cite the supplied raw value and Z-score when available. Do not infer facts not present in INPUT_DATA.
            6. DETAILS.COLOR: "text-green-400", "text-red-400", "text-gray-400".
            7. DETAILS.ICON: Single emoji.

            [INPUT_DATA]
            {json.dumps(regime_packet, ensure_ascii=False)}

            [EVIDENCE_GUARDRAILS]
            Quantitative evidence outranks narrative. Follow these rules strictly:
            - Sys Corr < 0.30 means low cross-asset correlation / stronger diversification. Never call it correlation collapse, market-structure breakdown, or Beta failure.
            - Sys Corr alone can never establish Beta failure. Only discuss Beta/factor failure when explicit beta or factor-model diagnostics support it.
            - If Alpha p-value is absent OR p >= 0.10, do not claim an Alpha edge, persistent Alpha, high-Alpha opportunity, or ability to extract Alpha. If an estimate is supplied, call it an unproven point estimate.
            - If factor-model R-squared >= 0.80, do not describe Beta/systematic factors as ineffective or failed.
            - Z-score language: abs(Z) < 1 = near normal; 1 <= abs(Z) < 2 = elevated; abs(Z) >= 2 = unusually high/extreme. A single Z-score never proves forced liquidation, deleveraging, or a carry unwind.
            - Forced liquidation / deleveraging / carry unwind requires at least TWO independent confirming stress signals. Otherwise say risk is elevated or consistent with stress, not that liquidation is occurring.
            - Relative momentum is relative performance, not an absolute crash. Do not use bloodbath/crash language unless an absolute drawdown metric confirms it.
            - Positive RSP/SPY means improving market breadth / equal-weight leadership. Do not automatically call it small-cap leadership.
            - Use measured language. Avoid 崩潰、失效、強行榨取、血洗、暴力殺盤 unless the supplied quantitative evidence explicitly meets the rules above.
            - Diagnostic signals alone cannot justify overweight, pair trades, arbitrage, mispricing, or Alpha-seeking actions without explicit portfolio/ranking/valuation evidence.
            [OUTPUT_SCHEMA]
            {{"summary": "<string>", "details": [{{"signal_key": "<one_of_top_signal_keys>", "icon": "<emoji>", "color": "<string_class>", "title": "<string>", "desc": "<string>"}}]}}
            """
            for model_name in ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-2.5-flash"]:
                try:
                    res = generate_gemini_json(client, model_name, prompt)
                    match = re.search(r'\{.*\}', res.text, re.DOTALL)
                    if match:
                        parsed_ai = json.loads(match.group(0))
                        audit_by_key = {row['key']: row for row in regime_packet['signal_audit']}
                        raw_details = parsed_ai.get('details') if isinstance(parsed_ai.get('details'), list) else []
                        detail_by_key = {str(d.get('signal_key')): d for d in raw_details if isinstance(d, dict) and d.get('signal_key')}
                        ordered_details = []
                        for signal_key in regime_packet['top_signal_keys']:
                            row = audit_by_key[signal_key]
                            detail = detail_by_key.get(signal_key) or {
                                'signal_key': signal_key,
                                'icon': '📊',
                                'color': 'text-green-400' if row['model_score'] > 0 else ('text-red-400' if row['model_score'] < 0 else 'text-gray-400'),
                                'title': row['label'],
                                'desc': f"{row['value_display']}；{row['status']}",
                            }
                            detail['signal_key'] = signal_key
                            ordered_details.append(detail)
                        parsed_ai['details'] = ordered_details
                        parsed_ai['signal_audit'] = regime_packet['signal_audit']
                        parsed_ai['secondary_signals'] = [audit_by_key[k] for k in regime_packet['secondary_signal_keys'] if k in audit_by_key]
                        parsed_ai['selection_method'] = 'deterministic_domain_dedup_signal_strength_plus_portfolio_relevance_v3_resilient_weights'
                        parsed_ai['calculated_stage'] = regime_packet['stage_candidate']
                        parsed_ai['model_name'] = model_name
                        macro_payload['ai_analysis'] = parsed_ai
                        print(f"✅ AI 格式轉換成功！(使用模型: {model_name})")
                        break
                except: continue
        except: pass

    print("🚀 正在同步總經數據至 Supabase...", flush=True)
    target_id = 1
    existing = supabase.table("portfolio_db").select("id").limit(1).execute()
    empty_chaos_packet = {
        "liquidity_run_probability": 0.0,
        "stressed_var95": 0.0,
        "stressed_es95": 0.0,
        "contagion_loss_pct": 0.0,
        "fire_sale_loss_pct": 0.0,
        "scenario": {
            "corr_spike": 0.0,
            "vix_shock": 0.0,
            "hy_spread_shock": 0.0
        },
        "fragile_nodes": [],
        "xray_meta": {
            "mrc_table": [],
            "pca": {"pc1_explained": None, "pc3_cum_explained": None},
            "fx": {"net_fx_exposure_pct": None, "usd_nav_impact_1pct_twd": None, "usd_exposure_value_twd": None},
            "lookthrough_overlap": {"status": "missing_holdings_source", "note": "ETF constituent holdings source not connected yet."}
        },
        "tail_meta": {
            "benchmark": None,
            "sample_weeks": 0,
            "conditional_correlation": None,
            "crisis_window_correlation": None,
            "downside_beta": None,
            "joint_downside_hit_rate": None,
            "co_drawdown_frequency": None,
            "rolling_cvar_26w": None,
            "rolling_cvar_52w": None,
            "stressed_cvar": None,
            "tail_dependence_lite": None,
            "crisis_window_label": None,
            "tail_sample_count": 0,
            "crisis_sample_count": 0,
            "co_drawdown_threshold": -10.0,
            "tail_threshold_quantile": 0.05,
            "tail_inference": {
                "status": "not_computed",
                "method": "circular_moving_block_bootstrap_percentile_ci",
                "ci_level": 0.95,
                "bootstrap_replicates_requested": 2000,
                "block_length_weeks": 4,
                "seed": 42,
                "sample_count": 0,
                "downside_sample_count": 0,
                "conditional_corr_ci95_low": None,
                "conditional_corr_ci95_high": None,
                "conditional_corr_valid_reps": 0,
                "crisis_corr_ci95_low": None,
                "crisis_corr_ci95_high": None,
                "crisis_corr_valid_reps": 0,
                "downside_beta_ci95_low": None,
                "downside_beta_ci95_high": None,
                "downside_beta_valid_reps": 0
            },

            "historical_var95_1w": None,
            "historical_es95_1w": None,
            "historical_sample_count_1w": 0,
            "historical_var95_horizon": None,
            "historical_es95_horizon": None,
            "historical_horizon_weeks": 13,
            "historical_horizon_sample_count": 0,
            "historical_horizon_method": "overlapping_compounded_current_weight_returns",

            "jd_var95": None,
            "jd_es95": None,
            "jd_crash_prob": None,
            "jd_tail_loss": None,
            "jd_horizon_weeks": 13,
            "jd_effective_lambda": None,
            "jd_effective_jump_mean": None,
            "jd_effective_jump_std": None,

            "evt_var95": None,
            "evt_es95": None,
            "evt_shape_xi": None,
            "evt_scale_beta": None,
            "evt_threshold": None,
            "evt_exceedance_count": 0,
            "evt_alpha_conf": 0.95
        }
    }
    if existing.data:
        supabase.table("portfolio_db").update({"macro_meta": macro_payload, "chaos_meta": empty_chaos_packet}).eq("id", target_id).execute()
    else:
        supabase.table("portfolio_db").insert({"id": target_id, "macro_meta": macro_payload, "chaos_meta": empty_chaos_packet}).execute()

except Exception as e:
    print(f"🔥 總經數據處理致命錯誤:\n{traceback.format_exc()}", flush=True)
    raise e

# ==========================================
# 3. 股票多因子管線與最佳化
# ==========================================
print("\n⏳ 接著開始執行股票多因子管線與最佳化...", flush=True)

def get_sheet_prices(url_str):
    if not url_str: return {}
    try:
        clean_url = re.sub(r'\[.*?\]\((.*?)\)', r'\1', url_str)
        match = re.search(r'/d/([a-zA-Z0-9-_]+)', clean_url)
        gid_match = re.search(r'[#&?]gid=([0-9]+)', clean_url)
        if not match: return {}
        csv_url = "https://docs.google.com/spreadsheets/d/" + match.group(1) + "/gviz/tq?tqx=out:csv&gid=" + (gid_match.group(1) if gid_match else '0')

        response = requests.get(csv_url, timeout=10)
        df = pd.read_csv(io.StringIO(response.text), header=None)
        price_map = {}
        for _, row in df.iterrows():
            if len(row) >= 2 and pd.notna(row[0]) and pd.notna(row[1]):
                ticker = normalize_ticker_symbol(row[0])
                try:
                    price = float(str(row[1]).replace(',', ''))
                    price_map[ticker] = price
                    if ':' in ticker: price_map[ticker.split(':')[1].strip()] = price
                except Exception as e:
                    print(f"⚠️ Google Sheet 價格解析失敗: {e}", flush=True)
        return price_map
    except Exception as e:
        print(f"⚠️ Google Sheet 報價抓取失敗: {e}", flush=True)
        return {}

def get_optimal_weights(returns_df, stock_meta, min_wt=0.03, max_wt=0.20):
    num_assets = len(returns_df.columns)
    if num_assets == 0: return {}
    mean_returns = returns_df.mean() * 252
    cov_matrix = returns_df.cov() * 252 + np.eye(num_assets) * 1e-6

    if min_wt * num_assets > 1.0: return {col: 1.0/num_assets for col in returns_df.columns}

    crypto_indices, low_risk_indices, tw_and_fund_indices = [], [], []
    for i, ticker in enumerate(returns_df.columns):
        meta = stock_meta.get(ticker, {})
        cat, risk = str(meta.get("category", "")).lower(), str(meta.get("risk", "")).lower()
        if "加密" in cat or "btc" in ticker.lower() or "eth" in ticker.lower(): crypto_indices.append(i)
        if risk == "low" or "低風險" in risk: low_risk_indices.append(i)
        if "台股" in cat or "基金" in cat: tw_and_fund_indices.append(i)

    def neg_sharpe(w): return -(np.sum(mean_returns * w) - 0.02) / np.sqrt(np.dot(w.T, np.dot(cov_matrix, w))) + 1e-4 * np.sum(w**2)

    constraints = [{'type': 'eq', 'fun': lambda x: np.sum(x) - 1}]
    if crypto_indices and (num_assets - len(crypto_indices)) * max_wt >= 0.80: constraints.append({'type': 'ineq', 'fun': lambda x: 0.20 - np.sum(x[crypto_indices])})
    if low_risk_indices and (num_assets - len(low_risk_indices)) * max_wt >= 0.85: constraints.append({'type': 'ineq', 'fun': lambda x: 0.15 - np.sum(x[low_risk_indices])})
    if tw_and_fund_indices and (num_assets - len(tw_and_fund_indices)) * max_wt >= 0.85: constraints.append({'type': 'ineq', 'fun': lambda x: 0.15 - np.sum(x[tw_and_fund_indices])})

    bounds = tuple((min_wt, max_wt) for _ in range(num_assets))
    res = sco.minimize(neg_sharpe, np.array(num_assets * [1./num_assets]), method='SLSQP', bounds=bounds, constraints=constraints, options={'maxiter': 1000})
    return dict(zip(returns_df.columns, np.round(res.x, 4))) if res.success else dict(zip(returns_df.columns, np.round(np.array(num_assets * [1./num_assets]), 4)))

try:
    portfolio_resp = supabase.table("portfolio_db").select("*").limit(1).execute()
    if portfolio_resp.data:
        db_record = portfolio_resp.data[0]
        raw_stock_meta = db_record.get("stock_meta", {}) or {}
        ledger_data = db_record.get("ledger_data", []) or []

        # Canonicalize legacy aliases (e.g. TPE:2317 / 2317.TW -> 2317).
        # Alias metadata is merged first; an already-canonical key wins on conflicts.
        stock_meta = {}
        if isinstance(raw_stock_meta, dict):
            for raw_ticker, raw_meta in raw_stock_meta.items():
                canonical = normalize_ticker_symbol(raw_ticker)
                if not canonical:
                    continue
                dest = stock_meta.setdefault(canonical, {})
                if isinstance(raw_meta, dict):
                    for key, value in raw_meta.items():
                        dest.setdefault(key, value)
            for raw_ticker, raw_meta in raw_stock_meta.items():
                canonical = normalize_ticker_symbol(raw_ticker)
                if canonical and str(raw_ticker).strip().upper() == canonical and isinstance(raw_meta, dict):
                    stock_meta.setdefault(canonical, {}).update(raw_meta)

        ledger_tickers = [
            normalize_ticker_symbol(tx.get("ticker"))
            for tx in ledger_data
            if normalize_ticker_symbol(tx.get("ticker"))
        ]
        sheet_tickers = load_google_sheet_ticker_whitelist()
        all_tickers = sorted(set(stock_meta.keys()) | set(ledger_tickers) | set(sheet_tickers))
        for t in all_tickers:
            stock_meta.setdefault(t, {})

        print("📊 正在從 Google Sheet 抓取自訂報價...", flush=True)
        sheet_prices = get_sheet_prices(db_record.get("settings", {}).get("sheetUrl", ""))

        if all_tickers:
            tw_bench, us_bench = "^TWII", "SPY"
            download_list, yf_tickers = [tw_bench, us_bench], []

            for t in all_tickers:
                target = map_to_yf_ticker(t, tw_bench=tw_bench)
                yf_tickers.append(target)
                if target and target not in download_list:
                    download_list.append(target)

            print(f"⏳ 正在向 Yahoo Finance 請求 {len(download_list)} 檔標的歷史資料...", flush=True)
            # ==========================================
            # 🌟 方案 A: 延長歷史資料長度至 10 年，讓 EVT 與 JD 模型有足夠樣本配適
            # ==========================================
            prices_df = (
                safe_download_close(download_list, period="10y", progress=False)
                .replace([np.inf, -np.inf], np.nan)
                .dropna(axis=1, how="all")
                .sort_index()
            )
            returns = (
                prices_df.pct_change(fill_method=None)
                .replace([np.inf, -np.inf], np.nan)
                .dropna(how="all")
            )

            print("⚖️ 正在過濾真實庫存標的...", flush=True)
            current_shares = {}
            for tx in ledger_data:
                t = normalize_ticker_symbol(tx.get("ticker"))
                if not t: continue

                # 修正：阻絕 JSON Null 穿透
                raw_shares = tx.get("shares")
                s_val = float(raw_shares) if raw_shares not in [None, ""] else 0.0

                current_shares[t] = current_shares.get(t, 0) + (s_val * (-1 if str(tx.get("type", "buy")).lower() in ["sell", "賣出"] else 1))

            ledger_active_tickers = [t for t, s in current_shares.items() if s > 0.0001]
            closed_tickers = sorted([t for t, s in current_shares.items() if abs(s) <= 0.0001])

            # sheet_tickers was loaded before the Yahoo download so research-only
            # candidates receive a mapping and historical data too.

            # Ledger holdings are the source of truth for actionable portfolio exposure.
            # The Google Sheet is a research / target-candidate universe only.
            active_tickers = ledger_active_tickers[:]
            pipeline_tickers = sorted(set(ledger_active_tickers) | set(sheet_tickers))

            print(
                "📌 Active holdings source-of-truth (ledger): "
                + (", ".join(ledger_active_tickers) if ledger_active_tickers else "NONE"),
                flush=True
            )
            print(
                "📌 Analytics pipeline universe (ledger + sheet research candidates): "
                + (", ".join(pipeline_tickers) if pipeline_tickers else "NONE"),
                flush=True
            )

            sheet_only_tickers = sorted(set(sheet_tickers) - set(ledger_active_tickers))
            ledger_only_tickers = sorted(set(ledger_active_tickers) - set(sheet_tickers)) if sheet_tickers else []
            if sheet_only_tickers:
                print(
                    "📄 Sheet-only research candidates (NOT held / NOT actionable): "
                    + ", ".join(sheet_only_tickers),
                    flush=True
                )
            if ledger_only_tickers:
                print(
                    "📌 Ledger holdings absent from Sheet remain active because holdings are authoritative: "
                    + ", ".join(ledger_only_tickers),
                    flush=True
                )

            if closed_tickers:
                print(
                    "📌 Closed / zero-share tickers from ledger: "
                    + ", ".join(closed_tickers[:20])
                    + (" ..." if len(closed_tickers) > 20 else ""),
                    flush=True
                )
            ticker_to_yf = dict(zip(all_tickers, yf_tickers))
            valid_investable = [yf_t for t in active_tickers if (yf_t := ticker_to_yf.get(t)) and yf_t in returns.columns and yf_t not in [tw_bench, us_bench]]

            print(f"✅ 篩選完成：庫存共有 {len(valid_investable)} 檔標的進入最佳化引擎。")

            target_weights = {}
            factor_status = {
                "status": "unavailable",
                "reason_code": "not_run",
                "message": "多因子迴歸尚未執行",
                "sample_count": 0,
                "min_sample_count": 26,
                "weighting_method": "current_market_value_twd",
                "model": "FF5+Momentum+TW_Mkt+Crypto",
            }
            # Never let an old factor snapshot masquerade as a fresh successful run.
            macro_payload.pop("fama_french", None)
            macro_payload["fama_french_status"] = factor_status

            if valid_investable:
                num_assets = len(valid_investable)
                optimizer_returns = returns[valid_investable].dropna(how="any")
                if len(optimizer_returns) >= 30:
                    dynamic_min = 0.0 if num_assets < 5 else min(0.03, 0.9 / num_assets)
                    print(f"🧠 啟動機構級最佳化引擎 (限制 {dynamic_min*100:.0f}%~20%)...", flush=True)
                    target_weights = get_optimal_weights(optimizer_returns, stock_meta, min_wt=dynamic_min, max_wt=1.0 if num_assets < 5 else 0.20)
                else:
                    print(f"⚠️ 最佳化有效完整樣本不足: {len(optimizer_returns)} < 30", flush=True)

                # ==========================================
                # Cross-asset factor model: FF5 + Momentum + TW market + Crypto
                # Current-holdings proxy is weighted by CURRENT TWD MARKET VALUE, never share count.
                # ==========================================
                print("🧠 啟動跨資產 8 因子模型 (FF5 + Momentum + TW_Mkt + Crypto) 迴歸引擎...", flush=True)
                try:
                    import statsmodels.api as sm

                    factor_weights, factor_weight_diag = build_factor_market_value_weights(
                        active_tickers=active_tickers,
                        valid_yf_tickers=valid_investable,
                        ticker_to_yf=ticker_to_yf,
                        current_shares=current_shares,
                        stock_meta=stock_meta,
                        prices_df=prices_df,
                        settings=db_record.get("settings", {}) or {},
                    )
                    factor_status["weight_diagnostics"] = factor_weight_diag

                    if factor_weights.empty:
                        factor_status.update({
                            "reason_code": "market_value_weights_unavailable",
                            "message": "無法建立目前持倉的 TWD 市值權重",
                        })
                    else:
                        domain_kf = "https://mba.tuck.dartmouth.edu"
                        ff5_url = domain_kf + "/pages/faculty/ken.french/ftp/F-F_Research_Data_5_Factors_2x3_daily_CSV.zip"
                        mom_url = domain_kf + "/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_daily_CSV.zip"

                        def parse_french_csv(content):
                            with zipfile.ZipFile(io.BytesIO(content)) as z:
                                name = z.namelist()[0]
                                with z.open(name) as f:
                                    lines = [line.decode('utf-8', errors='ignore') for line in f.readlines()]
                                start_idx = next(
                                    (i - 1 for i, line in enumerate(lines)
                                     if (line.strip().startswith('19') or line.strip().startswith('20')) and ',' in line),
                                    0,
                                )
                                df = pd.read_csv(z.open(name), skiprows=start_idx, index_col=0)
                                df.index = pd.to_datetime(df.index.astype(str).str.strip(), format='%Y%m%d', errors='coerce')
                                df.columns = df.columns.str.strip()
                                return df.dropna().apply(pd.to_numeric, errors='coerce').dropna() / 100.0

                        def fetch_french_zip(url):
                            resp = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
                            resp.raise_for_status()
                            if not resp.content.startswith(b"PK"):
                                raise ValueError("Ken French 回傳的不是 zip 檔")
                            return resp.content

                        ff5_data = parse_french_csv(fetch_french_zip(ff5_url))
                        mom_data = parse_french_csv(fetch_french_zip(mom_url))
                        ff_data = pd.concat([ff5_data, mom_data], axis=1).dropna()

                        custom_prices = (
                            safe_download_close(["^TWII", "BTC-USD"], period="10y", progress=False)
                            .replace([np.inf, -np.inf], np.nan)
                            .dropna(axis=1, how="all")
                            .sort_index()
                        )
                        required_custom = {"^TWII", "BTC-USD"}
                        if not required_custom.issubset(set(custom_prices.columns)):
                            raise ValueError("TW_Mkt / Crypto factor price source incomplete")
                        custom_factors = (
                            custom_prices[["^TWII", "BTC-USD"]]
                            .ffill(limit=3)
                            .pct_change(fill_method=None)
                            .replace([np.inf, -np.inf], np.nan)
                            .dropna(how="any")
                            .rename(columns={"^TWII": "TW_Mkt", "BTC-USD": "Crypto"})
                        )

                        factor_cols = [ticker for ticker in factor_weights.index if ticker in prices_df.columns]
                        factor_prices = prices_df[factor_cols].sort_index().ffill(limit=3)
                        factor_daily_returns = (
                            factor_prices.pct_change(fill_method=None)
                            .replace([np.inf, -np.inf], np.nan)
                            .dropna(how="any")
                        )

                        if len(factor_daily_returns) < 30:
                            factor_status.update({
                                "reason_code": "insufficient_daily_portfolio_samples",
                                "message": f"有效日報酬樣本不足（{len(factor_daily_returns)}/30）",
                            })
                        else:
                            usable_weights = factor_weights.reindex(factor_daily_returns.columns).fillna(0.0)
                            usable_weight_sum = float(usable_weights.sum())
                            if usable_weight_sum <= 0:
                                raise ValueError("factor market-value weights sum to zero")
                            usable_weights = usable_weights / usable_weight_sum

                            daily_port_return = factor_daily_returns.mul(usable_weights, axis=1).sum(axis=1)
                            daily_port_return.index = pd.to_datetime(daily_port_return.index).tz_localize(None)
                            daily_port_return.name = 'Port_Ret'

                            # Weekly frequency absorbs market-calendar/time-zone mismatch.
                            weekly_port = daily_port_return.resample('W-FRI').apply(lambda x: (1 + x).prod() - 1)
                            weekly_ff = ff_data.resample('W-FRI').apply(lambda x: (1 + x).prod() - 1)
                            weekly_custom = custom_factors.resample('W-FRI').apply(lambda x: (1 + x).prod() - 1)
                            aligned_data = (
                                pd.concat([weekly_port, weekly_ff, weekly_custom], axis=1)
                                .replace([np.inf, -np.inf], np.nan)
                                .dropna()
                            )

                            sample_count = int(len(aligned_data))
                            factor_status["sample_count"] = sample_count
                            if sample_count < int(factor_status["min_sample_count"]):
                                factor_status.update({
                                    "reason_code": "insufficient_aligned_weekly_samples",
                                    "message": f"有效週樣本不足（{sample_count}/{factor_status['min_sample_count']}）",
                                })
                            else:
                                aligned_data['TW_Mkt_RF'] = aligned_data['TW_Mkt'] - aligned_data['RF']
                                aligned_data['Crypto_RF'] = aligned_data['Crypto'] - aligned_data['RF']

                                Y = (aligned_data['Port_Ret'] - aligned_data['RF']).astype(float)
                                X = sm.add_constant(
                                    aligned_data[['Mkt-RF', 'SMB', 'HML', 'RMW', 'CMA', 'Mom', 'TW_Mkt_RF', 'Crypto_RF']]
                                ).astype(float)
                                hac_maxlags = 4
                                results = sm.OLS(Y, X).fit(
                                    cov_type="HAC",
                                    cov_kwds={"maxlags": hac_maxlags, "use_correction": True},
                                )
                                alpha_weekly = float(results.params['const'])
                                alpha_t_stat = float(results.tvalues['const'])
                                alpha_p_value = float(results.pvalues['const'])
                                alpha_ci_weekly = results.conf_int(alpha=0.05).loc['const']
                                alpha_ci95_low = float(alpha_ci_weekly.iloc[0] * 52 * 100)
                                alpha_ci95_high = float(alpha_ci_weekly.iloc[1] * 52 * 100)
                                alpha_annualized = float(alpha_weekly * 52 * 100)
                                if alpha_p_value < 0.05 and alpha_ci95_low > 0:
                                    alpha_evidence = "positive_significant_5pct"
                                elif alpha_p_value < 0.05 and alpha_ci95_high < 0:
                                    alpha_evidence = "negative_significant_5pct"
                                elif alpha_p_value < 0.10 and alpha_annualized > 0:
                                    alpha_evidence = "weak_positive_10pct"
                                elif alpha_p_value < 0.10 and alpha_annualized < 0:
                                    alpha_evidence = "weak_negative_10pct"
                                else:
                                    alpha_evidence = "not_statistically_distinguishable_from_zero"

                                macro_payload["fama_french"] = {
                                    "alpha": float(round(alpha_annualized, 2)),
                                    "alpha_hac_t_stat": float(round(alpha_t_stat, 3)),
                                    "alpha_hac_p_value": float(round(alpha_p_value, 6)),
                                    "alpha_hac_ci95_low": float(round(alpha_ci95_low, 2)),
                                    "alpha_hac_ci95_high": float(round(alpha_ci95_high, 2)),
                                    "alpha_evidence": alpha_evidence,
                                    "alpha_inference_method": "OLS_HAC_Newey_West",
                                    "hac_maxlags": hac_maxlags,
                                    "mkt_beta": float(round(results.params['Mkt-RF'], 2)),
                                    "smb": float(round(results.params['SMB'], 2)),
                                    "hml": float(round(results.params['HML'], 2)),
                                    "rmw": float(round(results.params['RMW'], 2)),
                                    "cma": float(round(results.params['CMA'], 2)),
                                    "wml": float(round(results.params['Mom'], 2)),
                                    "tw_mkt": float(round(results.params.get('TW_Mkt_RF', 0), 2)),
                                    "crypto": float(round(results.params.get('Crypto_RF', 0), 2)),
                                    "r_squared": float(round(results.rsquared, 3)),
                                    "adj_r_squared": float(round(results.rsquared_adj, 3)),
                                    "sample_count": sample_count,
                                    "weighting_method": "current_market_value_twd",
                                    "model": "FF5+Momentum+TW_Mkt+Crypto",
                                }
                                factor_status.update({
                                    "status": "available",
                                    "reason_code": "ok",
                                    "message": "模型可用",
                                    "sample_count": sample_count,
                                })
                                print(
                                    f"✅ 8因子運算成功: R²={results.rsquared:.3f}, n={sample_count}, "
                                    f"α={alpha_annualized:.2f}% (HAC t={alpha_t_stat:.2f}, p={alpha_p_value:.3f}), "
                                    f"TW_β={results.params.get('TW_Mkt_RF', 0):.2f}, "
                                    f"Crypto_β={results.params.get('Crypto_RF', 0):.2f}",
                                    flush=True,
                                )
                except Exception as e:
                    factor_status.update({
                        "status": "error",
                        "reason_code": "factor_engine_exception",
                        "message": f"{type(e).__name__}: {str(e)[:180]}",
                    })
                    macro_payload.pop("fama_french", None)
                    print(f"⚠️ 8因子迴歸失敗: {factor_status['message']}", flush=True)

            if not valid_investable:
                factor_status.update({
                    "reason_code": "no_valid_investable_assets",
                    "message": "沒有可用於多因子迴歸的有效持倉標的",
                })
            macro_payload["fama_french_status"] = factor_status
            supabase.table("portfolio_db").update({"macro_meta": macro_payload}).eq("id", target_id).execute()

            for t in active_tickers:
                yf_t = ticker_to_yf.get(t, "")
                if t not in stock_meta:
                    stock_meta[t] = {}
                stock_meta[t]["theme_tag"] = infer_theme_tag(t, stock_meta.get(t, {}))
                stock_meta[t]["liquidity_score"] = compute_liquidity_score(t, yf_t, stock_meta.get(t, {}))
                stock_meta[t]["contagion_score"] = float(stock_meta[t].get("contagion_score", 0.0) or 0.0)

            print("🧠 開始計算各別標的風險參數並寫入資料庫...", flush=True)
            for original_ticker in pipeline_tickers:
                stock_meta.setdefault(original_ticker, {})
                yf_ticker = ticker_to_yf.get(original_ticker, "")
                if original_ticker in sheet_prices:
                    stock_meta[original_ticker]["last_price"] = sheet_prices[original_ticker]

                if yf_ticker in returns.columns:
                    stock_close = prices_df[yf_ticker].dropna()
                    if len(stock_close) < 60: continue

                    bench = tw_bench if yf_ticker.endswith(".TW") else us_bench
                    aligned = pd.concat([returns[yf_ticker], returns[bench]], axis=1).dropna()
                    if len(aligned) < 30: continue

                    bench_var = aligned.iloc[:,1].var()
                    beta_val = round(aligned.iloc[:,0].cov(aligned.iloc[:,1]) / bench_var if bench_var > 0 else 1.0, 2)
                    std_val = round(np.sqrt(aligned.iloc[:,0].var() * 252) * 100, 2)
                    tw_val = float(target_weights.get(yf_ticker, 0.0))

                    rsi_series = ta.rsi(stock_close)
                    macd_frame = ta.macd(stock_close)

                    rsi_val = 50.0
                    if rsi_series is not None and len(rsi_series.dropna()) > 0:
                        rsi_val = float(rsi_series.dropna().iloc[-1])

                    macd_h_val = 0.0
                    if macd_frame is not None and len(macd_frame.dropna()) > 0:
                        # pandas_ta column order is usually MACD, MACDh, MACDs.
                        # Fallback keeps the same order, so iloc[:, 1] remains histogram.
                        macd_h_val = float(macd_frame.dropna().iloc[-1, 1])

                    stock_meta[original_ticker].update({
                        # Do NOT overwrite official beta/std here.
                        # Official single-asset beta/std should be owned by scripts/update_stock_meta.py
                        # to avoid Daily Quant Pipeline and Update Stock Quant Meta fighting each other.
                        "daily_pipeline_beta_calc": beta_val,
                        "daily_pipeline_std_calc": std_val,
                        "rsi": round(rsi_val, 2),
                        "macd_h": round(macd_h_val, 4),
                        "target_weight": tw_val,
                        "theme_tag": infer_theme_tag(original_ticker, stock_meta.get(original_ticker, {})),
                        "liquidity_score": compute_liquidity_score(original_ticker, yf_ticker, stock_meta.get(original_ticker, {}))
                    })
                    print(f"✅ [{original_ticker}] 診斷更新 -> daily_beta: {beta_val:.2f}, daily_std: {std_val:.1f}%, 目標權重: {tw_val*100:.2f}%")

            print("\n⚖️ 啟動自動再平衡引擎：計算目標權重落差與交易訊號...", flush=True)
            raw_asset_values, rebalance_signals = {}, []
            for t in pipeline_tickers:
                shares = current_shares.get(t, 0)
                lp = stock_meta.get(t, {}).get("last_price", 0.0)
                if lp == 0.0 and t in all_tickers:
                    yf_idx = all_tickers.index(t)
                    if yf_tickers and yf_idx < len(yf_tickers) and yf_tickers[yf_idx] in prices_df.columns:
                        series = prices_df[yf_tickers[yf_idx]].dropna()
                        if len(series):
                            lp = float(series.iloc[-1])
                raw_asset_values[t] = max(0, shares * lp)

            raw_portfolio_value = sum(raw_asset_values.get(t, 0.0) for t in ledger_active_tickers)
            # Share-count thresholds are unsafe for fractional crypto / US assets. Exclude only
            # economically immaterial remnants: max(NT$100, 0.02% of raw portfolio value).
            economic_dust_threshold_twd = max(100.0, raw_portfolio_value * 0.0002) if raw_portfolio_value > 0 else 100.0
            economic_dust_tickers = sorted([
                t for t in ledger_active_tickers
                if 0.0 < raw_asset_values.get(t, 0.0) < economic_dust_threshold_twd
            ])
            material_active_tickers = [
                t for t in ledger_active_tickers
                if raw_asset_values.get(t, 0.0) >= economic_dust_threshold_twd
            ]
            if ledger_active_tickers and not material_active_tickers:
                material_active_tickers = ledger_active_tickers[:]
                economic_dust_tickers = []

            active_tickers = material_active_tickers
            asset_values = {
                t: (raw_asset_values.get(t, 0.0) if t in active_tickers or is_hard_buffer_ticker(t) else 0.0)
                for t in pipeline_tickers
            }
            portfolio_value = sum(asset_values.get(t, 0.0) for t in active_tickers)

            if economic_dust_tickers:
                print(
                    f"🧹 Economic dust excluded (< NT${economic_dust_threshold_twd:,.2f}): "
                    + ", ".join(economic_dust_tickers),
                    flush=True
                )

            liquidity_buffer_ratio = (
                db_record.get("settings", {}).get("liquidityBufferRatio", 0.0)
                if isinstance(db_record.get("settings", {}), dict) else 0.0
            )

            contagion_scores = compute_contagion_scores(active_tickers, corr_matrix, stock_meta, ticker_to_yf=ticker_to_yf)
            for t, score in contagion_scores.items():
                if t not in stock_meta:
                    stock_meta[t] = {}
                stock_meta[t]["contagion_score"] = score

            chaos_packet = build_chaos_packet(
                macro_payload=macro_payload,
                active_tickers=active_tickers,
                asset_values=asset_values,
                stock_meta=stock_meta,
                liquidity_buffer_ratio=liquidity_buffer_ratio,
                ticker_to_yf=ticker_to_yf
            )

            # Realized Jensen alpha: use actual cash-flow-adjusted NAV snapshot returns,
            # not a current-weight historical reconstruction. Report both SPY and ^TWII
            # because a mixed cross-asset portfolio has no uniquely correct CAPM benchmark.
            try:
                alpha_regression = compute_jensen_alpha_regression(
                    history_data=db_record.get("history_data") or [],
                    ledger_data=ledger_data,
                )
                previous_alpha = (
                    db_record.get("chaos_meta", {}).get("alpha_regression")
                    if isinstance(db_record.get("chaos_meta", {}), dict)
                    else None
                )
                if (
                    alpha_regression.get("status") not in {"available", "partial"}
                    and isinstance(previous_alpha, dict)
                    and previous_alpha.get("status") in {"available", "partial", "stale_cache"}
                ):
                    cached_alpha = dict(previous_alpha)
                    cached_alpha["status"] = "stale_cache"
                    cached_alpha["refresh_status"] = "FAILED_USING_LAST_VALID"
                    cached_alpha["refresh_error"] = alpha_regression.get("error") or alpha_regression.get("status")
                    alpha_regression = cached_alpha
                chaos_packet["alpha_regression"] = alpha_regression
                print(
                    f"✅ Jensen alpha regression: status={alpha_regression.get('status')} "
                    f"benchmarks={list((alpha_regression.get('benchmarks') or {}).keys())}",
                    flush=True
                )
            except Exception as exc:
                previous_alpha = (
                    db_record.get("chaos_meta", {}).get("alpha_regression")
                    if isinstance(db_record.get("chaos_meta", {}), dict)
                    else None
                )
                if isinstance(previous_alpha, dict):
                    cached_alpha = dict(previous_alpha)
                    cached_alpha["status"] = "stale_cache"
                    cached_alpha["refresh_status"] = "EXCEPTION_USING_LAST_VALID"
                    cached_alpha["refresh_error"] = f"{type(exc).__name__}: {exc}"
                    chaos_packet["alpha_regression"] = cached_alpha
                else:
                    chaos_packet["alpha_regression"] = {
                        "status": "unavailable",
                        "error": f"{type(exc).__name__}: {exc}"
                    }
                print(f"⚠️ Jensen alpha regression failed: {exc}", flush=True)

            xray_meta = compute_xray_meta(
                active_tickers=active_tickers,
                asset_values=asset_values,
                stock_meta=stock_meta,
                returns_df=returns,
                ticker_to_yf=ticker_to_yf
            )
            tail_meta = compute_tail_meta(
                active_tickers=active_tickers,
                asset_values=asset_values,
                prices_df=prices_df,
                stock_meta=stock_meta,
                ticker_to_yf=ticker_to_yf,
                tw_bench=tw_bench,
                us_bench=us_bench
            )

            chaos_packet["xray_meta"] = xray_meta
            chaos_packet["tail_meta"] = tail_meta

            chaos_packet["jump_diffusion"] = {
                "jd_var95": tail_meta.get("jd_var95"),
                "jd_es95": tail_meta.get("jd_es95"),
                "jd_crash_prob": tail_meta.get("jd_crash_prob"),
                "jd_tail_loss": tail_meta.get("jd_tail_loss"),
                "jd_horizon_weeks": tail_meta.get("jd_horizon_weeks")
            }

            chaos_packet["evt_tail"] = {
                "evt_var95": tail_meta.get("evt_var95"),
                "evt_es95": tail_meta.get("evt_es95"),
                "evt_shape_xi": tail_meta.get("evt_shape_xi"),
                "evt_scale_beta": tail_meta.get("evt_scale_beta"),
                "evt_threshold": tail_meta.get("evt_threshold"),
                "evt_exceedance_count": tail_meta.get("evt_exceedance_count"),
                "evt_alpha_conf": tail_meta.get("evt_alpha_conf"),
                "evt_return_frequency": tail_meta.get("evt_return_frequency"),
                "evt_horizon_days": tail_meta.get("evt_horizon_days"),
                "evt_robustness": tail_meta.get("evt_robustness")
            }
            chaos_packet["evt_robustness"] = tail_meta.get("evt_robustness")

            # ==========================================
            # 🌟 [START] 再平衡引擎 & Buffer Floor 斷路器機制
            # ==========================================
            print(f"\n💰 當前投資組合總淨值估算: {portfolio_value:,.2f}")

            rebalance_signals = []
            blocked_buy_signals = []

            if portfolio_value > 0:
                buffer_floor_wt = max(0.0, min(float(liquidity_buffer_ratio or 0.0) / 100.0, 0.80))

                available_buffer_names = [t for t in all_tickers if is_hard_buffer_ticker(t)]
                if not available_buffer_names:
                    available_buffer_names = ["SHY", "BOXX"]

                current_buffer_value = sum(asset_values.get(t, 0.0) for t in available_buffer_names)
                current_buffer_wt = current_buffer_value / portfolio_value if portfolio_value > 0 else 0.0

                buffer_gap_wt = max(0.0, buffer_floor_wt - current_buffer_wt)
                buffer_gap_value = portfolio_value * buffer_gap_wt

                per_buffer_fill_wt = (buffer_gap_wt / len(available_buffer_names)) if available_buffer_names else 0.0

                print(
                    f"🛡️ Buffer Floor 檢查 -> 目標: {buffer_floor_wt*100:.1f}%, "
                    f"目前: {current_buffer_wt*100:.1f}%, 缺口: {buffer_gap_wt*100:.1f}%"
                )

                sell_signals = []
                buffer_buy_signals = []
                risk_buy_signals = []

                stale_meta_tickers = sorted([
                    t for t in all_tickers
                    if t not in active_tickers and not is_hard_buffer_ticker(t)
                ])
                for stale_ticker in stale_meta_tickers:
                    if stale_ticker in stock_meta and isinstance(stock_meta.get(stale_ticker), dict):
                        # Keep historical metadata, but do not let stale target_weight create false BUY signals.
                        stock_meta[stale_ticker]["target_weight"] = 0.0
                        stock_meta[stale_ticker]["is_active_holding"] = False

                if stale_meta_tickers:
                    print(
                        "🧹 已排除非持倉 / 已平倉標的，不產生再平衡訊號: "
                        + ", ".join(stale_meta_tickers[:20])
                        + (" ..." if len(stale_meta_tickers) > 20 else ""),
                        flush=True
                    )

                rebalance_universe = sorted(set(active_tickers) | set(available_buffer_names))
                print(
                    "🎯 Rebalance universe 只使用 active holdings + buffer: "
                    + ", ".join(rebalance_universe),
                    flush=True
                )

                for t in rebalance_universe:
                    if t not in stock_meta:
                        stock_meta[t] = {}
                    stock_meta[t]["is_active_holding"] = bool(t in active_tickers)
                    base_tw = float(stock_meta.get(t, {}).get("target_weight", 0.0) or 0.0)
                    cw = asset_values.get(t, 0.0) / portfolio_value if portfolio_value > 0 else 0.0

                    effective_tw = base_tw
                    if is_hard_buffer_ticker(t):
                        effective_tw = max(base_tw, cw + per_buffer_fill_wt)

                    delta_w = effective_tw - cw
                    if abs(delta_w) <= 0.01:
                        continue

                    direction = "ADD" if delta_w > 0 else "TRIM"
                    action_str = "BUY (加碼)" if direction == "ADD" else "SELL (減碼)"
                    trade_amount = round((portfolio_value * effective_tw) - asset_values.get(t, 0.0), 2)
                    signal_type = "BUFFER_REPLENISHMENT" if is_hard_buffer_ticker(t) and delta_w > 0 and buffer_gap_wt > 0.0001 else "TARGET_DRIFT"

                    signal = {
                        "ticker": t,
                        "direction": direction,
                        "signal_type": signal_type,
                        "execution_status": "ACTIONABLE",
                        "action": action_str,
                        "current_weight": f"{cw*100:.2f}%",
                        "target_weight": f"{effective_tw*100:.2f}%",
                        "delta_weight": f"{delta_w*100:.2f}%",
                        "current_weight_pct": round(cw * 100, 4),
                        "target_weight_pct": round(effective_tw * 100, 4),
                        "signed_drift_pp": round((cw - effective_tw) * 100, 4),
                        "delta_to_target_pp": round(delta_w * 100, 4),
                        "rule_threshold_pp": 1.0,
                        "trade_amount": trade_amount
                    }

                    if delta_w < 0:
                        signal["reason"] = "目前權重高於目標超過規則門檻，候選動作為 TRIM"
                        sell_signals.append(signal)
                        print(f"   [{t}] {direction} -> 目標: {effective_tw*100:.1f}%, 當前: {cw*100:.1f}%")
                        continue

                    if buffer_gap_wt > 0.0001:
                        if is_hard_buffer_ticker(t):
                            signal["reason"] = "補足硬緩衝 (SHY / BOXX) 至最低安全邊際"
                            buffer_buy_signals.append(signal)
                            print(f"   [{t}] {direction} -> 目標: {effective_tw*100:.1f}%, 當前: {cw*100:.1f}% [優先補 Buffer]")
                        else:
                            blocked = dict(signal)
                            blocked["execution_status"] = "BLOCKED_BY_BUFFER"
                            blocked["reason"] = "目標低配但硬緩衝缺口尚未補足；ADD 暫不可執行"
                            blocked_buy_signals.append(blocked)
                            print(f"   [{t}] ADD BLOCKED -> Buffer 缺口尚未補足 (目標 {buffer_floor_wt*100:.1f}%)")
                        continue

                    signal["reason"] = "目前權重低於目標超過規則門檻，候選動作為 ADD"
                    risk_buy_signals.append(signal)
                    print(f"   [{t}] {direction} -> 目標: {effective_tw*100:.1f}%, 當前: {cw*100:.1f}%")

                rebalance_signals = sell_signals + buffer_buy_signals + risk_buy_signals

                rebalance_meta = {
                    "buffer_floor_pct": round(buffer_floor_wt * 100, 2),
                    "current_buffer_pct": round(current_buffer_wt * 100, 2),
                    "buffer_gap_pct": round(buffer_gap_wt * 100, 2),
                    "buffer_gap_value": round(buffer_gap_value, 2),
                    "buffer_blocking_risk_buys": bool(buffer_gap_wt > 0.0001),
                    "hard_buffer_tickers": available_buffer_names,
                    "universe_policy": "material_ledger_holdings_plus_hard_buffer_only",
                    "sheet_only_tickers_excluded": sheet_only_tickers,
                    "economic_dust_threshold_twd": round(economic_dust_threshold_twd, 2),
                    "economic_dust_tickers_excluded": economic_dust_tickers,
                    "rule_threshold_pp": 1.0,
                    "signals": rebalance_signals,
                    "blocked_signals": blocked_buy_signals,
                    "signal_count": len(rebalance_signals),
                    "blocked_signal_count": len(blocked_buy_signals)
                }
            else:
                rebalance_meta = {
                    "buffer_floor_pct": round(float(liquidity_buffer_ratio or 0.0), 2),
                    "current_buffer_pct": 0.0,
                    "buffer_gap_pct": 0.0,
                    "buffer_gap_value": 0.0,
                    "buffer_blocking_risk_buys": False,
                    "hard_buffer_tickers": ["SHY", "BOXX"],
                    "universe_policy": "material_ledger_holdings_plus_hard_buffer_only",
                    "sheet_only_tickers_excluded": sheet_only_tickers,
                    "economic_dust_threshold_twd": round(economic_dust_threshold_twd, 2),
                    "economic_dust_tickers_excluded": economic_dust_tickers,
                    "rule_threshold_pp": 1.0,
                    "signals": [],
                    "blocked_signals": [],
                    "signal_count": 0,
                    "blocked_signal_count": 0
                }

            supabase.table("portfolio_db").update({
                "stock_meta": stock_meta,
                "chaos_meta": chaos_packet,
                "rebalance_meta": rebalance_meta
            }).eq("id", target_id).execute()

            if rebalance_signals and GEMINI_API_KEY:
                print("🤖 喚醒 AI 撰寫再平衡交易執行報告...", flush=True)
                rebalance_prompt = f"""
                [SYSTEM_DIRECTIVE]
                Task: Generate a high-conviction, logically flawless rebalance execution plan.
                Tone: Institutional Risk Manager & Quant Trader. Coldly rational, strictly data-driven.
                Language: STRICTLY Traditional Chinese (繁體中文). ONLY JSON output.

                [LOGICAL_GUARDRAILS]
                - CRITICAL: DO NOT confuse "Sector Rotation / Capital Efficiency" with "Hedging".
                - TRUE HEDGING means moving to cash, bonds, or negative-beta assets.
                - DO NOT suggest buying high-beta, risk-on assets (like Crypto or Tech stocks) as a "hedge" against market risks.
                - If the trades involve moving capital to high-beta assets, explicitly frame it as "Risk-On Rotation", "Pursuing Alpha", or "Capitalizing on Momentum", NEVER as "Hedging".
                - Execution List contains ACTIONABLE signals only. A BLOCKED_BY_BUFFER ADD is not executable until the buffer condition clears.
                - Sheet-only research candidates and economic-dust remnants are outside the actionable rebalance universe. Never reopen them from stale target metadata.

                [INPUT_DATA]
                Macro Summary: {macro_payload.get('ai_analysis', {}).get('summary', '無')}
                Execution List (ACTIONABLE only): {json.dumps(rebalance_signals, ensure_ascii=False)}
                Blocked List: {json.dumps(blocked_buy_signals, ensure_ascii=False)}
                Sheet-only excluded: {json.dumps(sheet_only_tickers, ensure_ascii=False)}
                Economic dust excluded: {json.dumps(economic_dust_tickers, ensure_ascii=False)}
                Buffer Status: Gap {rebalance_meta['buffer_gap_pct']}%, Blocks Risk Buys: {rebalance_meta['buffer_blocking_risk_buys']}

                [EVIDENCE_GUARDRAILS]
            Quantitative evidence outranks narrative. Follow these rules strictly:
            - Sys Corr < 0.30 means low cross-asset correlation / stronger diversification. Never call it correlation collapse, market-structure breakdown, or Beta failure.
            - Sys Corr alone can never establish Beta failure. Only discuss Beta/factor failure when explicit beta or factor-model diagnostics support it.
            - If Alpha p-value is absent OR p >= 0.10, do not claim an Alpha edge, persistent Alpha, high-Alpha opportunity, or ability to extract Alpha. If an estimate is supplied, call it an unproven point estimate.
            - If factor-model R-squared >= 0.80, do not describe Beta/systematic factors as ineffective or failed.
            - Z-score language: abs(Z) < 1 = near normal; 1 <= abs(Z) < 2 = elevated; abs(Z) >= 2 = unusually high/extreme. A single Z-score never proves forced liquidation, deleveraging, or a carry unwind.
            - Forced liquidation / deleveraging / carry unwind requires at least TWO independent confirming stress signals. Otherwise say risk is elevated or consistent with stress, not that liquidation is occurring.
            - Relative momentum is relative performance, not an absolute crash. Do not use bloodbath/crash language unless an absolute drawdown metric confirms it.
            - Positive RSP/SPY means improving market breadth / equal-weight leadership. Do not automatically call it small-cap leadership.
            - Use measured language. Avoid 崩潰、失效、強行榨取、血洗、暴力殺盤 unless the supplied quantitative evidence explicitly meets the rules above.
            [OUTPUT_SCHEMA]
                {{
                    "execution_summary": "<string_1_sentence_rationale_linking_macro_to_trades_in_traditional_chinese_with_strict_financial_logic>",
                    "priority_trades": [ {{"ticker": "<string>", "reason": "<string_short_rationale>"}} ]
                }}
                """

                ai_success = False
                # Hydrogen for rebalance narrative; retain Flash fallback without changing trade calculations.
                for model_name in ["gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-2.5-flash"]:
                    try:
                        print(f"   嘗試使用 {model_name} 生成報告...", flush=True)
                        res = generate_gemini_json(client, model_name, rebalance_prompt)
                        rb_match = re.search(r'\{.*\}', res.text, re.DOTALL)

                        if rb_match:
                            rebalance_meta["signals"] = rebalance_signals
                            rebalance_meta["ai_execution_plan"] = json.loads(rb_match.group(0))

                            supabase.table("portfolio_db").update({
                                "rebalance_meta": rebalance_meta
                            }).eq("id", target_id).execute()

                            print(f"✅ 再平衡交易清單與 AI 執行報告已成功同步至 Supabase！({model_name})")
                            ai_success = True
                            break
                    except Exception as e:
                        print(f"   ⚠️ {model_name} 生成失敗: {e}")

                # 如果所有模型都因 503 失敗，確保基本交易訊號仍能寫入資料庫
                if not ai_success:
                    print("⚠️ 所有模型皆因負載問題無法生成報告，僅上傳基礎交易訊號至 Supabase。")
                    rebalance_meta["signals"] = rebalance_signals
                    supabase.table("portfolio_db").update({
                        "rebalance_meta": rebalance_meta
                    }).eq("id", target_id).execute()

except Exception as e:
    print(f"🔥 股票管線致命錯誤:\n{traceback.format_exc()}", flush=True)
    raise e
