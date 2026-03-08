"""
Quintesa - Sector Rotation Trading System
Main Streamlit Application
"""
import streamlit as st
import sys
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.database import init_db, get_connection
from backend.data_layer import load_universe, get_universe_stats, remove_invalid_stocks, download_price_data, save_prices_to_db
from backend.strategy import get_active_candidates, get_sector_performance
from backend.portfolio import get_holdings_with_live_prices, get_portfolio_summary
from backend.benchmark import calculate_portfolio_vs_nifty
from backend.rotation_engine import execute_rotation, apply_trade_instructions
from strategies import list_strategies, get_active_strategy_id, set_active_strategy
from backend.backtesting import (
    run_backtest, get_bt_runs, get_bt_summary,
    get_bt_snapshots, get_bt_portfolio_state,
    delete_bt_run, calculate_bt_vs_nifty, calculate_xirr
)
from backend.scheduler import (
    start_scheduler, get_next_run_time, 
    set_automation_enabled, is_automation_enabled, 
    get_last_execution, get_execution_history
)
from logger import get_logger
from datetime import date
import pandas as pd
import plotly.express as px
from frontend.styling import CUSTOM_CSS
from config import LOG_FILE

logger = get_logger(__name__)

# Page config
st.set_page_config(
    page_title="Quintesa - Sector Rotation",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Apply custom CSS
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Initialize database
init_db()

# Start scheduler
if 'scheduler_started' not in st.session_state:
    start_scheduler()
    st.session_state['scheduler_started'] = True

# Title with gradient
st.markdown("""
    <h1 style='text-align: center; font-size: 3.5rem; margin-bottom: 0;'>
        📈 Quintesa
    </h1>
    <p style='text-align: center; font-size: 1.2rem; color: #667eea; font-weight: 600; margin-top: 0;'>
        Sector Rotation Trading System
    </p>
""", unsafe_allow_html=True)
st.markdown("---")

# Sidebar
with st.sidebar:
    st.header("⚙️ Controls")
    
    # Automation controls
    st.subheader("🤖 Automation")
    
    automation_enabled = is_automation_enabled()
    
    col1, col2 = st.columns(2)
    with col1:
        if st.button("✅ Enable", disabled=automation_enabled):
            set_automation_enabled(True)
            st.success("Automation enabled")
            st.rerun()
    
    with col2:
        if st.button("⛔ Disable", disabled=not automation_enabled):
            set_automation_enabled(False)
            st.warning("Automation disabled")
            st.rerun()
    
    status_text = "🟢 ENABLED" if automation_enabled else "🔴 DISABLED"
    st.info(f"Status: {status_text}")
    
    next_run = get_next_run_time()
    if next_run:
        st.caption(f"Next run: {next_run.strftime('%Y-%m-%d %H:%M')}")
    
    st.markdown("---")
    st.subheader("Data Management")
    
    if st.button("🔄 Load NIFTY500 Universe"):
        with st.spinner("Loading universe..."):
            success = load_universe()
            if success:
                st.success("Universe loaded successfully!")
            else:
                st.error("Failed to load universe")
    
    if st.button("📊 Update Price Data"):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT symbol FROM universe")
        symbols = [row[0] for row in cursor.fetchall()]
        conn.close()
        
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        success_count = 0
        for i, symbol in enumerate(symbols):
            status_text.text(f"Downloading {symbol}... ({i+1}/{len(symbols)})")
            df = download_price_data(symbol, None)
            
            if df is not None:
                save_prices_to_db(df)
                success_count += 1
            
            progress_bar.progress((i + 1) / len(symbols))
        
        status_text.empty()
        progress_bar.empty()
        st.success(f"Updated prices for {success_count}/{len(symbols)} stocks")
    
    if st.button("✅ Validate & Clean Data"):
        with st.spinner("Validating data..."):
            removed = remove_invalid_stocks()
            if removed:
                st.warning(f"Removed {len(removed)} stocks with insufficient data")
            else:
                st.success("All stocks have valid data")
    
    st.markdown("---")
    
    # Reset button with confirmation
    st.warning("⚠️ Danger Zone")
    if st.button("🗑️ Reset All Data", type="secondary"):
        if 'confirm_reset' not in st.session_state:
            st.session_state['confirm_reset'] = True
            st.error("⚠️ Click again to confirm. This will delete ALL data!")
        else:
            with st.spinner("Resetting all data..."):
                deleted_counts = {}
                
                # Main database
                conn = get_connection()
                cursor = conn.cursor()
                tables = ['universe', 'prices', 'portfolio', 'trades', 'red_list', 'amber_list']
                for table in tables:
                    try:
                        cursor.execute(f"SELECT COUNT(*) FROM {table}")
                        count = cursor.fetchone()[0]
                        cursor.execute(f"DELETE FROM {table}")
                        deleted_counts[table] = count
                    except Exception as e:
                        deleted_counts[table] = f"Error: {e}"
                conn.commit()
                conn.close()
                
                # Backtest database
                from backend.backtesting import get_bt_connection
                bt_conn = get_bt_connection()
                bt_cursor = bt_conn.cursor()
                bt_tables = ['bt_runs', 'bt_monthly_snapshots', 'bt_portfolio_state']
                for table in bt_tables:
                    try:
                        bt_cursor.execute(f"SELECT COUNT(*) FROM {table}")
                        count = bt_cursor.fetchone()[0]
                        bt_cursor.execute(f"DELETE FROM {table}")
                        deleted_counts[table] = count
                    except Exception as e:
                        deleted_counts[table] = f"Error: {e}"
                bt_conn.commit()
                bt_conn.close()
                
                del st.session_state['confirm_reset']
                st.success("✅ Reset complete!")
                
                # Show what was deleted
                for table, count in deleted_counts.items():
                    if isinstance(count, int):
                        st.write(f"  {table}: {count} records deleted")
                    else:
                        st.write(f"  {table}: {count}")
                
                st.rerun()
    
    st.markdown("---")
    st.subheader("Strategy & Rotation")
    
    if st.button("🎯 Calculate Top Candidates"):
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        def progress_update(current, total, symbol):
            status_text.text(f"Analyzing {symbol}... ({current}/{total})")
            progress_bar.progress(current / total)
        
        candidates = get_active_candidates(progress_callback=progress_update)
        
        status_text.empty()
        progress_bar.empty()
        
        if not candidates.empty:
            st.session_state['candidates'] = candidates
            st.success(f"Found {len(candidates)} top candidates")
        else:
            st.error("No candidates found")
    
    if st.button("▶️ Run Monthly Rotation"):
        with st.spinner("Executing rotation..."):
            instructions = execute_rotation()
            if instructions:
                st.session_state['instructions'] = instructions
                st.success("Rotation complete! Review instructions below.")
            else:
                st.error("Rotation failed")
    
    if st.button("✅ Apply Trade Instructions"):
        if 'instructions' in st.session_state:
            with st.spinner("Applying trades..."):
                apply_trade_instructions(st.session_state['instructions'], paper_mode=True)
                st.success("Trades applied in paper mode!")
                del st.session_state['instructions']
        else:
            st.warning("No instructions to apply. Run rotation first.")

# Main content - Tabs
tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8 = st.tabs([
    "📊 Dashboard", 
    "🎯 Top Candidates", 
    "💼 Portfolio", 
    "📈 Sector Performance",
    "🔄 Trade Instructions",
    "📜 Execution Log",
    "🧪 Backtesting",
    "🧠 Strategies"
])

# Tab 1: Dashboard
with tab1:
    st.header("📊 Portfolio Dashboard")
    
    # Universe stats
    stats = get_universe_stats()
    portfolio_summary = get_portfolio_summary()
    
    # Top metrics row with color coding
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            "💰 Total Invested",
            f"₹{portfolio_summary['total_invested']:,.0f}",
            help="Total capital deployed in active positions"
        )
    
    with col2:
        st.metric(
            "📈 Current Value",
            f"₹{portfolio_summary['current_value']:,.0f}",
            help="Live portfolio value from Yahoo Finance"
        )
    
    with col3:
        pnl = portfolio_summary['total_pnl']
        pnl_pct = portfolio_summary['total_pnl_%']
        
        # Custom HTML for colored P&L metric
        pnl_color = "#10b981" if pnl >= 0 else "#ef4444"
        pnl_sign = "+" if pnl >= 0 else ""
        st.markdown(f"""
            <div style='padding: 1rem; background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1)); 
                        border-radius: 10px; border-left: 4px solid {pnl_color};'>
                <p style='color: #718096; font-size: 0.875rem; margin: 0;'>💵 Total P&L</p>
                <p style='color: {pnl_color}; font-size: 2rem; font-weight: 700; margin: 0.5rem 0;'>₹{pnl:,.0f}</p>
                <p style='color: {pnl_color}; font-size: 1rem; font-weight: 600; margin: 0;'>{pnl_sign}{pnl_pct:.2f}%</p>
            </div>
        """, unsafe_allow_html=True)
    
    with col4:
        st.metric(
            "🎯 Active Stocks",
            portfolio_summary['active_count'],
            help="Number of stocks currently held"
        )
    
    st.markdown("---")
    
    # Performance summary
    if portfolio_summary['total_invested'] > 0:
        st.markdown(f"""
            <div style='display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem;'>
                <div style='padding: 1rem; background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1)); 
                            border-radius: 10px; border-left: 4px solid {"#10b981" if pnl_pct >= 0 else "#ef4444"}; height: 60px; display: flex; align-items: center;'>
                    <p style='color: {"#10b981" if pnl_pct >= 0 else "#ef4444"}; font-size: 1rem; font-weight: 600; margin: 0; white-space: nowrap;'>
                        {"🚀" if pnl_pct >= 10 else ("✅" if pnl_pct >= 5 else ("📊" if pnl_pct >= 0 else "⚠️"))} 
                        {"Excellent" if pnl_pct >= 10 else ("Good" if pnl_pct >= 5 else ("Positive" if pnl_pct >= 0 else "Negative"))}: {pnl_pct:+.2f}%
                    </p>
                </div>
                <div style='padding: 1rem; background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1)); 
                            border-radius: 10px; border-left: 4px solid #667eea; height: 60px; display: flex; align-items: center;'>
                    <p style='color: #667eea; font-size: 1rem; font-weight: 600; margin: 0; white-space: nowrap;'>💼 Avg per Stock: ₹{portfolio_summary['total_invested'] / portfolio_summary['active_count'] if portfolio_summary['active_count'] > 0 else 0:,.0f}</p>
                </div>
                <div style='padding: 1rem; background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1)); 
                            border-radius: 10px; border-left: 4px solid #667eea; height: 60px; display: flex; align-items: center;'>
                    <p style='color: #667eea; font-size: 1rem; font-weight: 600; margin: 0; white-space: nowrap;'>📊 Universe: {stats['total']} stocks | {len(stats['sectors'])} sectors</p>
                </div>
            </div>
        """, unsafe_allow_html=True)
    
    
    # NIFTY50 vs Quintesa Comparison
    st.header("📊 Nifty50 vs Quintesa")
    
    if portfolio_summary['total_invested'] > 0:
        comparison = calculate_portfolio_vs_nifty()
        
        if comparison:
            col1, col2, col3 = st.columns(3)
            
            with col1:
                nifty_color = "#10b981" if comparison['nifty']['pnl'] >= 0 else "#ef4444"
                st.markdown(f"""
                    <div style='padding: 1.5rem; background: linear-gradient(135deg, rgba(239, 68, 68, 0.1), rgba(220, 38, 38, 0.1)); 
                                border-radius: 10px; border-left: 4px solid {nifty_color};'>
                        <p style='color: #718096; font-size: 0.875rem; margin: 0;'>📉 NIFTY50</p>
                        <p style='color: {nifty_color}; font-size: 2rem; font-weight: 700; margin: 0.5rem 0;'>₹{comparison['nifty']['pnl']:+,.0f}</p>
                        <p style='color: #718096; font-size: 0.875rem; margin: 0;'>{comparison['nifty']['returns_%']:+.2f}%</p>
                    </div>
                """, unsafe_allow_html=True)
            
            with col2:
                quintesa_color = "#10b981" if comparison['quintesa']['pnl'] >= 0 else "#ef4444"
                st.markdown(f"""
                    <div style='padding: 1.5rem; background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1)); 
                                border-radius: 10px; border-left: 4px solid {quintesa_color};'>
                        <p style='color: #718096; font-size: 0.875rem; margin: 0;'>🚀 Quintesa</p>
                        <p style='color: {quintesa_color}; font-size: 2rem; font-weight: 700; margin: 0.5rem 0;'>₹{comparison['quintesa']['pnl']:+,.0f}</p>
                        <p style='color: #718096; font-size: 0.875rem; margin: 0;'>{comparison['quintesa']['returns_%']:+.2f}%</p>
                    </div>
                """, unsafe_allow_html=True)
            
            with col3:
                diff_pnl = comparison['quintesa']['pnl'] - comparison['nifty']['pnl']
                diff_color = "#10b981" if diff_pnl >= 0 else "#ef4444"
                diff_icon = "📈" if diff_pnl >= 0 else "📉"
                st.markdown(f"""
                    <div style='padding: 1.5rem; background: linear-gradient(135deg, rgba(16, 185, 129, 0.1), rgba(5, 150, 105, 0.1)); 
                                border-radius: 10px; border-left: 4px solid {diff_color};'>
                        <p style='color: #718096; font-size: 0.875rem; margin: 0;'>{diff_icon} Difference</p>
                        <p style='color: {diff_color}; font-size: 2rem; font-weight: 700; margin: 0.5rem 0;'>₹{diff_pnl:+,.0f}</p>
                        <p style='color: #718096; font-size: 0.875rem; margin: 0;'>{comparison['outperformance_%']:+.2f}%</p>
                    </div>
                """, unsafe_allow_html=True)
        else:
            st.warning("Unable to fetch NIFTY50 data for comparison")
    else:
        st.info("💭 Start investing to see benchmark comparison")
    
    st.markdown("---")

    # Charts section
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("📊 Sector Distribution")
        if stats['sectors']:
            sector_df = pd.DataFrame(list(stats['sectors'].items()), columns=['Sector', 'Count'])
            fig = px.bar(sector_df, x='Sector', y='Count', 
                        color='Count',
                        color_continuous_scale='Blues',
                        title='Stocks per Sector')
            fig.update_layout(showlegend=False, height=400)
            st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        st.subheader("💼 Portfolio Status")
        status_data = pd.DataFrame({
            'Status': ['Active', 'Red', 'Amber'],
            'Count': [
                portfolio_summary['active_count'],
                portfolio_summary['red_count'],
                portfolio_summary['amber_count']
            ]
        })
        fig = px.pie(status_data, values='Count', names='Status',
                    color='Status',
                    color_discrete_map={'Active': '#00CC96', 'Red': '#EF553B', 'Amber': '#FFA15A'},
                    title='Holdings by Status')
        fig.update_layout(height=400)
        st.plotly_chart(fig, use_container_width=True)
    
    st.markdown("---")
    
    # Expandable sector details
    with st.expander("🔍 View Stocks by Sector", expanded=False):
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT sector, GROUP_CONCAT(symbol, ', ') FROM universe GROUP BY sector ORDER BY sector")
        sector_stocks = cursor.fetchall()
        conn.close()
        
        for sector, stocks in sector_stocks:
            st.markdown(f"**{sector}:** {stocks}")

