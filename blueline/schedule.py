"""Read a Microsoft Project XML schedule, run the critical path and test how trustworthy it is."""

import csv
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

NS = "{http://schemas.microsoft.com/project}"
LINK = {"0": "FF", "1": "FS", "2": "SF", "3": "SS"}


@dataclass
class Task:
    uid: int
    row: int
    name: str
    start: date
    finish: date
    days: float
    milestone: bool = False
    links: list = field(default_factory=list)  # (predecessor uid, type, lag in working days)
    not_before: date = None  # a start-no-earlier-than date typed into the plan
    pinned: bool = False  # that date, not the logic, decided the start
    es: int = 0
    ef: int = 0
    ls: int = 0
    lf: int = 0
    slack: int = 0


class Calendar:
    """Working days: the base week minus the exception dates written in the file."""

    def __init__(self, week, holidays):
        self.week, self.holidays = week, holidays

    def works(self, d):
        return d.weekday() in self.week and d not in self.holidays

    def index(self, start, finish):
        """Map of working day number to date, and the reverse with days off rolled forward."""
        days, lookup, d = [], {}, start
        while d <= finish:
            lookup[d] = len(days)
            if self.works(d):
                days.append(d)
            d += timedelta(1)
        return days, lookup


def _text(node, tag, default=""):
    found = node.find(NS + tag)
    return found.text if found is not None and found.text else default


def _hours(text):
    """ISO duration like PT16H0M0S to hours."""
    h, rest = text[2:].split("H")
    return int(h) + int(rest.split("M")[0]) / 60


def read(path):
    root = ET.parse(path).getroot()
    base = _text(root, "CalendarUID", "1")
    week, holidays = set(), set()
    for cal in root.iter(NS + "Calendar"):
        if _text(cal, "UID") != base:
            continue
        for day in cal.iter(NS + "WeekDay"):
            kind, period = int(_text(day, "DayType", "0")), day.find(NS + "TimePeriod")
            if kind and _text(day, "DayWorking") == "1":
                week.add((kind - 2) % 7)  # Project counts Sunday as 1; Python counts Monday as 0
            elif not kind and period is not None and _text(day, "DayWorking") == "0":
                d = datetime.fromisoformat(_text(period, "FromDate")).date()
                last = datetime.fromisoformat(_text(period, "ToDate")).date()
                while d <= last:
                    holidays.add(d)
                    d += timedelta(1)
    per_day = float(_text(root, "MinutesPerDay", "480")) / 60
    tasks, headings = [], []
    for t in root.iter(NS + "Task"):
        name = " ".join(_text(t, "Name").split())
        links = [(int(_text(p, "PredecessorUID")), LINK[_text(p, "Type", "1")],
                  float(_text(p, "LinkLag", "0")) / 10 / 60 / per_day) for p in t.findall(NS + "PredecessorLink")]
        days = _hours(_text(t, "Duration", "PT0H0M0S")) / per_day
        if not name:
            continue
        if days == 0 and not links and _text(t, "Milestone") != "1":
            headings.append(name)
            continue
        fixed = _text(t, "ConstraintDate") if _text(t, "ConstraintType") in ("2", "4") else ""
        tasks.append(Task(int(_text(t, "UID")), int(_text(t, "ID", "0")), name,
                          datetime.fromisoformat(_text(t, "Start")).date(),
                          datetime.fromisoformat(_text(t, "Finish")).date(),
                          days, _text(t, "Milestone") == "1", links,
                          datetime.fromisoformat(fixed).date() if fixed else None))
    return tasks, Calendar(week or set(range(5)), holidays), headings


