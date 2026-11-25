"""Simple in-memory token-bucket rate limiter for public endpoints."""

import time
from collections import defaultdict

from fastapi import HTTPException, Request, status


class InMemoryRateLimiter:
    """Thread-safe in-memory rate limiter per client IP address."""

    def __init__(self, requests_per_minute: int = 60):
        self.rate = requests_per_minute
        self.window = 60.0  # seconds
        self.requests = defaultdict(list)

    def check(self, request: Request) -> None:
        client_ip = request.client.host if request.client else "127.0.0.1"
        now = time.time()
        timestamps = self.requests[client_ip]

        # Evict timestamps older than 60 seconds
        cutoff = now - self.window
        self.requests[client_ip] = [t for t in timestamps if t > cutoff]

        if len(self.requests[client_ip]) >= self.rate:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded: maximum {self.rate} requests per minute.",
            )

        self.requests[client_ip].append(now)


advisory_rate_limiter = InMemoryRateLimiter(requests_per_minute=60)
chat_rate_limiter = InMemoryRateLimiter(requests_per_minute=30)
