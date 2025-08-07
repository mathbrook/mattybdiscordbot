"""
Live log buffer for AI introspection.
Stores recent log entries in memory for the AI to analyze.
"""

import logging
import threading
from collections import deque
from typing import List, Optional
from datetime import datetime, timedelta

class LiveLogBuffer(logging.Handler):
    """Custom logging handler that stores log entries in a circular buffer."""
    
    def __init__(self, max_entries: int = 1000):
        super().__init__()
        self.max_entries = max_entries
        self.buffer: deque = deque(maxlen=max_entries)
        self._buffer_lock: threading.RLock = threading.RLock()
        
    def emit(self, record):
        """Store log record in buffer."""
        try:
            # Format the log entry
            formatted_message = self.format(record)
            log_entry = {
                'timestamp': datetime.fromtimestamp(record.created),
                'level': record.levelname,
                'logger': record.name,
                'message': record.getMessage(),
                'formatted': formatted_message,
                'module': record.module,
                'function': record.funcName,
                'line': record.lineno
            }
            
            with self._buffer_lock:
                self.buffer.append(log_entry)
        except Exception:
            # Don't let logging errors break the application
            pass
    
    def get_recent_logs(self, 
                       minutes: int = 10, 
                       level: Optional[str] = None,
                       logger_name: Optional[str] = None,
                       limit: Optional[int] = None) -> List[dict]:
        """Get recent log entries with optional filtering."""
        with self._buffer_lock:
            logs = list(self.buffer)
        
        # Filter by time
        cutoff_time = datetime.now() - timedelta(minutes=minutes)
        logs = [log for log in logs if log['timestamp'] >= cutoff_time]
        
        # Filter by level
        if level:
            logs = [log for log in logs if log['level'] == level.upper()]
            
        # Filter by logger name
        if logger_name:
            logs = [log for log in logs if logger_name in log['logger']]
            
        # Apply limit
        if limit:
            logs = logs[-limit:]
            
        return logs
    
    def get_log_summary(self, minutes: int = 10) -> dict:
        """Get a summary of recent log activity."""
        logs = self.get_recent_logs(minutes=minutes)
        
        summary = {
            'total_entries': len(logs),
            'time_range': f"Last {minutes} minutes",
            'levels': {},
            'loggers': {},
            'recent_errors': [],
            'recent_warnings': []
        }
        
        for log in logs:
            # Count by level
            level = log['level']
            summary['levels'][level] = summary['levels'].get(level, 0) + 1
            
            # Count by logger
            logger = log['logger']
            summary['loggers'][logger] = summary['loggers'].get(logger, 0) + 1
            
            # Collect recent errors and warnings
            if level == 'ERROR':
                summary['recent_errors'].append({
                    'time': log['timestamp'].strftime('%H:%M:%S'),
                    'message': log['message'][:100] + '...' if len(log['message']) > 100 else log['message']
                })
            elif level == 'WARNING':
                summary['recent_warnings'].append({
                    'time': log['timestamp'].strftime('%H:%M:%S'),
                    'message': log['message'][:100] + '...' if len(log['message']) > 100 else log['message']
                })
        
        # Keep only recent errors/warnings (last 5)
        summary['recent_errors'] = summary['recent_errors'][-5:]
        summary['recent_warnings'] = summary['recent_warnings'][-5:]
        
        return summary

# Global log buffer instance
live_log_buffer = LiveLogBuffer()
