"""
event_bus.py - In-Memory Async Pub/Sub Event Bus

Provides real-time operational awareness by allowing modules to publish
and subscribe to network events (telemetry ticks, routing changes, faults).
"""

import asyncio
from typing import Dict, List, Callable, Any
from datetime import datetime

class EventBus:
    def __init__(self):
        self.subscribers: Dict[str, List[asyncio.Queue]] = {}
        # Keep a rolling buffer of the last 1000 events for quick historical correlation
        self.history_buffer = []
        self.max_history = 1000

    def subscribe(self, topic: str) -> asyncio.Queue:
        """Subscribe to a specific topic and return a queue to await events."""
        if topic not in self.subscribers:
            self.subscribers[topic] = []
        queue = asyncio.Queue()
        self.subscribers[topic].append(queue)
        return queue

    def unsubscribe(self, topic: str, queue: asyncio.Queue):
        if topic in self.subscribers and queue in self.subscribers[topic]:
            self.subscribers[topic].remove(queue)

    def publish(self, topic: str, payload: Any):
        """Publish an event payload to all subscribers of a topic."""
        event = {
            "timestamp": datetime.now().isoformat(),
            "topic": topic,
            "data": payload
        }
        
        # Append to historical rolling buffer
        self.history_buffer.append(event)
        if len(self.history_buffer) > self.max_history:
            self.history_buffer.pop(0)

        # Broadcast to all active subscriber queues
        if topic in self.subscribers:
            for queue in self.subscribers[topic]:
                try:
                    queue.put_nowait(event)
                except Exception:
                    pass

# Global singleton
_event_bus = None

def get_event_bus() -> EventBus:
    global _event_bus
    if _event_bus is None:
        _event_bus = EventBus()
    return _event_bus
