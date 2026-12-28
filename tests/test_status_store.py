import pytest
from botocore.exceptions import ClientError

import api.status_store as ss


class FakeTable:
    """Minimal in-memory stand-in for a DynamoDB Table resource."""
    def __init__(self, name, key_attrs):
        self.name = name
        self.key_attrs = key_attrs          # e.g. ("batch_id",) or ("batch_id", "paper_id")
        self.items = {}                      # key-tuple -> item dict
        self.update_calls = []

    def _key(self, d):
        return tuple(d[a] for a in self.key_attrs)

    def put_item(self, Item):
        self.items[self._key(Item)] = dict(Item)

    def get_item(self, Key):
        item = self.items.get(self._key(Key))
        return {"Item": item} if item is not None else {}

    def query(self, KeyConditionExpression=None, **kw):
        # test uses the low-level shim below; return all papers for a batch_id
        bid = kw.get("_batch_id")
        return {"Items": [v for k, v in self.items.items() if k[0] == bid]}

    def update_item(self, Key, UpdateExpression, ExpressionAttributeValues=None,
                    ConditionExpression=None, ExpressionAttributeNames=None, **kw):
        self.update_calls.append((UpdateExpression, ExpressionAttributeValues, ConditionExpression))
        item = self.items.setdefault(self._key(Key), dict(Key))
        vals = ExpressionAttributeValues or {}
        # emulate the cap: "SET #t = if_not_exists(#t, :ttl) ADD #n :one" with
        # ConditionExpression "attribute_not_exists(#n) OR #n < :cap"
        if ConditionExpression is not None and ":cap" in vals:
            n = item.get("n")
            cap = vals[":cap"]
            if not (n is None or n < cap):
                raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
            item["n"] = (n or 0) + vals[":one"]
            item.setdefault("ttl", vals[":ttl"])
        elif ConditionExpression is not None and ":done" in vals and ":failed" in vals:
            # emulate mark_paper's terminal-state guard:
            # "attribute_not_exists(#s) OR (#s <> :done AND #s <> :failed)"
            cur = item.get("state")
            if cur is not None and cur in (vals[":done"], vals[":failed"]):
                raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
            for token, val in vals.items():
                attr = token.lstrip(":")
                if attr == "state":
                    item["state"] = val
                elif attr == "error":
                    item["error"] = val
        else:
            # counter bumps: ADD done :d, failed :f (both ints)  /  SET state, error, total (mixed types)
            for token, val in vals.items():
                attr = token.lstrip(":")
                # Integer counters (ADD operations use short keys with int values)
                if isinstance(val, int) and attr in ("d", "f"):
                    if attr == "d":
                        item["done"] = item.get("done", 0) + val
                    elif attr == "f":
                        item["failed"] = item.get("failed", 0) + val
                # String/direct SET operations
                elif attr == "state":
                    item["state"] = val
                elif attr == "error":
                    item["error"] = val
                elif attr == "t":
                    item["total"] = val
                elif attr == "st":
                    item["state"] = val
                elif attr == "err":
                    item["error"] = val
                elif attr == "failed":
                    item["state"] = val


@pytest.fixture
def tables(monkeypatch):
    batches = FakeTable("batches", ("batch_id",))
    papers = FakeTable("papers", ("batch_id", "paper_id"))
    reg = {"centraldogma-batches": batches, "centraldogma-papers": papers}
    monkeypatch.setattr(ss, "_table", lambda name: reg[name])
    # query() shim: read_batch calls papers.query(...); route the batch_id through
    orig_query = papers.query
    monkeypatch.setattr(papers, "query", lambda **kw: orig_query(_batch_id=kw.get("_batch_id", kw.get("batch_id"))))
    return batches, papers


def test_put_and_read_batch_with_papers(tables, monkeypatch):
    batches, papers = tables
    # make read_batch pass the batch_id into our query shim
    monkeypatch.setattr(ss, "_query_papers", lambda bid: papers.query(_batch_id=bid)["Items"])
    ss.put_batch("b1", created_at="2026-09-15T00:00:00+00:00")
    ss.put_paper("b1", "A", "a.pdf")
    ss.put_paper("b1", "B", "b.pdf")
    out = ss.read_batch("b1")
    assert out["batch"]["batch_id"] == "b1"
    assert {p["paper_id"] for p in out["papers"]} == {"A", "B"}


