"""Multi-channel daily digest delivery: SMTP Email + Feishu + Telegram + Discord (with fault isolation)."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import httpx

from app.core.config import Settings
from app.radar.render import render_daily_archive, render_daily_email_html
from app.radar.schema import DailyRadarEdition, RadarItem
from app.radar.taxonomy import PrimaryPillar

logger = logging.getLogger(__name__)


def send_email_digest(
    settings: Settings,
    edition: DailyRadarEdition,
    rolling_top5: dict[PrimaryPillar, list[RadarItem]],
) -> str:
    """Send multipart plain-text + HTML daily radar report via SMTP (STARTTLS or SSL)."""
    if not (settings.smtp_host and settings.email_to):
        return "skipped (SMTP_HOST/EMAIL_TO not configured)"

    recipients = [addr.strip() for addr in settings.email_to.split(",") if addr.strip()]
    if not recipients:
        return "skipped (empty EMAIL_TO)"

    sender = settings.email_from or settings.smtp_user or "radar@top5-hot-ai.local"
    subject = (
        f"[TOP5 AI Infra 观察池] {edition.edition_date}（无达标硬核突破）"
        if edition.is_quiet_day
        else f"[TOP5 AI Infra 快报] {edition.edition_date} · {len(edition.items)} 条早期信号"
    )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)
    msg.set_content(render_daily_archive(edition))
    msg.add_alternative(render_daily_email_html(edition, rolling_top5), subtype="html")

    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            if settings.smtp_user and settings.smtp_password:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            smtp.ehlo()
            if settings.smtp_use_tls:
                smtp.starttls()
                smtp.ehlo()
            if settings.smtp_user and settings.smtp_password:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)

    return f"sent ({len(recipients)} recipients)"


def send_feishu_webhook(settings: Settings, edition: DailyRadarEdition) -> str:
    if not settings.feishu_webhook_url:
        return "skipped"
    title = (
        f"AI Infra 观察池简报 ({edition.edition_date})"
        if edition.is_quiet_day
        else f"AI Infra 每日增量嗅探快报 ({edition.edition_date}) · {len(edition.items)} 条"
    )
    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {"title": {"tag": "plain_text", "content": title}},
            "elements": [
                {"tag": "markdown", "content": render_daily_archive(edition)[:3800]},
            ],
        },
    }
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(settings.feishu_webhook_url, json=payload)
        resp.raise_for_status()
    return "sent"


def send_telegram_webhook(settings: Settings, edition: DailyRadarEdition) -> str:
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return "skipped"
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    payload = {
        "chat_id": settings.telegram_chat_id,
        "text": render_daily_archive(edition)[:4000],
        "disable_web_page_preview": True,
    }
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
    return "sent"


def send_discord_webhook(settings: Settings, edition: DailyRadarEdition) -> str:
    if not settings.discord_webhook_url:
        return "skipped"
    payload = {"content": render_daily_archive(edition)[:1950]}
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(settings.discord_webhook_url, json=payload)
        resp.raise_for_status()
    return "sent"


def dispatch_notifications(
    settings: Settings,
    edition: DailyRadarEdition,
    rolling_top5: dict[PrimaryPillar, list[RadarItem]],
) -> dict[str, str]:
    """Dispatch daily report to all configured channels with per-channel fault isolation."""
    results: dict[str, str] = {}
    channels = (
        ("email", lambda: send_email_digest(settings, edition, rolling_top5)),
        ("feishu", lambda: send_feishu_webhook(settings, edition)),
        ("telegram", lambda: send_telegram_webhook(settings, edition)),
        ("discord", lambda: send_discord_webhook(settings, edition)),
    )
    for name, fn in channels:
        try:
            results[name] = fn()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Notification channel %s failed (isolated): %s", name, exc)
            results[name] = f"failed: {type(exc).__name__}"
    return results
