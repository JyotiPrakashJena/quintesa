#!/usr/bin/env python3
"""
Test Run All Strategies - 2 month backtest
"""
from strategies import list_strategies, set_active_strategy, get_active_strategy_id
from backend.backtesting import run_backtest, calculate_bt_vs_nifty

print("="*60)
print("TEST: Run All Strategies")
print("="*60)

# Short date range
start_date = '2025-12-01'
end_date = '2026-01-01'
print(f"\nDate Range: {start_date} to {end_date}")

strategies = list_strategies()
print(f"Strategies: {len(strategies)}\n")

original_strategy = get_active_strategy_id()
results = {}

for i, strategy in enumerate(strategies):
    print(f"[{i+1}/{len(strategies)}] Running {strategy['name']}...")
    
    try:
        set_active_strategy(strategy['module'])
        run_id = run_backtest(start_date, end_date)
        results[strategy['module']] = run_id
        print(f"  ✓ Run ID: {run_id}")
    except Exception as e:
        results[strategy['module']] = None
        print(f"  ✗ Failed: {e}")

set_active_strategy(original_strategy)

print("\n" + "="*60)
print("RESULTS")
print("="*60)

for strat_id, run_id in results.items():
    if run_id:
        try:
            comp = calculate_bt_vs_nifty(run_id)
            print(f"{strat_id:25} {comp['backtest']['returns_%']:>7.2f}%  ({comp['outperformance_%']:+.2f}% vs NIFTY)")
        except:
            print(f"{strat_id:25} ERROR")
    else:
        print(f"{strat_id:25} FAILED")

success_count = sum(1 for v in results.values() if v is not None)
print(f"\n✓ Completed {success_count}/{len(strategies)} strategies")
