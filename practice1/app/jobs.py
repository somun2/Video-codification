"""Limits for heavy work, shared by the image and the video endpoints."""

import asyncio

from fastapi import HTTPException


async def run_limited(semaphore: asyncio.Semaphore, func, *args, **kwargs):
    """Run func in a thread; return 429 if there is no free place quickly."""
    try:
        await asyncio.wait_for(semaphore.acquire(), timeout=2.0)
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=429,
            detail="Server is busy processing other requests. Please retry shortly.",
        )
    try:
        return await asyncio.to_thread(func, *args, **kwargs)
    finally:
        semaphore.release()
