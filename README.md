# Berkeley Event Store

Shared SQLite-based event storage for all Berkeley home intelligence agents.

## Overview

This is a lightweight Python package that provides a thread-safe SQLite event store.
Every agent in the Berkeley ecosystem (earthquake engine, audio receiver, vision agent,
environmental station) writes tagged events to a **single shared database**, enabling:

- Cross-agent queries ("show me all events in the last hour")
- Cross-modal correlation ("link this audio detection to that video detection")
- Species activity timelines
- Historical analysis and machine learning

## Install

```bash
cd BerkeleyEventStore
pip install -e .
```

## Usage

```python
from eventstore import EventStore, Event

# Initialize (creates DB and tables if needed)
store = EventStore(db_path="/var/lib/berkeley/events.db")

# Record an event
event = Event(
    agent="audio-receiver",
    event_type="bird-audio",
    source_id="front-porch",
    species="American Robin",
    confidence=0.92,
    data={"frequency_khz": 2.8, "duration_s": 3.2},
    media_ref="/data/audio/front-porch/2024-01-15/clip_1705350000.wav",
    location="front-porch",
)
event_id = store.record(event)

# Query events
recent_birds = store.query(event_type="bird-audio", limit=20)
robin_events = store.query(species="Robin", since="2024-01-15T00:00:00")

# Correlate audio + video detections
store.correlate(audio_event_id, video_event_id)

# Species activity summary
summary = store.species_summary(since="2024-01-01T00:00:00")
# [{"species": "American Robin", "count": 47, "avg_confidence": 0.89, "last_seen": "..."}]
```

## Schema

```sql
CREATE TABLE events (
    id              TEXT PRIMARY KEY,
    timestamp       TEXT NOT NULL,     -- ISO 8601
    agent           TEXT NOT NULL,     -- 'audio-receiver', 'vision-agent', etc.
    event_type      TEXT NOT NULL,     -- 'bird-audio', 'bird-visual', 'earthquake'
    source_id       TEXT DEFAULT '',   -- mic node_id or camera_id
    species         TEXT DEFAULT '',   -- common name
    confidence      REAL DEFAULT 0.0,  -- 0.0–1.0
    data            TEXT DEFAULT '{}', -- JSON blob
    media_ref       TEXT DEFAULT '',   -- path to audio/video clip
    location        TEXT DEFAULT '',   -- zone name
    correlated_with TEXT DEFAULT ''    -- FK to another event.id
);
```

## Event Types

| event_type | Agent | Description |
|------------|-------|-------------|
| `bird-audio` | audio-receiver | BirdNET detection |
| `bat-audio` | audio-receiver | BatNET detection |
| `bird-visual` | vision-agent | YOLO bird detection |
| `person-detected` | vision-agent | YOLO person detection |
| `animal-detected` | vision-agent | YOLO animal detection |
| `earthquake` | earthquake-engine | Confirmed seismic event |
| `fire-weather` | environmental-station | Fire weather alert |
| `correlated` | cross-modal | Linked audio+video event |

## Running Tests

```bash
pip install -e ".[dev]"
pytest tests/ -v
```
