"""
Quintesa - Sector Rotation Trading System
Main Streamlit Application
"""
import streamlit as st
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.database import init_db, get_connection
from backend.data_layer import load_universe, get_universe_stats, remove_invalid_stocks, download_price_data, save_prices_to_db
from backend.strategy import get_active_candidates, get_sector_performance
from backend.portfolio import get_holdings_with_live_prices, get_portfolio_summary
from backend.rotation_engine import execute_rotation, apply_trade_instructions
from backend.scheduler import (
    start_scheduler, get_next_run_time, 
    set_automation_enabled, is_automation_enabled, 
    get_last_execution, get_execution_history
)
from backend.benchmark import calculate_portfolio_vs_nifty
from logger import get_logger
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from frontend.styling import CUSTOM_CSS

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

@st.cache_data(ttl=60)
def get_cached_universe_stats():
    return get_universe_stats()

@st.cache_data(ttl=60)
def get_cached_portfolio_summary():
    return get_portfolio_summary()

@st.cache_data(ttl=60)
def get_cached_holdings(status=None):
    return get_holdings_with_live_prices(status)

@st.cache_data(ttl=60)
def get_cached_nifty_comparison():
    return calculate_portfolio_vs_nifty()

# Title with gradient
st.markdown("""
    <h1 style='text-align: center; font-size: 3.5rem; margin-bottom: 0;'>
        📈 Quintesa
    </h1>
    <p style='text-align: center; font-size: 1.2rem; color: #667eea; font-weight: 600; margin-top: 0;'>
        AI-Powered Sector Rotation Trading System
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
        status_placeholder = st.empty()
        status_placeholder.info("⏳ Loading universe from NSE...")
        success = load_universe()
        status_placeholder.empty()
        if success:
            st.success("Universe loaded successfully!")
            st.rerun()
        else:
            st.error("Failed to load universe")
    
    if st.button("📊 Update Price Data"):
        from backend.data_layer import download_price_data, save_prices_to_db
        from concurrent.futures import ThreadPoolExecutor, as_completed
        
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT symbol FROM universe")
        symbols = [row[0] for row in cursor.fetchall()]
        conn.close()
        
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        success_count = 0
        completed = 0
        
        def download_and_save(symbol):
            df = download_price_data(symbol, None)
            if df is not None:
                save_prices_to_db(df)
                return True
            return False
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = {executor.submit(download_and_save, sym): sym for sym in symbols}
            for future in as_completed(futures):
                completed += 1
                if future.result():
                    success_count += 1
                status_text.text(f"Downloaded {completed}/{len(symbols)} stocks...")
                progress_bar.progress(completed / len(symbols))
        
        status_text.empty()
        progress_bar.empty()
        st.success(f"Updated prices for {success_count}/{len(symbols)} stocks")
        st.rerun()
    
    if st.button("✅ Validate & Clean Data"):
        with st.spinner("Validating data..."):
            removed = remove_invalid_stocks()
        if removed:
            st.warning(f"Removed {len(removed)} stocks with insufficient data")
            st.rerun()
        else:
            st.success("All stocks have valid data")
    
    st.markdown("---")
    st.subheader("Strategy & Rotation")
    
    if st.button("🎯 Calculate Top Candidates"):
        with st.spinner("Running strategy engine..."):
            candidates = get_active_candidates()
        if not candidates.empty:
            st.session_state['candidates'] = candidates
            st.success(f"Found {len(candidates)} top candidates")
            st.rerun()
        else:
            st.error("No candidates found")
    
    if st.button("▶️ Run Monthly Rotation"):
        with st.spinner("Executing rotation..."):
            instructions = execute_rotation()
        if instructions:
            st.session_state['instructions'] = instructions
            st.success("Rotation complete! Review instructions below.")
            st.rerun()
        else:
            st.error("Rotation failed")
    
    if st.button("✅ Apply Trade Instructions"):
        if 'instructions' in st.session_state:
            with st.spinner("Applying trades..."):
                apply_trade_instructions(st.session_state['instructions'], paper_mode=True)
            st.success("Trades applied in paper mode!")
            del st.session_state['instructions']
            st.rerun()
        else:
            st.warning("No instructions to apply. Run rotation first.")

# Main content - Tabs
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📊 Dashboard", 
    "🎯 Top Candidates", 
    "💼 Portfolio", 
    "📈 Sector Performance",
    "🔄 Trade Instructions",
    "📜 Execution Log"
])

# Tab 1: Dashboard
with tab1:
    col_header, col_refresh = st.columns([6, 1])
    with col_header:
        st.header("📊 Portfolio Dashboard")
    with col_refresh:
        if st.button("🔄 Refresh", use_container_width=True):
            st.cache_data.clear()
            from backend import cache
            cache.clear()
            st.rerun()
    
    # Universe stats
    stats = get_cached_universe_stats()
    portfolio_summary = get_cached_portfolio_summary()
    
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
    
    st.markdown("---")
    
    # NIFTY50 vs Quintesa Comparison
    st.header("📊 Nifty50 vs Quintesa")
    
    if portfolio_summary['total_invested'] > 0:
        comparison = get_cached_nifty_comparison()
        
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
                diff_icon = "🎯" if diff_pnl >= 0 else "⚠️"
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
        cursor.execute("SELECT sector, STRING_AGG(symbol, ', ') FROM universe GROUP BY sector ORDER BY sector")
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
    col_header, col_refresh = st.columns([6, 1])
    with col_header:
        st.header("💼 Live Portfolio Tracker")
        st.caption("Real-time P&L tracking with live prices from Yahoo Finance")
    with col_refresh:
        if st.button("🔄 Refresh", key="refresh_portfolio", use_container_width=True):
            st.cache_data.clear()
            from backend import cache
            cache.clear()
            st.rerun()
    
    status_filter = st.selectbox("🔍 Filter by Status", ["All", "Active", "Red", "Amber"])
    
    holdings = get_cached_holdings(None if status_filter == "All" else status_filter)
    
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
        
        styled_df = holdings[display_cols].style.map(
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
        with st.spinner("🔍 Calculating sector performance..."):
            sector_perf = get_sector_performance()
        st.session_state['sector_perf'] = sector_perf
        st.rerun()
    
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
    
    last_exec = get_last_execution()
    
    if last_exec:
        st.subheader("⏱️ Last Execution")
        
        # Enhanced last execution display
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