def critical_path(tasks, calendar):
    """Forward and backward pass in working days.

    A task without a predecessor has nothing to calculate from, so it keeps the planner's start date.
    Returns the working days covered; each task gets early and late dates and total float.
    """
    first = min(t.start for t in tasks)
    days, lookup = calendar.index(first, max(t.finish for t in tasks) + timedelta(400))
    by, after = {t.uid: t for t in tasks}, defaultdict(list)
    for t in tasks:
        t.links = [x for x in t.links if x[0] in by]
        for p, kind, lag in t.links:
            after[p].append((t.uid, kind, lag))
    order, waiting = [], {t.uid: len(t.links) for t in tasks}
    ready = [t.uid for t in tasks if not t.links]
    while ready:
        uid = ready.pop()
        order.append(uid)
        for nxt, _, _ in after[uid]:
            waiting[nxt] -= 1
            if not waiting[nxt]:
                ready.append(nxt)
    if len(order) != len(tasks):
        raise ValueError("The schedule logic loops back on itself")
    for uid in order:
        t, n = by[uid], round(by[uid].days)
        if not t.links:
            t.es = lookup[t.start]
        else:
            starts = []
            for p, kind, lag in t.links:
                q, lag = by[p], round(lag)
                starts.append({"FS": q.ef + lag, "SS": q.es + lag, "FF": q.ef + lag - n, "SF": q.es + lag - n}[kind])
            logic = max(0, max(starts))
            typed = lookup.get(t.not_before, 0) if t.not_before else 0
            t.es, t.pinned = max(logic, typed), typed > logic
        t.ef = t.es + n
    end = max(t.ef for t in tasks)
    for uid in reversed(order):
        t, n = by[uid], round(by[uid].days)
        limits = [end]
        for nxt, kind, lag in after[uid]:
            q, lag = by[nxt], round(lag)
            limits.append({"FS": q.ls - lag, "SS": q.ls - lag + n, "FF": q.lf - lag, "SF": q.lf - lag + n}[kind])
        t.lf = min(limits)
        t.ls = t.lf - n
        t.slack = t.ls - t.es
    return days, lookup, after


def health(tasks, after, lookup):
    """Checks a scheduler runs before trusting the dates. Limits follow the DCMA 14-point assessment."""
    real = [t for t in tasks if t.days > 0]
    n = len(real)
    links = [x for t in tasks for x in t.links]

    def share(label, hits, of, limit, why):
        return {"check": label, "count": hits, "of": of, "share": hits / of if of else 0, "limit": limit,
                "pass": (hits / of if of else 0) <= limit, "why": why}

    open_start = [t for t in real if not t.links]
    open_end = [t for t in real if not after[t.uid]]
    pinned = [t for t in real if t.pinned]
    return [
        share("No predecessor", len(open_start), n, 0.05, "Nothing drives the start, so a delay upstream never reaches it"),
        share("No successor", len(open_end), n, 0.05, "Nothing depends on it, so its delay looks harmless"),
        share("Links that are not finish-to-start", sum(k != "FS" for _, k, _ in links), len(links), 0.10, "Overlaps are harder to follow"),
        share("Links with a lead (negative lag)", sum(lag < 0 for _, _, lag in links), len(links), 0.0, "Starting before the driver finishes hides real logic"),
        share("Links with a lag", sum(lag > 0 for _, _, lag in links), len(links), 0.05, "Waiting time should be its own activity"),
        share("Longer than 44 working days", sum(t.days > 44 for t in real), n, 0.05, "Too long to tell whether it is on track"),
        share("Held by a typed date, not by logic", len(pinned), sum(bool(t.links) for t in real), 0.05, "The links would allow an earlier start; a hand-typed date is hiding the real driver"),
    ]


def as_built(path):
    """Roll the element-level site log up to tasks: how many building parts were late, by task."""
    tasks, undated = {}, set()
    with open(path, encoding="latin-1", newline="") as fh:
        for r in csv.DictReader(fh):
            if not r["TaskStart"].strip():
                undated.add(r["GUID"])
                continue
            t = tasks.setdefault(r["TaskID"], {
                "id": r["TaskID"], "name": r["TaskName"], "start": _date(r["TaskStart"]),
                "finish": _date(r["TaskFinish"]), "parts": set(), "late": set(), "on_time": set()})
            t["parts"].add(r["GUID"])
            verdict = r["Element on time or not"]
            if verdict:
                t["late" if verdict == "Too late" else "on_time"].add(r["GUID"])
    out = []
    for t in tasks.values():
        out.append({**t, "parts": len(t["parts"]), "late": len(t["late"]), "on_time": len(t["on_time"]),
                    "checked": len(t["late"]) + len(t["on_time"])})
    return sorted(out, key=lambda t: (t["start"], t["id"])), len(undated)


def _date(text):
    d, m, y = text.split("-")
    return date(int(y), int(m), int(d))


def planned_curve(log):
    """Share of tracked building parts due to be finished by each date."""
    done = Counter()
    for t in log:
        done[t["finish"]] += t["parts"]
    total, running, out = sum(done.values()), 0, []
    for d in sorted(done):
        running += done[d]
        out.append((d, running / total))
    return out
