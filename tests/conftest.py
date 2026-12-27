"""Configuration commune des tests.

psycopg en mode async refuse ProactorEventLoop sous Windows. On impose donc
SelectorEventLoop a tous les tests, comme le fait orchestration.aio en production.
"""

from __future__ import annotations

import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