# Tab 2: Top Candidates
with tab2:
    st.header("🎯 Top Momentum Stocks")
    st.caption("Best performing stock from each sector based on Quality Score")
    
    if 'candidates' in st.session_state:
        candidates = st.session_state['candidates']
        
        # Summary metrics with enhanced styling
        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown(f"""
                <div style='padding: 1rem; background: linear-gradient(135deg, #10b981, #059669); 
                            border-radius: 10px; text-align: center;'>
                    <p style='color: white; font-size: 0.875rem; margin: 0;'>🏆 Total Candidates</p>
                    <p style='color: white; font-size: 2.5rem; font-weight: 700; margin: 0.5rem 0;'>{len(candidates)}</p>
                </div>
            """, unsafe_allow_html=True)
        with col2:
            avg_score = candidates['quality_score'].mean()
            st.markdown(f"""
                <div style='padding: 1rem; background: linear-gradient(135deg, #667eea, #764ba2); 
                            border-radius: 10px; text-align: center;'>
                    <p style='color: white; font-size: 0.875rem; margin: 0;'>⭐ Avg Quality Score</p>
                    <p style='color: white; font-size: 2.5rem; font-weight: 700; margin: 0.5rem 0;'>{avg_score:.2f}</p>
                </div>
            """, unsafe_allow_html=True)
        with col3:
            avg_return = candidates['return_12m_%'].mean()
            return_color = "#10b981" if avg_return >= 0 else "#ef4444"
            st.markdown(f"""
                <div style='padding: 1rem; background: linear-gradient(135deg, {return_color}, {return_color}dd); 
                            border-radius: 10px; text-align: center;'>
                    <p style='color: white; font-size: 0.875rem; margin: 0;'>📈 Avg 12M Return</p>
                    <p style='color: white; font-size: 2.5rem; font-weight: 700; margin: 0.5rem 0;'>{avg_return:.2f}%</p>
                </div>
            """, unsafe_allow_html=True)
        
        st.markdown("---")
        
        # Styled dataframe
        st.dataframe(
            candidates.sort_values('quality_score', ascending=False),
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("👈 Click 'Calculate Top Candidates' in sidebar to see results")

# Tab 3: Portfolio
with tab3:
    st.header("💼 Live Portfolio Tracker")
    st.caption("Real-time P&L tracking with live prices from Yahoo Finance")
    
    status_filter = st.selectbox("🔍 Filter by Status", ["All", "Active", "Red", "Amber"])
    
    holdings = get_holdings_with_live_prices(None if status_filter == "All" else status_filter)
    
    if not holdings.empty:
        # Portfolio summary
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            total_invested = holdings['invested_amount'].sum()
            st.markdown(f"""
                <div style='padding: 1rem; background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1)); 
                            border-radius: 10px; border-left: 4px solid #667eea;'>
                    <p style='color: #718096; font-size: 0.875rem; margin: 0;'>💰 Total Invested</p>
                    <p style='color: #667eea; font-size: 1.5rem; font-weight: 700; margin: 0.5rem 0;'>₹{total_invested:,.0f}</p>
                </div>
            """, unsafe_allow_html=True)
        with col2:
            total_value = holdings['current_value'].sum()
            st.markdown(f"""
                <div style='padding: 1rem; background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1)); 
                            border-radius: 10px; border-left: 4px solid #667eea;'>
                    <p style='color: #718096; font-size: 0.875rem; margin: 0;'>💵 Current Value</p>
                    <p style='color: #667eea; font-size: 1.5rem; font-weight: 700; margin: 0.5rem 0;'>₹{total_value:,.0f}</p>
                </div>
            """, unsafe_allow_html=True)
        with col3:
            total_pnl = holdings['pnl'].sum()
            pnl_color = "#10b981" if total_pnl >= 0 else "#ef4444"
            st.markdown(f"""
                <div style='padding: 1rem; background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1)); 
                            border-radius: 10px; border-left: 4px solid {pnl_color};'>
                    <p style='color: #718096; font-size: 0.875rem; margin: 0;'>📈 Total P&L</p>
                    <p style='color: {pnl_color}; font-size: 1.5rem; font-weight: 700; margin: 0.5rem 0;'>₹{total_pnl:,.0f}</p>
                </div>
            """, unsafe_allow_html=True)
        with col4:
            st.markdown(f"""
                <div style='padding: 1rem; background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1)); 
                            border-radius: 10px; border-left: 4px solid #667eea;'>
                    <p style='color: #718096; font-size: 0.875rem; margin: 0;'>📊 Holdings</p>
                    <p style='color: #667eea; font-size: 1.5rem; font-weight: 700; margin: 0.5rem 0;'>{len(holdings)}</p>
                </div>
            """, unsafe_allow_html=True)
        
        st.markdown("---")
        
        # Styled dataframe with color coding
        display_cols = ['symbol', 'sector', 'status', 'quantity', 'avg_price', 'invested_amount', 
                       'current_price', 'current_value', 'pnl', 'pnl_%', 'entry_date']
        
        styled_df = holdings[display_cols].style.applymap(
            lambda x: 'background-color: #d4edda' if isinstance(x, (int, float)) and x > 0 else 
                     ('background-color: #f8d7da' if isinstance(x, (int, float)) and x < 0 else ''),
            subset=['pnl', 'pnl_%']
        )
        
        st.dataframe(styled_df, use_container_width=True, hide_index=True)
    else:
        st.info("💭 No holdings found. Run rotation to start investing!")

# Tab 4: Sector Performance
with tab4:
    st.header("📈 Sector Performance Matrix")
    st.caption("Analyze which sectors are leading the market")
    
    if st.button("🔄 Refresh Sector Stats", use_container_width=True):
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        def progress_update(current, total, symbol):
            status_text.text(f"Analyzing {symbol}... ({current}/{total})")
            progress_bar.progress(current / total)
        
        sector_perf = get_sector_performance(progress_callback=progress_update)
        
        status_text.empty()
        progress_bar.empty()
        
        st.session_state['sector_perf'] = sector_perf
    
    if 'sector_perf' in st.session_state:
        sector_perf = st.session_state['sector_perf']
        
        # Top 3 sectors with podium styling
        col1, col2, col3 = st.columns(3)
        top_sectors = sector_perf.head(3)
        
        with col1:
            if len(top_sectors) > 0:
                st.markdown(f"""
                    <div style='padding: 1.5rem; background: linear-gradient(135deg, #fbbf24, #f59e0b); 
                                border-radius: 10px; text-align: center; box-shadow: 0 4px 15px rgba(251, 191, 36, 0.4);'>
                        <p style='color: white; font-size: 3rem; margin: 0;'>🥇</p>
                        <p style='color: white; font-size: 1.2rem; font-weight: 700; margin: 0.5rem 0;'>{top_sectors.iloc[0]['sector']}</p>
                        <p style='color: white; font-size: 1.5rem; font-weight: 600; margin: 0;'>{top_sectors.iloc[0]['avg_score']:.2f}</p>
                    </div>
                """, unsafe_allow_html=True)
        with col2:
            if len(top_sectors) > 1:
                st.markdown(f"""
                    <div style='padding: 1.5rem; background: linear-gradient(135deg, #94a3b8, #64748b); 
                                border-radius: 10px; text-align: center; box-shadow: 0 4px 15px rgba(148, 163, 184, 0.4);'>
                        <p style='color: white; font-size: 3rem; margin: 0;'>🥈</p>
                        <p style='color: white; font-size: 1.2rem; font-weight: 700; margin: 0.5rem 0;'>{top_sectors.iloc[1]['sector']}</p>
                        <p style='color: white; font-size: 1.5rem; font-weight: 600; margin: 0;'>{top_sectors.iloc[1]['avg_score']:.2f}</p>
                    </div>
                """, unsafe_allow_html=True)
        with col3:
            if len(top_sectors) > 2:
                st.markdown(f"""
                    <div style='padding: 1.5rem; background: linear-gradient(135deg, #fb923c, #f97316); 
                                border-radius: 10px; text-align: center; box-shadow: 0 4px 15px rgba(251, 146, 60, 0.4);'>
                        <p style='color: white; font-size: 3rem; margin: 0;'>🥉</p>
                        <p style='color: white; font-size: 1.2rem; font-weight: 700; margin: 0.5rem 0;'>{top_sectors.iloc[2]['sector']}</p>
                        <p style='color: white; font-size: 1.5rem; font-weight: 600; margin: 0;'>{top_sectors.iloc[2]['avg_score']:.2f}</p>
                    </div>
                """, unsafe_allow_html=True)
        
        st.markdown("---")
        
        # Styled dataframe
        st.dataframe(
            sector_perf,
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("👆 Click 'Refresh Sector Stats' to see performance analysis")

# Tab 5: Trade Instructions
with tab5:
    st.header("🔄 Trade Instructions")
    st.caption("Review and execute monthly rotation trades")
    
    if 'instructions' in st.session_state:
        instructions = st.session_state['instructions']
        
        # Summary cards
        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown(f"""
                <div style='padding: 1rem; background: linear-gradient(135deg, #10b981, #059669); 
                            border-radius: 10px; text-align: center;'>
                    <p style='color: white; font-size: 1rem; margin: 0;'>📥 BUY Orders</p>
                    <p style='color: white; font-size: 2rem; font-weight: 700; margin: 0.5rem 0;'>{len(instructions['buy'])}</p>
                </div>
            """, unsafe_allow_html=True)
        with col2:
            st.markdown(f"""
                <div style='padding: 1rem; background: linear-gradient(135deg, #ef4444, #dc2626); 
                            border-radius: 10px; text-align: center;'>
                    <p style='color: white; font-size: 1rem; margin: 0;'>📤 SELL Orders</p>
                    <p style='color: white; font-size: 2rem; font-weight: 700; margin: 0.5rem 0;'>{len(instructions['sell'])}</p>
                </div>
            """, unsafe_allow_html=True)
        with col3:
            st.markdown(f"""
                <div style='padding: 1rem; background: linear-gradient(135deg, #667eea, #764ba2); 
                            border-radius: 10px; text-align: center;'>
                    <p style='color: white; font-size: 1rem; margin: 0;'>⏸️ HOLD Positions</p>
                    <p style='color: white; font-size: 2rem; font-weight: 700; margin: 0.5rem 0;'>{len(instructions['hold'])}</p>
                </div>
            """, unsafe_allow_html=True)
        
        st.markdown("---")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.subheader("📥 BUY")
            if instructions['buy']:
                for item in instructions['buy']:
                    st.success(f"**{item['symbol']}** ({item['sector']})\n"
                              f"Price: ₹{item.get('price', 0):.2f} | Qty: {item.get('quantity', 0)} | Amount: ₹{item.get('amount', 0):.2f}\n"
                              f"{item['reason']}")
            else:
                st.info("No buys")
        
        with col2:
            st.subheader("📤 SELL")
            if instructions['sell']:
                for item in instructions['sell']:
                    st.error(f"**{item['symbol']}**\n{item['reason']}")
            else:
                st.info("No sells")
        
        with col3:
            st.subheader("⏸️ HOLD")
            if instructions['hold']:
                for symbol in instructions['hold']:
                    st.info(f"**{symbol}**")
            else:
                st.info("No holds")
        
        st.markdown("---")
        st.subheader("📊 Status Changes")
        if instructions['status_changes']:
            for change in instructions['status_changes']:
                st.warning(f"{change['symbol']}: {change['from']} → {change['to']}")
        else:
            st.info("No status changes")
        
        st.markdown("---")
        st.warning("⚠️ Review carefully, then click 'Apply Trade Instructions' in sidebar")
    else:
        st.info("👈 Run 'Monthly Rotation' in sidebar to generate instructions")

# Tab 6: Execution Log
with tab6:
    st.header("📜 Execution History")
    st.caption("Track all automated and manual rotation executions")
    
    if st.button("📄 View Recent Logs"):
        try:
            with open(LOG_FILE, 'r', encoding='utf-8') as f:
                logs = f.readlines()[-100:]
            st.text_area("Recent Logs", ''.join(logs), height=300)
        except:
            st.warning("No logs available")
    
    last_exec = get_last_execution()
    
    if last_exec:
        st.subheader("⏱️ Last Execution")
        status_color = "#10b981" if last_exec['status'] == 'SUCCESS' else "#ef4444"
        status_icon = "✅" if last_exec['status'] == 'SUCCESS' else "❌"
        st.markdown(f"""
            <div style='padding: 1.5rem; background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1)); 
                        border-radius: 10px; border-left: 4px solid {status_color};'>
                <div style='display: flex; justify-content: space-between; align-items: center;'>
                    <div>
                        <p style='color: #718096; font-size: 0.875rem; margin: 0;'>📅 Date</p>
                        <p style='color: #2d3748; font-size: 1.5rem; font-weight: 700; margin: 0.25rem 0;'>{last_exec['run_date']}</p>
                    </div>
                    <div style='text-align: center;'>
                        <p style='color: #718096; font-size: 0.875rem; margin: 0;'>📊 Status</p>
                        <p style='color: {status_color}; font-size: 1.5rem; font-weight: 700; margin: 0.25rem 0;'>{status_icon} {last_exec['status']}</p>
                    </div>
                    <div style='text-align: right;'>
                        <p style='color: #718096; font-size: 0.875rem; margin: 0;'>⏰ Time</p>
                        <p style='color: #2d3748; font-size: 1.5rem; font-weight: 700; margin: 0.25rem 0;'>{last_exec['timestamp']}</p>
                    </div>
                </div>
                <p style='color: {status_color}; font-size: 1rem; font-weight: 600; margin: 1rem 0 0 0;'>{status_icon} {last_exec['message']}</p>
            </div>
        """, unsafe_allow_html=True)
    
    st.markdown("---")
    st.subheader("📊 Recent Executions")
    history = get_execution_history(20)
    if history:
        df = pd.DataFrame(history)
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("💭 No execution history yet. Run your first rotation!")

# Tab 7: Backtesting
with tab7:
    st.header("🧪 Strategy Backtesting")
    st.caption("Simulate the sector rotation strategy on historical data")

    col_l, col_r = st.columns([2, 1])
    with col_l:
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            bt_start = st.date_input("📅 Start Date", value=date(2020, 1, 1), key="bt_start")
        with col_d2:
            bt_end = st.date_input("📅 End Date", value=date.today(), max_value=date.today(), key="bt_end")
    with col_r:
        st.markdown("<br>", unsafe_allow_html=True)
        col_r1, col_r2 = st.columns(2)
        with col_r1:
            run_bt = st.button("▶️ Run Current", use_container_width=True, type="primary")
        with col_r2:
            run_all_bt = st.button("🚀 Run All", use_container_width=True)

    if run_bt or run_all_bt:
        if bt_start >= bt_end:
            st.error("Start date must be before end date.")
        elif bt_end > date.today():
            st.error("End date cannot be in the future — no price data available.")
        elif bt_start > date.today():
            st.error("Start date cannot be in the future.")
        else:
            if run_all_bt:
                # Run all strategies
                from strategies import list_strategies, set_active_strategy, get_active_strategy_id
                from backend.backtesting import run_backtest, calculate_bt_vs_nifty
                
                strategies = list_strategies()
                st.markdown(f"**🚀 Running {len(strategies)} strategies...**")
                
                # Progress bar 1: Overall strategy progress
                strategy_progress = st.progress(0)
                strategy_status = st.empty()
                
                # Progress bar 2: Data fetch
                st.markdown("**📥 Downloading historical data**")
                fetch_bar = st.progress(0)
                fetch_status = st.empty()
                
                # Progress bar 3: Simulation
                st.markdown("**⚙️ Running simulation**")
                sim_bar = st.progress(0)
                sim_status = st.empty()
                
                def bt_fetch(current, total, label):
                    fetch_status.text(label)
                    fetch_bar.progress(min(current / total, 1.0))
                
                def bt_simulate(current, total, label):
                    sim_status.text(label)
                    sim_bar.progress(min(current / total, 1.0))
                
                original_strategy = get_active_strategy_id()
                results = {}
                
                for i, strategy in enumerate(strategies):
                    strategy_status.text(f"Strategy {i+1}/{len(strategies)}: {strategy['name']}")
                    strategy_progress.progress((i+1) / len(strategies))
                    
                    try:
                        set_active_strategy(strategy['module'])
                        run_id = run_backtest(
                            bt_start.strftime('%Y-%m-%d'),
                            bt_end.strftime('%Y-%m-%d'),
                            fetch_callback=bt_fetch,
                            simulate_callback=bt_simulate
                        )
                        results[strategy['module']] = run_id
                    except Exception as e:
                        results[strategy['module']] = None
                
                set_active_strategy(original_strategy)
                strategy_progress.empty()
                strategy_status.empty()
                fetch_bar.empty()
                fetch_status.empty()
                sim_bar.empty()
                sim_status.empty()
                
                success_count = sum(1 for v in results.values() if v is not None)
                st.success(f"✅ Completed {success_count}/{len(strategies)} strategies!")
                
                # Show results
                comparison_data = []
                for strat_id, run_id in results.items():
                    if run_id:
                        try:
                            comp = calculate_bt_vs_nifty(run_id)
                            comparison_data.append({
                                'Strategy': strat_id,
                                'Returns': f"{comp['backtest']['returns_%']:.2f}%",
                                'vs NIFTY': f"{comp['outperformance_%']:+.2f}%"
                            })
                        except:
                            pass
                
                if comparison_data:
                    st.dataframe(pd.DataFrame(comparison_data), use_container_width=True)
                st.rerun()
            else:
                # Run single strategy
                st.markdown("**📥 Step 1: Downloading historical data**")
                fetch_bar = st.progress(0)
                fetch_status = st.empty()
                st.markdown("**⚙️ Step 2: Running simulation**")
                sim_bar = st.progress(0)
                sim_status = st.empty()

                def bt_fetch(current, total, label):
                    fetch_status.text(label)
                    fetch_bar.progress(min(current / total, 1.0))

                def bt_simulate(current, total, label):
                    sim_status.text(label)
                    sim_bar.progress(min(current / total, 1.0))

                try:
                    run_id = run_backtest(
                        bt_start.strftime('%Y-%m-%d'),
                        bt_end.strftime('%Y-%m-%d'),
                        fetch_callback=bt_fetch,
                        simulate_callback=bt_simulate
                    )
                    fetch_bar.empty(); fetch_status.empty()
                    sim_bar.empty(); sim_status.empty()
                    st.success(f"Backtest complete! Run ID: {run_id}")
                    st.session_state['bt_selected_run'] = run_id
                    st.session_state.pop('bt_start', None)
                    st.session_state.pop('bt_end', None)
                    st.rerun()
                except Exception as e:
                    fetch_bar.empty(); fetch_status.empty()
                    sim_bar.empty(); sim_status.empty()
                    st.error(f"Backtest failed: {e}")

    st.markdown("---")

    # Past runs selector
    bt_runs = get_bt_runs()
    if not bt_runs:
        st.info("No backtest runs yet. Configure dates above and click Run Backtest.")
    else:
        run_options = {f"{r['strategy_id']} | {r['start_date']} → {r['end_date']} | {r['created_at'][:16]}": r['id'] for r in bt_runs}
        default_run = st.session_state.get('bt_selected_run', bt_runs[0]['id'])
        default_label = next((k for k, v in run_options.items() if v == default_run), list(run_options.keys())[0])
        default_index = list(run_options.keys()).index(default_label) if default_label in run_options else 0

        col_sel, col_del = st.columns([4, 1])
        with col_sel:
            selected_label = st.selectbox("📂 Select Backtest Run", list(run_options.keys()),
                                          index=default_index)
        with col_del:
            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("🗑️ Delete Run", use_container_width=True):
                delete_bt_run(run_options[selected_label])
                st.success("Run deleted.")
                st.rerun()

        sel_run_id = run_options[selected_label]
        summary = get_bt_summary(sel_run_id)

        if not summary:
            st.warning("⚠️ This backtest run has no trades. For `alpha_momentum`, this usually means NIFTY was in a bear market (below 200-DMA) for the entire period — the regime filter blocked all buys. Try a different date range or switch to **Momentum Rank** strategy which has no regime filter.")
        else:
            st.subheader("📊 Summary")
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                st.metric("💰 Total Invested", f"₹{summary['total_invested']:,.0f}")
            with c2:
                pnl = summary['total_realised_pnl']
                pnl_color = "#10b981" if pnl >= 0 else "#ef4444"
                st.markdown(f"""
                    <div style='padding:0.75rem; background:rgba(102,126,234,0.08); border-radius:8px; border-left:4px solid {pnl_color};'>
                        <p style='color:#718096;font-size:0.8rem;margin:0;'>📈 Realised P&L</p>
                        <p style='color:{pnl_color};font-size:1.5rem;font-weight:700;margin:0;'>₹{pnl:+,.0f}</p>
                    </div>
                """, unsafe_allow_html=True)
            with c3:
                st.metric("🏆 Win Rate", f"{summary['win_rate_%']}%",
                          help=f"{summary['winning_trades']}/{summary['winning_trades'] + summary['losing_trades']} stocks sold at a profit")
            with c4:
                st.metric("📅 Months Simulated", summary['months_simulated'])

            st.markdown("---")

            # Overall trade activity
            st.subheader("📋 Overall Trade Activity")
            all_snaps = get_bt_snapshots(sel_run_id)
            if not all_snaps.empty:
                c1, c2, c3, c4 = st.columns(4)
                with c1:
                    st.metric("📥 Total Buys", len(all_snaps[all_snaps['action'] == 'BUY']))
                with c2:
                    st.metric("📤 Total Sells", len(all_snaps[all_snaps['action'] == 'SELL']))
                with c3:
                    st.metric("⏸️ Total Holds", len(all_snaps[all_snaps['action'] == 'HOLD']))
                with c4:
                    unique_stocks = all_snaps['symbol'].nunique()
                    st.metric("🏷️ Unique Stocks Traded", unique_stocks)

                with st.expander("📊 All Sells Detail", expanded=False):
                    sells_all = all_snaps[all_snaps['action'] == 'SELL'][['month','symbol','sector','buy_price','sell_price','quantity','realised_pnl']].copy()
                    buys_all = all_snaps[all_snaps['action'] == 'BUY'][['symbol','month']].rename(columns={'month':'buy_date'})
                    sells_all = sells_all.rename(columns={'month':'exit_date','buy_price':'avg_cost','sell_price':'exit_price','realised_pnl':'P&L'})
                    sells_all = sells_all.merge(buys_all, on='symbol', how='left')
                    sells_all = sells_all[['symbol','sector','buy_date','exit_date','avg_cost','exit_price','quantity','P&L']].sort_values('exit_date')
                    st.dataframe(sells_all, hide_index=True, use_container_width=True)

            st.markdown("---")

            # NIFTY50 vs Backtest comparison
            st.subheader("📊 Backtest vs NIFTY50")
            with st.spinner("Fetching NIFTY50 data for comparison..."):
                comparison = calculate_bt_vs_nifty(sel_run_id)

            if comparison:
                c1, c2, c3 = st.columns(3)
                with c1:
                    nifty_color = "#10b981" if comparison['nifty']['pnl'] >= 0 else "#ef4444"
                    st.markdown(f"""
                        <div style='padding:1.5rem; background:linear-gradient(135deg,rgba(239,68,68,0.1),rgba(220,38,38,0.1));
                                    border-radius:10px; border-left:4px solid {nifty_color};'>
                            <p style='color:#718096;font-size:0.875rem;margin:0;'>📉 NIFTY50</p>
                            <p style='color:{nifty_color};font-size:2rem;font-weight:700;margin:0.5rem 0;'>₹{comparison['nifty']['pnl']:+,.0f}</p>
                            <p style='color:#718096;font-size:0.875rem;margin:0;'>{comparison['nifty']['returns_%']:+.2f}%</p>
                        </div>
                    """, unsafe_allow_html=True)
                with c2:
                    bt_color = "#10b981" if comparison['backtest']['pnl'] >= 0 else "#ef4444"
                    st.markdown(f"""
                        <div style='padding:1.5rem; background:linear-gradient(135deg,rgba(102,126,234,0.1),rgba(118,75,162,0.1));
                                    border-radius:10px; border-left:4px solid {bt_color};'>
                            <p style='color:#718096;font-size:0.875rem;margin:0;'>🧪 Backtest (Realised + Unrealised)</p>
                            <p style='color:{bt_color};font-size:2rem;font-weight:700;margin:0.5rem 0;'>₹{comparison['backtest']['pnl']:+,.0f}</p>
                            <p style='color:#718096;font-size:0.875rem;margin:0;'>{comparison['backtest']['returns_%']:+.2f}% &nbsp;|&nbsp; Realised: ₹{comparison['backtest']['realised_pnl']:+,.0f} &nbsp; Unrealised: ₹{comparison['backtest']['unrealised_pnl']:+,.0f}</p>
                        </div>
                    """, unsafe_allow_html=True)
                with c3:
                    diff = comparison['outperformance_%']
                    diff_color = "#10b981" if diff >= 0 else "#ef4444"
                    diff_icon = "📈" if diff >= 0 else "📉"
                    st.markdown(f"""
                        <div style='padding:1.5rem; background:linear-gradient(135deg,rgba(16,185,129,0.1),rgba(5,150,105,0.1));
                                    border-radius:10px; border-left:4px solid {diff_color};'>
                            <p style='color:#718096;font-size:0.875rem;margin:0;'>{diff_icon} Outperformance</p>
                            <p style='color:{diff_color};font-size:2rem;font-weight:700;margin:0.5rem 0;'>₹{(comparison['backtest']['pnl'] - comparison['nifty']['pnl']):+,.0f}</p>
                            <p style='color:#718096;font-size:0.875rem;margin:0;'>{diff:+.2f}%</p>
                        </div>
                    """, unsafe_allow_html=True)
            else:
                st.warning("Unable to fetch NIFTY50 data for comparison")

            # XIRR
            st.markdown("**📐 Annualised Return (XIRR)**")
            with st.spinner("Calculating XIRR..."):
                xirr_data = calculate_xirr(sel_run_id)
            if xirr_data:
                xc1, xc2, xc3 = st.columns(3)
                def xirr_card(col, label, val, color):
                    sign = "+" if val >= 0 else ""
                    col.markdown(f"""
                        <div style='padding:1rem;border-radius:10px;border-left:4px solid {color};
                                    background:rgba(102,126,234,0.06);text-align:center;'>
                            <p style='color:#718096;font-size:0.8rem;margin:0;'>{label}</p>
                            <p style='color:{color};font-size:1.8rem;font-weight:700;margin:0.25rem 0;'>{sign}{val:.2f}%</p>
                            <p style='color:#718096;font-size:0.75rem;margin:0;'>per year</p>
                        </div>
                    """, unsafe_allow_html=True)
                xirr_card(xc1, "🧪 Strategy XIRR", xirr_data['bt_xirr_%'], "#667eea" if xirr_data['bt_xirr_%'] >= 0 else "#ef4444")
                xirr_card(xc2, "📉 NIFTY XIRR", xirr_data['nifty_xirr_%'], "#10b981" if xirr_data['nifty_xirr_%'] >= 0 else "#ef4444")
                xirr_card(xc3, "⚡ Alpha (XIRR)", xirr_data['outperformance_%'], "#10b981" if xirr_data['outperformance_%'] >= 0 else "#ef4444")
            else:
                st.caption("XIRR could not be calculated for this run.")

            st.markdown("---")

            # Month-by-month drill-down
            st.subheader("🔍 Monthly Drill-Down")
            all_snaps = get_bt_snapshots(sel_run_id)
            if not all_snaps.empty:
                months_available = sorted(all_snaps['month'].unique())
                sel_month = st.selectbox("Select Month", options=months_available, index=len(months_available)-1)

                month_snaps = all_snaps[all_snaps['month'] == sel_month]
                port_state  = get_bt_portfolio_state(sel_run_id, sel_month)

                col_a, col_b, col_c = st.columns(3)
                with col_a:
                    buys = month_snaps[month_snaps['action'] == 'BUY']
                    st.markdown(f"**📥 BUY ({len(buys)})**")
                    if not buys.empty:
                        st.dataframe(buys[['symbol','sector','buy_price','quantity','invested']]
                                     .rename(columns={'buy_price':'price','invested':'₹ invested'}),
                                     hide_index=True, use_container_width=True)
                    else:
                        st.caption("No buys this month")

                with col_b:
                    sells = month_snaps[month_snaps['action'] == 'SELL']
                    st.markdown(f"**📤 SELL ({len(sells)})**")
                    if not sells.empty:
                        st.dataframe(sells[['symbol','sector','buy_price','sell_price','quantity','realised_pnl']]
                                     .rename(columns={'buy_price':'avg_cost','sell_price':'exit_price','realised_pnl':'P&L'}),
                                     hide_index=True, use_container_width=True)
                    else:
                        st.caption("No sells this month")

                with col_c:
                    holds = month_snaps[month_snaps['action'] == 'HOLD']
                    st.markdown(f"**⏸️ HOLD / ADD ({len(holds)})**")
                    if not holds.empty:
                        st.dataframe(holds[['symbol','sector','buy_price','quantity','invested']]
                                     .rename(columns={'buy_price':'price','invested':'₹ added'}),
                                     hide_index=True, use_container_width=True)
                    else:
                        st.caption("No holds this month")

                st.markdown("**💼 Portfolio State after this month**")
                if not port_state.empty:
                    # Get current month price from snapshots for each symbol
                    month_prices = month_snaps.set_index('symbol')['buy_price'].to_dict()
                    port_display = port_state.copy()
                    port_display['current_price'] = port_display['symbol'].map(
                        lambda s: month_prices.get(s, port_display.loc[port_display['symbol']==s, 'avg_price'].values[0])
                    )
                    port_display['current_value'] = (port_display['current_price'] * port_display['quantity']).round(2)
                    port_display['pnl'] = (port_display['current_value'] - port_display['invested']).round(2)
                    port_display['pnl_%'] = ((port_display['pnl'] / port_display['invested']) * 100).round(2)
                    st.dataframe(
                        port_display[['symbol','sector','quantity','avg_price','current_price','invested','current_value','pnl','pnl_%']],
                        hide_index=True, use_container_width=True
                    )
                else:
                    st.caption("Portfolio is empty after this month")

# Tab 8: Strategies
with tab8:
    st.header("🧠 Strategy Manager")
    st.caption("Select and compare strategies with backtest performance")

    active_id = get_active_strategy_id()
    strategies = list_strategies()

    if not strategies:
        st.warning("No strategies found in the `strategies/` folder.")
    else:
        # Active strategy banner
        active_s = next((s for s in strategies if s['module'] == active_id), None)
        if active_s:
            st.success(f"✅ **Currently Active:** {active_s['name']}")
            st.markdown("---")

        # Get backtest results for all strategies
        from backend.backtesting import get_bt_runs, get_bt_summary, calculate_bt_vs_nifty
        bt_runs = get_bt_runs()
        strategy_performance = {}
        
        for run in bt_runs:
            strat_id = run.get('strategy_id', 'momentum_rank')
            if strat_id not in strategy_performance:
                try:
                    comparison = calculate_bt_vs_nifty(run['id'])
                    if comparison:
                        strategy_performance[strat_id] = {
                            'returns': comparison['backtest']['returns_%'],
                            'vs_nifty': comparison['outperformance_%'],
                            'date_range': f"{run['start_date']} to {run['end_date']}"
                        }
                except:
                    pass

        # Render strategies as cards
        for s in strategies:
            is_active = s['module'] == active_id
            perf = strategy_performance.get(s['module'])
            
            # Card container
            with st.container():
                col1, col2, col3 = st.columns([2, 2, 1])
                
                with col1:
                    if is_active:
                        st.markdown(f"### ✅ {s['name']}")
                    else:
                        st.markdown(f"### {s['name']}")
                    
                    # Show full description in expander
                    desc = s.get('description', 'No description available')
                    if len(desc) > 120:
                        with st.expander("📋 Strategy Details"):
                            st.write(desc)
                    else:
                        st.caption(desc)
                
                with col2:
                    if perf:
                        st.metric(
                            "Backtest Returns",
                            f"{perf['returns']:.1f}%",
                            f"{perf['vs_nifty']:+.1f}% vs NIFTY",
                            help=f"Based on backtest: {perf['date_range']}"
                        )
                    else:
                        st.caption("⚠️ No backtest data")
                        st.caption("Run a backtest to see performance")
                
                with col3:
                    st.markdown("<br>", unsafe_allow_html=True)
                    if not is_active:
                        if st.button("Activate", key=f"set_{s['module']}", use_container_width=True, type="primary"):
                            set_active_strategy(s['module'])
                            st.success(f"{s['name']} activated!")
                            st.rerun()
                    else:
                        st.button("Active", key=f"set_{s['module']}", disabled=True, use_container_width=True)
                
                st.markdown("---")