def test_read_batch_missing_returns_none(tables):
    assert ss.read_batch("nope") is None


def test_bump_counters_and_mark_paper(tables):
    ss.put_batch("b1", created_at="t")
    ss.put_paper("b1", "A", "a.pdf")
    ss.bump_counters("b1", done=1)
    ss.bump_counters("b1", failed=2)
    batches, papers = tables
    assert batches.items[("b1",)]["done"] == 1
    assert batches.items[("b1",)]["failed"] == 2
    ss.mark_paper("b1", "A", "failed", error="boom")
    assert papers.items[("b1", "A")]["state"] == "failed"
    assert papers.items[("b1", "A")]["error"] == "boom"


def test_mark_paper_is_idempotent_after_terminal_state(tables):
    batches, papers = tables
    ss.put_batch("b1", created_at="t")
    ss.put_paper("b1", "A", "a.pdf")
    assert ss.mark_paper("b1", "A", "done") is True
    assert papers.items[("b1", "A")]["state"] == "done"
    # simulated SQS redelivery re-runs the same terminal transition: no-op
    assert ss.mark_paper("b1", "A", "done") is False
    assert papers.items[("b1", "A")]["state"] == "done"
    # and a "failed" mark after "done" is also rejected -- state doesn't flip
    assert ss.mark_paper("b1", "A", "failed", error="boom") is False
    assert papers.items[("b1", "A")]["state"] == "done"
    assert "error" not in papers.items[("b1", "A")]


def test_reserve_upload_slot_allows_up_to_cap_then_rejects(tables):
    ok = [ss.reserve_upload_slot("2026-09-15", cap=3, ttl_epoch=999) for _ in range(4)]
    assert ok == [True, True, True, False]


def test_set_batch_total_sets_total_and_state(tables):
    batches, _ = tables
    ss.put_batch("b1", created_at="t")
    ss.set_batch_total("b1", total=3, state="running")
    assert batches.items[("b1",)]["total"] == 3
    assert batches.items[("b1",)]["state"] == "running"


def test_mark_batch_failed_sets_state_and_error(tables):
    batches, _ = tables
    ss.put_batch("b1", created_at="t")
    ss.mark_batch_failed("b1", "bad zip")
    assert batches.items[("b1",)]["state"] == "failed"
    assert batches.items[("b1",)]["error"] == "bad zip"


def test_monthly_cap_counts_amounts_and_resets_with_the_month(tables):
    from datetime import datetime, timezone
    dec, jan = datetime(2026, 12, 31, tzinfo=timezone.utc), datetime(2027, 1, 1, tzinfo=timezone.utc)
    assert ss.reserve_monthly("paper", 4, 5, now=dec)
    assert not ss.reserve_monthly("paper", 2, 5, now=dec)  # 6 would pass the cap
    assert ss.reserve_monthly("paper", 1, 5, now=dec)      # exactly at the cap
    assert not ss.reserve_monthly("paper", 1, 5, now=dec)
    assert ss.reserve_monthly("ask", 1, 5, now=dec)        # counted separately
    assert ss.reserve_monthly("paper", 5, 5, now=jan)


def test_first_reservation_cannot_be_larger_than_the_cap(tables):
    from datetime import datetime, timezone
    assert not ss.reserve_monthly("paper", 6, 5, now=datetime(2026, 12, 1, tzinfo=timezone.utc))


def test_monthly_cap_of_zero_is_off_and_needs_no_table(monkeypatch):
    from datetime import datetime, timezone
    monkeypatch.setattr(ss, "_table", lambda name: pytest.fail("touched DynamoDB"))
    assert ss.reserve_monthly("ask", 1, 0, now=datetime(2026, 12, 1, tzinfo=timezone.utc))
