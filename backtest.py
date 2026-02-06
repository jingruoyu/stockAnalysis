"""
Stock Prediction Backtest Script

回测框架：
1. 选择历史日期作为"预测日"
2. 使用预测日之前的数据生成5日预测
3. 对比预测与实际价格，计算准确率
4. 将回测结果保存到SQLite数据库
"""

import sys
import json
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
import pandas as pd

from src.tools import build_analysis_payload, get_price_history
from src.database.core import (
    open_db, init_db, create_run, upsert_symbol, 
    insert_prediction, get_symbol_id, insert_price_daily
)


# 回测配置
BACKTEST_DATES = [
    "2026-01-06",  # 月初
    "2026-01-13",  # 第2周
    "2026-01-20",  # 第3周
    "2026-01-27",  # 第4周
]

# 回测股票（6支代表性股票）
BACKTEST_STOCKS = [
    ("MSFT", "US"),
    ("AAPL", "US"),
    ("NVDA", "US"),
    ("TSLA", "US"),
    ("0700.HK", "HK"),
    ("BABA", "US"),
]


def parse_predicted_range(range_str: str) -> Optional[Tuple[float, float]]:
    """解析预测范围字符串，如 '385-425' -> (385.0, 425.0)"""
    if not range_str:
        return None
    try:
        parts = range_str.strip().split('-')
        if len(parts) == 2:
            low = float(parts[0].strip())
            high = float(parts[1].strip())
            return (low, high)
    except:
        pass
    return None


def calculate_backtest_metrics(
    predicted_range: str,
    trend_label: str,
    actual_prices: List[float],
    base_price: float
) -> Dict[str, Any]:
    """
    计算回测准确率指标
    
    Args:
        predicted_range: 预测范围字符串，如 '385-425'
        trend_label: 趋势标签，如 'bearish', 'bullish', 'neutral'
        actual_prices: 未来5日实际价格列表
        base_price: 预测日的收盘价
    
    Returns:
        包含各项指标的字典
    """
    metrics = {
        "direction_correct": False,
        "range_hit_count": 0,
        "range_hit_rate": 0.0,
        "avg_deviation_pct": 0.0,
        "trend_correct": False,
        "predicted_low": None,
        "predicted_high": None,
        "predicted_mid": None,
        "actual_prices": actual_prices,
        "actual_range": (min(actual_prices), max(actual_prices)) if actual_prices else None,
    }
    
    # 解析预测范围
    range_tuple = parse_predicted_range(predicted_range)
    if not range_tuple or not actual_prices:
        return metrics
    
    pred_low, pred_high = range_tuple
    pred_mid = (pred_low + pred_high) / 2
    
    metrics["predicted_low"] = pred_low
    metrics["predicted_high"] = pred_high
    metrics["predicted_mid"] = pred_mid
    
    # 1. 方向准确性：预测涨跌方向是否正确
    predicted_direction = "up" if pred_mid > base_price else "down" if pred_mid < base_price else "flat"
    actual_final_price = actual_prices[-1] if actual_prices else base_price
    actual_direction = "up" if actual_final_price > base_price else "down" if actual_final_price < base_price else "flat"
    metrics["direction_correct"] = (predicted_direction == actual_direction)
    
    # 2. 范围命中率：实际价格落在预测范围内的比例
    hit_count = sum(1 for price in actual_prices if pred_low <= price <= pred_high)
    metrics["range_hit_count"] = hit_count
    metrics["range_hit_rate"] = hit_count / len(actual_prices) if actual_prices else 0.0
    
    # 3. 平均偏差：预测中点与实际价格的平均偏差百分比
    deviations = [abs(price - pred_mid) / pred_mid * 100 for price in actual_prices]
    metrics["avg_deviation_pct"] = sum(deviations) / len(deviations) if deviations else 0.0
    
    # 4. 趋势判断准确性
    trend_map = {
        "bearish": "down",
        "bullish": "up",
        "neutral": "flat",
        "neutral_bearish": "down",
        "neutral_bullish": "up",
    }
    predicted_trend = trend_map.get(trend_label.lower(), "unknown")
    metrics["trend_correct"] = (predicted_trend == actual_direction)
    
    return metrics


