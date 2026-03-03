import sys
sys.path.insert(0, r'c:\Users\zjenjyo\Documents\Deployments\quintesa')
from backend.backtesting import run_backtest, calculate_bt_vs_nifty, calculate_xirr, get_bt_runs, delete_bt_run
from strategies import set_active_strategy

STRATEGIES = ['momentum_rank', 'alpha_momentum', 'regime_momentum', 'concentrated_momentum', 'adaptive_momentum']
START, END = '2021-01-01', '2026-03-03'

# Delete old 2021-2026 runs first (keep 2-month runs)
for r in get_bt_runs():
    if r['start_date'] == START:
        delete_bt_run(r['id'])

results = {}
for sid in STRATEGIES:
    print(f"Running {sid}...")
    set_active_strategy(sid)
    try:
        run_id = run_backtest(START, END)
        res = calculate_bt_vs_nifty(run_id)
        xirr = calculate_xirr(run_id)
        results[sid] = {'run_id': run_id, 'res': res, 'xirr': xirr}
        print(f"  Done: BT={res['backtest']['returns_%']:+.2f}% XIRR={xirr.get('bt_xirr_%','?')}%")
    except Exception as e:
        print(f"  FAILED: {e}")

print(f"\n{'Strategy':<25} {'Invested':>10} {'BT%':>8} {'NIFTY%':>8} {'Alpha%':>8} {'XIRR BT':>9} {'XIRR N':>8} {'XIRR a':>8}")
print("-"*90)
for sid, d in results.items():
    r = d['res']; x = d['xirr']
    print(f"{sid:<25} {r['total_invested']:>10,.0f}"
          f" {r['backtest']['returns_%']:>+7.2f}%"
          f" {r['nifty']['returns_%']:>+7.2f}%"
          f" {r['outperformance_%']:>+7.2f}%"
          f" {x.get('bt_xirr_%',0):>+8.2f}%"
          f" {x.get('nifty_xirr_%',0):>+7.2f}%"
          f" {x.get('outperformance_%',0):>+7.2f}%")
