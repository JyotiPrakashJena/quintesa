"""
Quintesa Logger
Centralized logging utility
"""
import logging
import sys
from logging.handlers import TimedRotatingFileHandler
from config import LOG_LEVEL, LOG_FILE

def get_logger(name):
    """Get configured logger instance"""
    logger = logging.getLogger(name)
    
    if not logger.handlers:
        logger.setLevel(getattr(logging, LOG_LEVEL))
        
        # Console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_format = logging.Formatter('%(levelname)s - %(name)s - %(message)s')
        console_handler.setFormatter(console_format)
        
        # File handler with rotation (daily rotation, keep 30 days)
        file_handler = TimedRotatingFileHandler(
            LOG_FILE, 
            when='midnight', 
            interval=1, 
            backupCount=30
        )
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter('%(asctime)s - %(levelname)s - %(name)s - %(message)s')
        file_handler.setFormatter(file_format)
        
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)
    
    return logger