def get_actual_prices_after_date(
    symbol: str, 
    market: str, 
    start_date: str, 
    days: int = 5
) -> List[float]:
    """
    获取指定日期之后的实际价格（用于验证预测）
    
    Args:
        symbol: 股票代码
        market: 市场
        start_date: 起始日期（预测日期）
        days: 获取天数
    
    Returns:
        实际价格列表（收盘价）
    """
    # 获取更多天数的数据以确保有足够的交易日
    end_date = (datetime.strptime(start_date, "%Y-%m-%d") + timedelta(days=days+10)).strftime("%Y-%m-%d")
    
    price_data = get_price_history(symbol, market, days=days+10, end_date=end_date)
    records = price_data.get("records", [])
    
    if not records:
        return []
    
    # 筛选start_date之后的价格
    df = pd.DataFrame(records)
    df['Date'] = pd.to_datetime(df['Date'])
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    
    df_after = df[df['Date'] > start_dt].sort_values('Date')
    prices = df_after['Close'].head(days).tolist()
    
    return prices


def simulate_prediction_for_date(
    symbol: str,
    market: str,
    prediction_date: str,
    db_path: str = "data/stock_analysis.db"
) -> Dict[str, Any]:
    """
    模拟在指定日期进行预测
    
    注意：这里不使用LLM生成预测，而是采用简单的技术分析规则，
    因为真实的LLM预测需要完整的新闻分析和复杂的prompt工程。
    
    在生产环境中，应该调用完整的分析流程。
    """
    # 获取预测日之前的30天数据
    payload = build_analysis_payload(
        symbol=symbol,
        market=market,
        target_date=prediction_date,
        days=30,
        days_lookback=3,
        fetch_full_content=False
    )
    
    price_records = payload.get("price", {}).get("records", [])
    if not price_records:
        return {
            "symbol": symbol,
            "market": market,
            "prediction_date": prediction_date,
            "error": "No price data available"
        }
    
    # 获取最新价格和技术指标
    latest = price_records[-1]
    base_price = latest.get("Close")
    rsi = latest.get("RSI")
    macd = latest.get("MACD")
    signal = latest.get("Signal")
    ma5 = latest.get("MA5")
    ma20 = latest.get("MA20")
    
    # 简单规则生成预测（生产环境应使用LLM）
    # 这里使用技术指标来模拟预测
    trend_label = "neutral"
    volatility = 0.05  # 默认5%波动
    
    if rsi is not None:
        if rsi < 30:
            trend_label = "bullish"  # 超卖，看涨
            volatility = 0.08
        elif rsi > 70:
            trend_label = "bearish"  # 超买，看跌
            volatility = 0.08
        elif rsi < 40:
            trend_label = "neutral_bullish"
            volatility = 0.06
        elif rsi > 60:
            trend_label = "neutral_bearish"
            volatility = 0.06
    
    # 根据MACD调整预测
    if macd is not None and signal is not None:
        if macd > signal and macd > 0:
            trend_label = "bullish" if trend_label == "neutral" else trend_label
        elif macd < signal and macd < 0:
            trend_label = "bearish" if trend_label == "neutral" else trend_label
    
    # 根据趋势调整预测范围
    if trend_label == "bullish":
        pred_low = base_price * 0.98
        pred_high = base_price * (1 + volatility)
    elif trend_label == "bearish":
        pred_low = base_price * (1 - volatility)
        pred_high = base_price * 1.02
    else:
        pred_low = base_price * (1 - volatility/2)
        pred_high = base_price * (1 + volatility/2)
    
    # 根据趋势调整预测范围
    if trend_label == "bullish":
        pred_low = base_price * 0.98
        pred_high = base_price * (1 + volatility)
    elif trend_label == "bearish":
        pred_low = base_price * (1 - volatility)
        pred_high = base_price * 1.02
    else:
        pred_low = base_price * (1 - volatility/2)
        pred_high = base_price * (1 + volatility/2)
    
    predicted_range = f"{pred_low:.1f}-{pred_high:.1f}"
    
    # 生成预测文本
    rsi_str = f"{rsi:.1f}" if rsi is not None else "N/A"
    prediction_text = f"Based on RSI={rsi_str}, MACD trend, predicting {trend_label} movement"
    
    # 获取实际价格（用于回测）
    actual_prices = get_actual_prices_after_date(symbol, market, prediction_date, days=5)
    
    # 计算回测指标
    metrics = calculate_backtest_metrics(
        predicted_range=predicted_range,
        trend_label=trend_label,
        actual_prices=actual_prices,
        base_price=base_price
    )
    
    return {
        "symbol": symbol,
        "market": market,
        "prediction_date": prediction_date,
        "base_price": base_price,
        "predicted_range": predicted_range,
        "trend_label": trend_label,
        "prediction_text": prediction_text,
        "actual_prices": actual_prices,
        "metrics": metrics,
        "price_records": price_records,
    }


