"""
Quintesa Rotation Engine
Orchestrates the complete monthly rotation workflow
"""
from datetime import datetime
from backend.strategy import get_active_candidates
from backend.portfolio import (
    get_holdings, compare_portfolios, process_redlist, 
    process_amberlist, update_holding_status, add_holding,
    remove_holding, allocate_capital
)
from backend.database import get_connection
from logger import get_logger

logger = get_logger(__name__)

def execute_rotation(reference_date=None):
    """
    Execute complete monthly rotation
    Returns: trade instructions
    """
    logger.info("=" * 50)
    logger.info("STARTING MONTHLY ROTATION")
    logger.info("=" * 50)
    
    # Step 1: Get new top candidates
    logger.info("Step 1: Calculating new top candidates...")
    new_candidates = get_active_candidates(reference_date)
    
    if new_candidates.empty:
        logger.error("No candidates found. Aborting rotation.")
        return None
    
    # Step 2: Get current active holdings
    logger.info("Step 2: Fetching current active holdings...")
    old_active = get_holdings('Active')
    
    # Step 3: Compare and determine rotation
    logger.info("Step 3: Comparing portfolios...")
    rotation = compare_portfolios(old_active, new_candidates)
    
    # Step 4: Process redlist
    logger.info("Step 4: Processing redlist...")
    redlist_actions = process_redlist()
    
    # Step 5: Process amberlist
    logger.info("Step 5: Processing amberlist...")
    amber_actions = process_amberlist(new_candidates)
    
    # Step 6: Generate trade instructions
    logger.info("Step 6: Generating trade instructions...")
    trade_instructions = generate_trade_instructions(
        rotation, redlist_actions, amber_actions, new_candidates
    )
    
    logger.info("=" * 50)
    logger.info("ROTATION COMPLETE")
    logger.info("=" * 50)
    
    return trade_instructions

def generate_trade_instructions(rotation, redlist_actions, amber_actions, new_candidates):
    """Generate structured trade instructions"""
    
    buy_list = []
    sell_list = []
    hold_list = rotation['to_hold']
    status_changes = []
    
    # Get latest prices for buy instructions
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT MAX(date) FROM prices")
    latest_date = cursor.fetchone()[0]
    
    # BUY: New candidates to add
    for symbol in rotation['to_add']:
        candidate = new_candidates[new_candidates['symbol'] == symbol].iloc[0]
        
        # Get current price
        cursor.execute(
            "SELECT close FROM prices WHERE symbol = %s AND date <= %s ORDER BY date DESC LIMIT 1",
            (symbol, latest_date)
        )
        result = cursor.fetchone()
        price = result[0] if result else 0
        
        # Calculate quantity
        from config import INVESTMENT_PER_STOCK
        if price >= INVESTMENT_PER_STOCK:
            quantity = 1
            amount = price
        else:
            quantity = int(INVESTMENT_PER_STOCK / price) if price > 0 else 1
            amount = quantity * price
        
        buy_list.append({
            'symbol': symbol,
            'sector': candidate['sector'],
            'price': round(price, 2),
            'quantity': quantity,
            'amount': round(amount, 2),
            'reason': 'New Top1 in sector'
        })
    
    # BUY: Amber promoted to Active
    for symbol in amber_actions['to_activate']:
        candidate = new_candidates[new_candidates['symbol'] == symbol].iloc[0]
        
        cursor.execute(
            "SELECT close FROM prices WHERE symbol = %s AND date <= %s ORDER BY date DESC LIMIT 1",
            (symbol, latest_date)
        )
        result = cursor.fetchone()
        price = result[0] if result else 0
        
        from config import INVESTMENT_PER_STOCK
        if price >= INVESTMENT_PER_STOCK:
            quantity = 1
            amount = price
        else:
            quantity = int(INVESTMENT_PER_STOCK / price) if price > 0 else 1
            amount = quantity * price
        
        buy_list.append({
            'symbol': symbol,
            'sector': candidate['sector'],
            'price': round(price, 2),
            'quantity': quantity,
            'amount': round(amount, 2),
            'reason': 'Amber promoted to Top1'
        })
    
    conn.close()
    
    # SELL: Redlist bottom performers
    for symbol in redlist_actions['to_sell']:
        sell_list.append({
            'symbol': symbol,
            'reason': 'Redlist bottom performer'
        })
    
    # STATUS CHANGES: Active → Red
    for symbol in rotation['to_move_red']:
        status_changes.append({
            'symbol': symbol,
            'from': 'Active',
            'to': 'Red'
        })
    
    # STATUS CHANGES: Red → Amber
    for symbol in redlist_actions['to_amber']:
        status_changes.append({
            'symbol': symbol,
            'from': 'Red',
            'to': 'Amber'
        })
    
    # STATUS CHANGES: Amber → Red
    for symbol in amber_actions['to_move_back_red']:
        status_changes.append({
            'symbol': symbol,
            'from': 'Amber',
            'to': 'Red'
        })
    
    instructions = {
        'buy': buy_list,
        'sell': sell_list,
        'hold': hold_list,
        'status_changes': status_changes,
        'timestamp': datetime.now().isoformat()
    }
    
    logger.info(f"Instructions: BUY={len(buy_list)}, SELL={len(sell_list)}, HOLD={len(hold_list)}")
    
    return instructions

