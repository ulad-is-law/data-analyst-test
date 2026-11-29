import time
from pathlib import Path

import pandas as pd
import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

COMTRADE_URL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
PARTNERS_REF_URL = "https://comtradeapi.un.org/files/v1/app/reference/partnerAreas.json"

REPORTER_BELARUS = "112"
YEAR = "2021"

# Маппинг 2-значных кодов HS на 6 групп из файлов Задания 1
HS_TO_GROUP = {
    "02": "food_agri",
    "04": "food_agri",
    "15": "food_agri",
    "17": "food_agri",
    "23": "food_agri",
    "44": "wood_furniture",
    "94": "wood_furniture",
    "30": "chem_pharma",
    "39": "chem_pharma",
    "40": "chem_pharma",
    "54": "chem_pharma",
    "55": "chem_pharma",
    "72": "metals",
    "73": "metals",
    "84": "machinery_elec",
    "85": "machinery_elec",
    "87": "vehicles",
}

# Исключаем служебные агрегаты ООН (Весь мир, Неизвестные территории, СЭЗ и т.д.)
EXCLUDE_PARTNER_CODES = {0, 490, 568, 637, 837, 838, 839, 899}


def fetch_partner_reference() -> dict[int, tuple[str, str]]:
    """Загружает справочник стран ООН: partnerCode -> (название, ISO3)."""
    resp = requests.get(PARTNERS_REF_URL, timeout=30)
    resp.raise_for_status()
    results = resp.json().get("results", [])
    ref = {}
    for item in results:
        try:
            pid = int(item["id"])
        except (ValueError, TypeError, KeyError):
            continue
        name = str(item.get("text", "")).strip()
        iso3 = str(item.get("PartnerCodeIsoAlpha3") or item.get("iso3") or "").strip()
        ref[pid] = (name, iso3)
    return ref


def fetch_chapter_flow(cmd_code: str, flow_code: str, retries: int = 3) -> list[dict]:
    """Выгружает данные по одному 2-значному коду ТН ВЭД и одному направлению (M/X)."""
    params = {
        "reporterCode": REPORTER_BELARUS,
        "period": YEAR,
        "cmdCode": cmd_code,
        "flowCode": flow_code,
        "partner2Code": "0",   # Только итоговые данные без разбивки по 2-му партнёру
        "motCode": "0",        # Все виды транспорта суммарно
        "customsCode": "C00",  # Все таможенные процедуры суммарно
    }
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(COMTRADE_URL, params=params, timeout=30)
            if resp.status_code == 429:
                wait = 3 * attempt
                print(f"  [429] Лимит запросов, жду {wait} сек...")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp.json().get("data", [])
        except Exception as e:
            if attempt == retries:
                print(f"  [ОШИБКА] HS {cmd_code} ({flow_code}): {e}")
                return []
            time.sleep(2 * attempt)
    return []


def main() -> None:
    print("1. Загружаю справочник стран UN Comtrade...")
    partner_ref = fetch_partner_reference()
    print(f"   Загружено записей в справочнике: {len(partner_ref)}")

    print(f"\n2. Выгружаю торговлю Беларуси за {YEAR} год по {len(HS_TO_GROUP)} кодам ТН ВЭД...")
    raw_rows = []
    for cmd_code, group in HS_TO_GROUP.items():
        for flow_code in ("M", "X"):
            data = fetch_chapter_flow(cmd_code, flow_code)
            for row in data:
                p_code = row.get("partnerCode")
                val = row.get("primaryValue")
                if p_code is None or val is None or val <= 0:
                    continue
                p_code = int(p_code)
                if p_code in EXCLUDE_PARTNER_CODES:
                    continue

                ref_name, ref_iso3 = partner_ref.get(p_code, ("", ""))
                iso3 = str(row.get("partnerISO") or ref_iso3 or "").strip()
                name = str(row.get("partnerDesc") or ref_name or f"Code_{p_code}").strip()

                raw_rows.append({
                    "partner_code": p_code,
                    "iso3": iso3,
                    "country": name,
                    "flow": flow_code,
                    "hs2": cmd_code,
                    "group": group,
                    "trade_usd": float(val),
                })
            print(f"   HS {cmd_code} ({flow_code}) -> получено строк: {len(data)}")
            time.sleep(0.5)

    if not raw_rows:
        raise RuntimeError("Не удалось получить данные из UN Comtrade API.")

    df_raw = pd.DataFrame(raw_rows)
    raw_path = PROCESSED_DIR / "belarus_comtrade_2021_raw.csv"
    df_raw.to_csv(raw_path, index=False)
    print(f"\nСырые данные сохранены: {raw_path} (строк: {len(df_raw)})")

    # 3. Агрегация в матрицу: страна x 6 товарных групп (в USD)
    # Берём только валидные страны с 3-буквенным ISO-кодом
    df_valid = df_raw[df_raw["iso3"].str.len() == 3].copy()

    pivot_usd = (
        df_valid.pivot_table(
            index=["partner_code", "iso3", "country"],
            columns="group",
            values="trade_usd",
            aggfunc="sum",
            fill_value=0.0,
        )
        .reset_index()
    )

    group_cols = ["food_agri", "wood_furniture", "chem_pharma", "metals", "machinery_elec", "vehicles"]
    for col in group_cols:
        if col not in pivot_usd.columns:
            pivot_usd[col] = 0.0

    pivot_usd["total_trade_usd"] = pivot_usd[group_cols].sum(axis=1)
    pivot_usd = pivot_usd.sort_values("total_trade_usd", ascending=False).reset_index(drop=True)

    # Сохраняем полную таблицу объёмов в USD (пригодится для анализа порога отсечения в ноутбуке)
    usd_path = PROCESSED_DIR / "trade_volumes_by_country_2021.csv"
    pivot_usd.to_csv(usd_path, index=False)

    # Формируем матрицу долей (по всем странам с оборотом > 0; порог отсечения шума обоснуем в ноутбуке)
    df_shares = pivot_usd.copy()
    for col in group_cols:
        df_shares[col] = (df_shares[col] / df_shares["total_trade_usd"]).round(6)

    shares_path = PROCESSED_DIR / "trade_shares_matrix_2021.csv"
    df_shares.to_csv(shares_path, index=False)

    print(f"\nГотово! Всего стран-партнёров: {len(df_shares)}")
    print(f"Стран с оборотом >= $10 млн: {(df_shares['total_trade_usd'] >= 10_000_000).sum()}")
    print(f"Стран с оборотом >= $20 млн: {(df_shares['total_trade_usd'] >= 20_000_000).sum()}")
    print(f" -> {usd_path}")
    print(f" -> {shares_path}\n")

    print("=== Топ-12 торговых партнёров по 6 группам (2021 г.) ===")
    preview = df_shares.head(12).copy()
    preview["total_mln_usd"] = (preview["total_trade_usd"] / 1e6).round(1)
    cols_show = ["country", "iso3", "total_mln_usd"] + group_cols
    print(preview[cols_show].to_string(index=False))


if __name__ == "__main__":
    main()