def save_backtest_to_db(
    backtest_result: Dict[str, Any],
    run_id: int,
    db_path: str = "data/stock_analysis.db"
) -> bool:
    """将回测结果保存到数据库"""
    conn = open_db(db_path)
    try:
        init_db(conn)
        conn.execute("BEGIN IMMEDIATE;")
        
        # 获取或创建symbol_id
        symbol = backtest_result["symbol"]
        market = backtest_result["market"]
        symbol_id = upsert_symbol(conn, symbol, market)
        
        # 保存预测结果
        prediction = {
            "predicted_range": backtest_result["predicted_range"],
            "trend_label": backtest_result["trend_label"],
            "prediction_text": backtest_result["prediction_text"],
            "model_name": "backtest_technical_rules",
        }
        
        insert_prediction(
            conn=conn,
            run_id=run_id,
            symbol_id=symbol_id,
            ref_date=backtest_result["prediction_date"],
            prediction=prediction
        )
        
        # 保存价格数据
        price_records = backtest_result.get("price_records", [])
        if price_records:
            insert_price_daily(conn, symbol_id, price_records)
        
        conn.execute("COMMIT;")
        return True
    except Exception as e:
        print(f"Error saving backtest result for {symbol}: {e}")
        conn.execute("ROLLBACK;")
        return False
    finally:
        conn.close()


