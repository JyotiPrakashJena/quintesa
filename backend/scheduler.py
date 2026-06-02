"""
Quintesa Scheduler
Auto-trigger rotation on 1st of each month
"""
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime
from backend.rotation_engine import execute_rotation, apply_trade_instructions, log_execution
from backend.database import get_connection
from logger import get_logger
from config import PAPER_MODE

logger = get_logger(__name__)

# ============ TASK B5.1: Auto Trigger Handler ============

def monthly_rotation_job():
    """Job to run on 1st of each month"""
    logger.info("=" * 60)
    logger.info("SCHEDULED ROTATION TRIGGERED")
    logger.info("=" * 60)
    
    try:
        # Check if automation is enabled
        if not is_automation_enabled():
            logger.info("Automation disabled - skipping rotation")
            return
        
        # Execute rotation
        instructions = execute_rotation()
        
        if not instructions:
            logger.error("Rotation failed - no instructions generated")
            return
        
        # Apply instructions
        apply_trade_instructions(instructions, paper_mode=PAPER_MODE)

        # Sync DB to git after automated rotation
        from git_sync import git_sync
        git_sync("Auto-sync: scheduled rotation")

        logger.info("Scheduled rotation completed successfully")
        
    except Exception as e:
        logger.error(f"Scheduled rotation failed: {e}", exc_info=True)

# ============ TASK B5.2: Run Log Manager ============

def is_automation_enabled():
    """Check if automation is enabled"""
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT value FROM config WHERE key = 'automation_enabled'")
        result = cursor.fetchone()
        conn.close()
        
        if result:
            return result[0] == '1'
        return True  # Default enabled
    except:
        conn.close()
        return True  # Default enabled if config table doesn't exist

def set_automation_enabled(enabled):
    """Enable or disable automation"""
    conn = get_connection()
    cursor = conn.cursor()
    
    # Create config table if not exists
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    
    cursor.execute("""
        INSERT OR REPLACE INTO config (key, value)
        VALUES ('automation_enabled', ?)
    """, ('1' if enabled else '0',))
    
    conn.commit()
    conn.close()
    
    logger.info(f"Automation {'enabled' if enabled else 'disabled'}")

def get_last_execution():
    """Get last execution details"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT run_date, status, message, timestamp 
        FROM execution_log 
        ORDER BY timestamp DESC 
        LIMIT 1
    """)
    
    result = cursor.fetchone()
    conn.close()
    
    if result:
        return {
            'run_date': result[0],
            'status': result[1],
            'message': result[2],
            'timestamp': result[3]
        }
    return None

def get_execution_history(limit=10):
    """Get execution history"""
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT run_date, status, message, timestamp 
        FROM execution_log 
        ORDER BY timestamp DESC 
        LIMIT ?
    """, (limit,))
    
    results = cursor.fetchall()
    conn.close()
    
    return [{
        'run_date': r[0],
        'status': r[1],
        'message': r[2],
        'timestamp': r[3]
    } for r in results]

# ============ Scheduler Management ============

_scheduler = None

def start_scheduler():
    """Start the background scheduler"""
    global _scheduler
    
    if _scheduler is not None:
        logger.warning("Scheduler already running")
        return
    
    _scheduler = BackgroundScheduler()
    
    # Schedule for 1st of every month at 9:30 AM IST
    trigger = CronTrigger(
        day=1,
        hour=9,
        minute=30,
        timezone='Asia/Kolkata'
    )
    
    _scheduler.add_job(
        monthly_rotation_job,
        trigger=trigger,
        id='monthly_rotation',
        name='Monthly Sector Rotation',
        replace_existing=True
    )
    
    _scheduler.start()
    logger.info("✓ Scheduler started - will run on 1st of each month at 9:30 AM IST")

def stop_scheduler():
    """Stop the scheduler"""
    global _scheduler
    
    if _scheduler is not None:
        _scheduler.shutdown()
        _scheduler = None
        logger.info("Scheduler stopped")

def get_next_run_time():
    """Get next scheduled run time"""
    global _scheduler
    
    if _scheduler is None:
        return None
    
    job = _scheduler.get_job('monthly_rotation')
    if job:
        return job.next_run_time
    return None

def trigger_manual_run():
    """Manually trigger rotation (for testing)"""
    logger.info("Manual rotation triggered")
    monthly_rotation_job()