def apply_trade_instructions(instructions, paper_mode=True):
    """
    Apply trade instructions to portfolio
    - SELL: Exit completely
    - BUY (new): Invest ₹5K
    - HOLD: Add ₹5K more to existing position
    """
    logger.info(f"Applying trades (Paper Mode: {paper_mode})")
    
    today = datetime.now().strftime('%Y-%m-%d')
    
    try:
        # Execute sells
        for sell in instructions['sell']:
            remove_holding(sell['symbol'])
            log_transaction(sell['symbol'], 'SELL', today, 0, 0, 0)
        
        # Execute buys (new stocks)
        for buy in instructions['buy']:
            # Get actual current price
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT MAX(date) FROM prices")
            latest_date = cursor.fetchone()[0]
            cursor.execute(
                "SELECT close FROM prices WHERE symbol = %s AND date <= %s ORDER BY date DESC LIMIT 1",
                (buy['symbol'], latest_date)
            )
            result = cursor.fetchone()
            conn.close()
            
            if not result:
                logger.warning(f"No price found for {buy['symbol']}, skipping")
                continue
            
            price = result[0]
            allocation = allocate_capital(buy['symbol'], buy['sector'], price)
            
            add_holding(
                buy['symbol'],
                buy['sector'],
                'Active',
                today,
                allocation['avg_price'],
                allocation['quantity'],
                allocation['invested_amount']
            )
            
            log_transaction(
                buy['symbol'], 'BUY', today, 
                allocation['avg_price'], 
                allocation['quantity'], 
                allocation['invested_amount']
            )
        
        # Add ₹5K to HOLD stocks (continuous investment)
        for symbol in instructions['hold']:
            conn = get_connection()
            cursor = conn.cursor()
            
            # Get current holding
            cursor.execute("SELECT sector, quantity, avg_price, invested_amount FROM holdings WHERE symbol = %s", (symbol,))
            holding = cursor.fetchone()
            
            if not holding:
                conn.close()
                continue
            
            sector, old_qty, old_avg_price, old_invested = holding
            
            # Get current price
            cursor.execute("SELECT MAX(date) FROM prices")
            latest_date = cursor.fetchone()[0]
            cursor.execute(
                "SELECT close FROM prices WHERE symbol = %s AND date <= %s ORDER BY date DESC LIMIT 1",
                (symbol, latest_date)
            )
            result = cursor.fetchone()
            conn.close()
            
            if not result:
                continue
            
            current_price = result[0]
            
            # Calculate additional investment
            allocation = allocate_capital(symbol, sector, current_price)
            new_qty = old_qty + allocation['quantity']
            new_invested = old_invested + allocation['invested_amount']
            new_avg_price = new_invested / new_qty
            
            # Update holding
            add_holding(symbol, sector, 'Active', today, new_avg_price, new_qty, new_invested)
            
            log_transaction(
                symbol, 'BUY', today,
                current_price,
                allocation['quantity'],
                allocation['invested_amount']
            )
            
            logger.info(f"Added ₹{allocation['invested_amount']:.2f} to {symbol} (Total: ₹{new_invested:.2f})")
        
        # Apply status changes
        for change in instructions['status_changes']:
            update_holding_status(change['symbol'], change['to'])
        
        # Log execution
        buy_count = len(instructions['buy'])
        sell_count = len(instructions['sell'])
        hold_count = len(instructions['hold'])
        
        # Build detailed message
        buy_symbols = [b['symbol'] for b in instructions['buy']]
        sell_symbols = [s['symbol'] for s in instructions['sell']]
        
        message = f"BUY: {buy_count} ({', '.join(buy_symbols) if buy_symbols else 'None'}), "
        message += f"SELL: {sell_count} ({', '.join(sell_symbols) if sell_symbols else 'None'}), "
        message += f"HOLD: {hold_count}"
        
        log_execution(today, 'SUCCESS', message)
        
        logger.info("Trade instructions applied successfully")
        
    except Exception as e:
        error_msg = f"Failed: {str(e)}"
        logger.error(error_msg)
        log_execution(today, 'FAILED', error_msg)
        raise

def log_transaction(symbol, action, date, price, quantity, amount):
    """Log transaction to database"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO transactions (symbol, action, date, price, quantity, amount)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (symbol, action, date, price, quantity, amount))
    
    conn.commit()
    conn.close()

def log_execution(run_date, status, message):
    """Log rotation execution"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO execution_log (run_date, status, message)
        VALUES (%s, %s, %s)
        ON CONFLICT (run_date) DO UPDATE SET
        status = EXCLUDED.status,
        message = EXCLUDED.message,
        timestamp = CURRENT_TIMESTAMP
    """, (run_date, status, message))
    
    conn.commit()
    conn.close()