def aggregate_backtest_results(all_results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """汇总所有回测结果，计算总体指标"""
    valid_results = [r for r in all_results if "metrics" in r and r["metrics"]["predicted_low"] is not None]
    
    if not valid_results:
        return {"error": "No valid results to aggregate"}
    
    total_predictions = len(valid_results)
    direction_correct = sum(1 for r in valid_results if r["metrics"]["direction_correct"])
    trend_correct = sum(1 for r in valid_results if r["metrics"]["trend_correct"])
    
    avg_range_hit_rate = sum(r["metrics"]["range_hit_rate"] for r in valid_results) / total_predictions
    avg_deviation = sum(r["metrics"]["avg_deviation_pct"] for r in valid_results) / total_predictions
    
    # 按股票汇总
    by_symbol = {}
    for result in valid_results:
        symbol = result["symbol"]
        if symbol not in by_symbol:
            by_symbol[symbol] = []
        by_symbol[symbol].append(result)
    
    symbol_stats = {}
    for symbol, results in by_symbol.items():
        n = len(results)
        symbol_stats[symbol] = {
            "total_predictions": n,
            "direction_accuracy": sum(1 for r in results if r["metrics"]["direction_correct"]) / n,
            "trend_accuracy": sum(1 for r in results if r["metrics"]["trend_correct"]) / n,
            "avg_range_hit_rate": sum(r["metrics"]["range_hit_rate"] for r in results) / n,
            "avg_deviation_pct": sum(r["metrics"]["avg_deviation_pct"] for r in results) / n,
        }
    
    return {
        "total_predictions": total_predictions,
        "direction_accuracy": direction_correct / total_predictions,
        "trend_accuracy": trend_correct / total_predictions,
        "avg_range_hit_rate": avg_range_hit_rate,
        "avg_deviation_pct": avg_deviation,
        "by_symbol": symbol_stats,
    }


def run_backtest(
    backtest_dates: List[str] = BACKTEST_DATES,
    stocks: List[Tuple[str, str]] = BACKTEST_STOCKS,
    db_path: str = "data/stock_analysis.db"
) -> Dict[str, Any]:
    """
    执行完整回测
    
    Returns:
        汇总的回测结果
    """
    print(f"[INFO] Starting backtest analysis...")
    print(f"[INFO] Backtest dates: {backtest_dates}")
    print(f"[INFO] Backtest stocks: {[s[0] for s in stocks]}")
    print()
    
    all_results = []
    
    # 为每个回测日期创建单独的run_id
    for bt_date in backtest_dates:
        print(f"\n{'='*60}")
        print(f"[DATE] Processing: {bt_date}")
        print(f"{'='*60}")
        
        # 创建run_id
        conn = open_db(db_path)
        init_db(conn)
        conn.execute("BEGIN IMMEDIATE;")
        run_id = create_run(
            conn, 
            run_at=datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ"),
            ref_date=bt_date
        )
        conn.execute("COMMIT;")
        conn.close()
        
        print(f"[OK] Created run_id: {run_id}")
        
        # 对每支股票进行预测
        for symbol, market in stocks:
            print(f"  [*] Analyzing {symbol} ({market})...", end=" ")
            
            try:
                result = simulate_prediction_for_date(symbol, market, bt_date, db_path)
                
                if "error" in result:
                    print(f"[ERROR] {result['error']}")
                    continue
                
                # 保存到数据库
                success = save_backtest_to_db(result, run_id, db_path)
                if success:
                    metrics = result.get("metrics", {})
                    direction = "[OK]" if metrics.get("direction_correct") else "[MISS]"
                    hit_rate = metrics.get("range_hit_rate", 0) * 100
                    print(f"{direction} Direction | Range Hit: {hit_rate:.1f}%")
                    all_results.append(result)
                else:
                    print("[ERROR] Failed to save")
                    
            except Exception as e:
                print(f"[ERROR] {str(e)}")
                continue
    
    print(f"\n{'='*60}")
    print("[SUMMARY] Aggregating backtest results...")
    print(f"{'='*60}\n")
    
    # 汇总结果
    aggregated = aggregate_backtest_results(all_results)
    
    if "error" not in aggregated:
        print(f"[METRICS] Total predictions: {aggregated['total_predictions']}")
        print(f"[METRICS] Direction accuracy: {aggregated['direction_accuracy']*100:.1f}%")
        print(f"[METRICS] Trend accuracy: {aggregated['trend_accuracy']*100:.1f}%")
        print(f"[METRICS] Average range hit rate: {aggregated['avg_range_hit_rate']*100:.1f}%")
        print(f"[METRICS] Average deviation: {aggregated['avg_deviation_pct']:.2f}%")
        print()
        print("[BY STOCK] Performance breakdown:")
        for symbol, stats in aggregated['by_symbol'].items():
            print(f"  {symbol:8} | Direction:{stats['direction_accuracy']*100:5.1f}% | "
                  f"Range:{stats['avg_range_hit_rate']*100:5.1f}% | "
                  f"Deviation:{stats['avg_deviation_pct']:5.2f}%")
    
    return aggregated


if __name__ == "__main__":
    # 执行回测
    results = run_backtest()
    
    # 保存汇总结果到JSON文件（可选）
    output_file = "data/backtest_summary.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    
    print(f"\n[DONE] Backtest complete! Summary saved to: {output_file}")
