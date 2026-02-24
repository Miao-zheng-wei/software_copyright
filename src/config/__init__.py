"""
Unified configuration module.

This module provides a singleton instance of AppConfig that serves as the
central configuration object for the entire application.
"""

from .app_config import AppConfig

app_config = AppConfig()