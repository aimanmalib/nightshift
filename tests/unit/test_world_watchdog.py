"""Watchdog: 3 bad samples -> exactly one alert; back to normal -> resolved (PRD 4.2)."""

from pathlib import Path

from world import settings
from world.alerts import Watch, email_message
from world.watchdog import conditions

ROOT = Path(__file__).resolve().parents[2]
CFG = settings.load(ROOT / "config" / "world.toml")


def sample(cpu=10.0, mem=20.0, disk=None, web=True, services=None):
    if services is None:
        services = {"shop-web": "RUNNING", "shop-worker": "RUNNING", "reports-cron": "RUNNING"}
    return {
        "cpu_pct": cpu, "memory_pct": mem,
        "disk_pct": disk or {"/srv/data": 5.0, "/var/log/shop": 1.0, "/quarantine": 0.0},
        "web_health_ok": web,
        "services": services,
        "top_cpu": {"pid": 42, "name": "python", "pct": 99.0, "service": "reports-cron"},
        "top_mem": {"pid": 43, "name": "python", "rss_mb": 700.0, "service": "shop-worker"},
    }


def feed(watch, samples, start=1000.0):
    events = []
    for i, s in enumerate(samples):
        events += watch.update(conditions(s, CFG), start + 5 * i)
    return events


def test_three_hot_samples_fire_exactly_one_alert_then_resolve():
    watch = Watch(CFG)
    n = CFG["watchdog"]["consecutive_samples"]
    hot = sample(cpu=CFG["watchdog"]["cpu_high_pct"] + 10)
    assert feed(watch, [hot] * (n - 1)) == []
    fired = feed(watch, [hot] * 5, start=2000)
    assert [e["status"] for e in fired] == ["firing"]
    alert = fired[0]
    assert alert["kind"] == "cpu_high" and alert["labels"]["service"] == "reports-cron"
    for key in ("alert_id", "severity", "started_at"):
        assert alert[key]
    assert set(alert["annotations"]) == {"summary", "description", "runbook"}
    assert feed(watch, [sample()] * (n - 1), start=3000) == []
    resolved = feed(watch, [sample()], start=4000)
    assert [e["status"] for e in resolved] == ["resolved"] and resolved[0]["alert_id"] == alert["alert_id"]
    assert watch.active() == []


def test_a_broken_streak_does_not_fire():
    watch = Watch(CFG)
    hot = sample(cpu=99)
    assert feed(watch, [hot, hot, sample(), hot, hot]) == []


def test_each_kind_maps_to_the_right_alert():
    w = CFG["watchdog"]
    assert set(conditions(sample(disk={"/var/log/shop": w["disk_high_pct"] + 1}), CFG)) == {"disk_high:/var/log/shop"}
    assert set(conditions(sample(mem=w["memory_high_pct"] + 1), CFG)) == {"memory_high"}
    crashed = sample(web=False, services={"shop-web": "FATAL", "shop-worker": "RUNNING", "reports-cron": "RUNNING"})
    assert set(conditions(crashed, CFG)) == {"service_down:shop-web"}
    assert conditions(sample(), CFG) == {}


def test_a_paused_job_is_not_an_outage():
    paused = sample(services={"shop-web": "RUNNING", "shop-worker": "RUNNING", "reports-cron": "STOPPED"})
    assert conditions(paused, CFG) == {}


def test_alert_email_goes_to_oncall():
    watch = Watch(CFG)
    alert = feed(watch, [sample(cpu=99)] * 3)[0]
    msg = email_message(CFG, alert)
    assert msg["To"] == CFG["watchdog"]["alert_email"]
    assert msg["Subject"].startswith("[WARNING] cpu_high")


def test_no_answer_from_supervisord_is_not_an_outage():
    assert conditions(sample(services={}), CFG) == {}
