"""Tests for the shared event store."""
import os
import tempfile
import pytest
from eventstore import EventStore, Event


@pytest.fixture
def store(tmp_path):
    return EventStore(db_path=tmp_path / "test_events.db")


def test_record_and_query(store):
    event = Event(agent="audio-receiver", event_type="bird-audio",
                  source_id="front-porch", species="American Robin", confidence=0.92)
    event_id = store.record(event)
    results = store.query(agent="audio-receiver")
    assert len(results) == 1
    assert results[0]["species"] == "American Robin"


def test_query_by_species(store):
    store.record(Event(agent="audio", event_type="bird-audio", species="Robin", confidence=0.9))
    store.record(Event(agent="audio", event_type="bird-audio", species="Hawk", confidence=0.8))
    results = store.query(species="Robin")
    assert len(results) == 1


def test_correlate(store):
    id_a = store.record(Event(agent="audio", event_type="bird-audio", species="Robin"))
    id_b = store.record(Event(agent="vision", event_type="bird-visual", species="Robin"))
    store.correlate(id_a, id_b)
    a = store.get_by_id(id_a)
    b = store.get_by_id(id_b)
    assert a["correlated_with"] == id_b
    assert b["correlated_with"] == id_a


def test_count(store):
    for i in range(5):
        store.record(Event(agent="audio", event_type="bird-audio", species=f"Species {i}"))
    assert store.count() == 5
    assert store.count(agent="audio") == 5
    assert store.count(agent="vision") == 0


def test_species_summary(store):
    for _ in range(3):
        store.record(Event(agent="audio", event_type="bird-audio", species="Robin", confidence=0.9))
    store.record(Event(agent="audio", event_type="bird-audio", species="Hawk", confidence=0.8))
    summary = store.species_summary()
    assert summary[0]["species"] == "Robin"
    assert summary[0]["count"] == 3
