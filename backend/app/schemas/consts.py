"""
Константы пакета схем данных.
"""

import re

EMAIL_MAX_LENGTH: int = 255
PASSWORD_MIN_LENGTH: int = 15
PASSWORD_MAX_LENGTH: int = 128
LINK_PASSWORD_MIN_LENGTH: int = 12
TITLE_MAX_LENGTH: int = 255
API_KEY_NAME_MAX_LENGTH: int = 100
EMAIL_PATTERN: re.Pattern[str] = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
