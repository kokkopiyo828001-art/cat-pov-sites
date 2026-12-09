"""Run one isolated, browser-based Muse chat smoke test.

The Playwright profile is stored outside the repository so login state and
cookies are not committed with the project.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit


MUSE_URL = "https://muse.ai/"
NEW_CHAT_NAME = re.compile(
    r"(new\s+(side\s+)?chat|new\s+(conversation|message|task|goal)|"
    r"start\s+(a\s+)?(new\s+)?"
    r"(chat|conversation|task|goal)|compose|新しい(会話|チャット)|"
    r"新しいサイドチャット|新規(会話|チャット))",
    re.IGNORECASE,
)
COMPOSER_NAME = re.compile(
    r"(message|ask|chat|prompt|メッセージ|質問|入力)", re.IGNORECASE
)
SEND_NAME = re.compile(r"^(send|send message|submit|送信|送る)$", re.IGNORECASE)
STOP_NAME = re.compile(r"\b(stop|cancel)\b|停止|中止", re.IGNORECASE)
YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
JSON_DECODER = json.JSONDecoder()


class SmokeTestFailure(Exception):
    def __init__(self, stage: str, message: str) -> None:
        super().__init__(message)
        self.stage = stage


@dataclass(frozen=True)
class VideoIdentity:
    platform: str
    video_id: str


def extract_video_identity(url: str) -> VideoIdentity:
    candidate = url.strip().strip("<>")
    parsed = urlsplit(candidate)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("元動画URLはHTTPSのYouTubeまたはTikTok URLにしてください。")
    if parsed.username or parsed.password:
        raise ValueError("認証情報を含むURLは受け付けません。")

    host = parsed.hostname.lower().rstrip(".")
    path_parts = [part for part in parsed.path.split("/") if part]

    if host == "youtu.be" or host.endswith(".youtu.be"):
        video_id = path_parts[0] if path_parts else ""
        if not YOUTUBE_ID.fullmatch(video_id):
            raise ValueError("YouTube URLから動画IDを確認できません。")
        return VideoIdentity("YouTube", video_id)

    if host == "youtube.com" or host.endswith(".youtube.com"):
        if parsed.path.rstrip("/") == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        elif len(path_parts) >= 2 and path_parts[0] in {
            "shorts",
            "embed",
            "live",
            "v",
        }:
            video_id = path_parts[1]
        else:
            video_id = ""
        if not YOUTUBE_ID.fullmatch(video_id):
            raise ValueError("YouTube URLから動画IDを確認できません。")
        return VideoIdentity("YouTube", video_id)

    if host == "tiktok.com" or host.endswith(".tiktok.com"):
        match = re.search(r"/video/([0-9]+)(?:/|$)", parsed.path)
        if not match:
            raise ValueError("TikTok URLに動画IDがありません（短縮URLには未対応です）。")
        return VideoIdentity("TikTok", match.group(1))

    raise ValueError("対応URLはYouTubeとTikTokのみです。")


def json_objects_in(text: str) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    for position, character in enumerate(text):
        if character != "{":
            continue
        try:
            value, _ = JSON_DECODER.raw_decode(text, position)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            objects.append(value)
    return objects


def latest_object_with_fields(
    text: str, required_fields: set[str]
) -> dict[str, Any] | None:
    for value in reversed(json_objects_in(text)):
        if all(isinstance(value.get(key), str) and value[key].strip() for key in required_fields):
            return value
    return None


def profile_directory() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return root / "CatPOV" / "MuseChatSmoke" / "chromium-profile"


def login_gate_is_visible(page: Any) -> bool:
    text = page.locator("body").inner_text(timeout=10_000)
    return bool(
        re.search(r"log in or create an account|mobile number or email", text, re.I)
    )


def has_new_chat_control(page: Any) -> bool:
    for role in ("button", "link"):
        controls = page.get_by_role(role, name=NEW_CHAT_NAME)
        for index in range(controls.count()):
            control = controls.nth(index)
            if control.is_visible() and control.is_enabled():
                return True
    return False


def visible_new_chat_labels(page: Any) -> list[str]:
    labels: list[str] = []
    buttons = page.get_by_role("button")
    for index in range(buttons.count()):
        button = buttons.nth(index)
        if not button.is_visible():
            continue
        label = " ".join(
            value.strip()
            for value in (
                button.get_attribute("aria-label") or "",
                button.get_attribute("title") or "",
                button.inner_text(timeout=1_000) or "",
            )
            if value and value.strip()
        )
        if label and NEW_CHAT_NAME.search(label) and label not in labels:
            labels.append(label[:100])
        if len(labels) >= 30:
            break
    return labels


def wait_for_muse_ready(page: Any, timeout_seconds: int = 60) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if login_gate_is_visible(page):
            return False
        if has_new_chat_control(page):
            return True
        page.wait_for_timeout(500)
    raise SmokeTestFailure(
        "Museを開く",
        "Museのログイン画面または新しい会話の操作が表示されませんでした。"
        f" title={page.title()!r}, url={page.url!r}, "
        f"new_chat_controls={visible_new_chat_labels(page)!r}",
    )


def wait_for_initial_login(page: Any, timeout_seconds: int = 300) -> None:
    print(
        "開いたMuseブラウザーでログインしてください。"
        "ログインが完了するとテストを自動で続行します。"
    )
    deadline = time.monotonic() + timeout_seconds
    while login_gate_is_visible(page) and time.monotonic() < deadline:
        page.wait_for_timeout(1_000)
    if login_gate_is_visible(page):
        raise SmokeTestFailure(
            "初回ログイン",
            "5分以内にログイン画面が閉じませんでした。",
        )


def find_composer(page: Any) -> Any | None:
    textboxes = page.get_by_role("textbox")
    labeled: list[Any] = []
    for index in range(textboxes.count()):
        item = textboxes.nth(index)
        if not item.is_visible() or not item.is_enabled():
            continue
        label = " ".join(
            value or ""
            for value in (
                item.get_attribute("aria-label"),
                item.get_attribute("placeholder"),
                item.get_attribute("data-placeholder"),
            )
        )
        if COMPOSER_NAME.search(label):
            labeled.append(item)
    if labeled:
        return labeled[-1]

    textareas = page.locator("textarea")
    for index in range(textareas.count() - 1, -1, -1):
        item = textareas.nth(index)
        if item.is_visible() and item.is_enabled():
            return item

    for index in range(textboxes.count() - 1, -1, -1):
        item = textboxes.nth(index)
        if item.is_visible() and item.is_enabled():
            return item
    return None


def wait_for_composer(page: Any, timeout_seconds: int = 30) -> Any:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        composer = find_composer(page)
        if composer is not None:
            return composer
        page.wait_for_timeout(500)
    raise SmokeTestFailure(
        "テスト会話の準備",
        "メッセージ入力欄が見つかりません。Museの画面が表示されているか確認してください。",
    )


def start_new_test_conversation(page: Any) -> None:
    for role in ("button", "link"):
        controls = page.get_by_role(role, name=NEW_CHAT_NAME)
        for index in range(controls.count()):
            control = controls.nth(index)
            if control.is_visible() and control.is_enabled():
                control.click(timeout=10_000)
                wait_for_composer(page)
                return
    raise SmokeTestFailure(
        "テスト会話の作成",
        "「New chat／新しいサイドチャット」操作が見つかりません。"
        "通常の会話は選択せず、"
        "Museの画面表示と言語設定を確認してください。"
        f" 現在のページ: {page.url}",
    )


def click_send_or_enter(page: Any, composer: Any) -> None:
    buttons = page.get_by_role("button", name=SEND_NAME)
    for index in range(buttons.count()):
        button = buttons.nth(index)
        if button.is_visible() and button.is_enabled():
            button.click(timeout=10_000)
            return
    composer.press("Enter")


def generation_is_active(page: Any) -> bool:
    controls = page.get_by_role("button", name=STOP_NAME)
    for index in range(controls.count()):
        if controls.nth(index).is_visible():
            return True
    return False


def wait_for_json_response(
    page: Any,
    required_fields: set[str],
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_seconds
    previous_text: str | None = None
    stable_since = time.monotonic()
    latest: dict[str, Any] | None = None

    while time.monotonic() < deadline:
        text = page.locator("body").inner_text(timeout=10_000)
        candidate = latest_object_with_fields(text, required_fields)
        now = time.monotonic()
        if text != previous_text:
            previous_text = text
            stable_since = now
        if candidate is not None:
            latest = candidate
            if now - stable_since >= 3 and not generation_is_active(page):
                return latest
        page.wait_for_timeout(750)

    if latest is None:
        raise SmokeTestFailure(
            "Muse回答の取得",
            "時間内に必要な項目を含むJSON回答が見つかりませんでした。",
        )
    raise SmokeTestFailure(
        "Muse回答の完了待ち",
        "JSON回答は見つかりましたが、回答の完了を確認できませんでした。",
    )


def send_prompt(page: Any, prompt: str) -> None:
    composer = wait_for_composer(page)
    composer.fill(prompt)
    click_send_or_enter(page, composer)


def first_prompt() -> str:
    return (
        "この会話は1件だけの自動テストです。猫にカメラを物理的に装着し、"
        "猫の視点で撮影した公開動画を1件だけ探してください。人が猫を撮影する"
        "紹介映像や施設案内は対象外です。"
        "タイトルと元動画URLを、説明文を付けずにJSONオブジェクトで返してください。"
        "キーは title と url にしてください。URLは動画そのもののYouTubeまたは"
        "TikTokのHTTPSページにしてください。推測でURLを作らないでください。"
    )


def second_prompt(url: str) -> str:
    return (
        "先ほどの動画について確認してください。\n"
        f"元動画URL: {url}\n"
        "猫にカメラを装着した撮影か、確認できる根拠があるかを答えてください。"
        "yesは装着を示す明確な根拠がある場合だけ、noは人が撮影している等の"
        "別の撮影方法を確認できる場合だけにしてください。記載が見つからないだけ"
        "なら推測せず unknown としてください。"
        "説明文を付けず、JSONオブジェクトで返してください。キーは title、url、"
        "camera_mounting（yes / no / unknown のいずれか）、evidence にしてください。"
        "urlは同じ動画の元動画URLを含めてください。"
    )


def is_confirmed_cat_pov(camera_mounting: str) -> bool:
    return camera_mounting.strip().lower() == "yes"


def report_failure(stage: str, message: str) -> int:
    print(f"\nMuse自動テスト失敗 — 停止段階: {stage}")
    print(f"理由: {message}")
    return 1


def run() -> int:
    try:
        playwright_api = importlib.import_module("playwright.sync_api")
    except ModuleNotFoundError as exc:
        if exc.name == "playwright":
            return report_failure(
                "事前準備",
                "Playwrightがありません。案内されたrequirementsファイルをインストールしてください。",
            )
        raise

    stage = "ブラウザー起動"
    try:
        with playwright_api.sync_playwright() as playwright:
            context = playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_directory()),
                headless=False,
            )
            page = context.pages[0] if context.pages else context.new_page()
            stage = "Museを開く"
            page.goto(MUSE_URL, wait_until="domcontentloaded", timeout=60_000)

            stage = "初回ログイン"
            login_required = not wait_for_muse_ready(page)
            if login_required:
                wait_for_initial_login(page)

            stage = "テスト会話の作成"
            start_new_test_conversation(page)

            stage = "1回目の検索"
            print("1/2: 猫目線動画を1件検索しています…")
            send_prompt(page, first_prompt())
            first = wait_for_json_response(page, {"title", "url"})
            title = first["title"].strip()
            first_url = first["url"].strip()
            try:
                first_identity = extract_video_identity(first_url)
            except ValueError as exc:
                raise SmokeTestFailure("1回目のURL検証", str(exc)) from exc

            stage = "カメラ装着の再質問"
            print("2/2: 同じ会話でカメラ装着の根拠を確認しています…")
            send_prompt(page, second_prompt(first_url))
            second = wait_for_json_response(
                page,
                {"title", "url", "camera_mounting", "evidence"},
            )
            second_url = second["url"].strip()
            try:
                second_identity = extract_video_identity(second_url)
            except ValueError as exc:
                raise SmokeTestFailure("2回目のURL検証", str(exc)) from exc

            stage = "同一動画IDの確認"
            if first_identity != second_identity:
                raise SmokeTestFailure(
                    stage,
                    f"1回目は{first_identity.platform}:{first_identity.video_id}、"
                    f"2回目は{second_identity.platform}:{second_identity.video_id}でした。",
                )

            status = second["camera_mounting"].strip().lower()
            status_labels = {
                "yes": "装着を確認できる",
                "no": "装着ではないと確認できる",
                "unknown": "根拠を確認できない",
            }
            if status not in status_labels:
                raise SmokeTestFailure(
                    "2回目の回答検証",
                    "camera_mounting が yes / no / unknown のいずれでもありません。",
                )
            evidence = second["evidence"].strip()
            if not is_confirmed_cat_pov(status):
                return report_failure(
                    "猫目線動画の条件確認",
                    f"Museが選んだ動画は猫への装着撮影を確認できませんでした。"
                    f" 判定: {status_labels[status]} / タイトル: {title} / "
                    f"元動画URL: {first_url} / 同一動画ID: 一致 / 根拠: {evidence}",
                )

            print("\nMuse自動テスト成功")
            print(f"タイトル: {title}")
            print(f"元動画URL: {first_url}")
            print(f"猫へのカメラ装着: {status_labels[status]}")
            print(f"根拠: {evidence}")
            print(
                f"同一動画ID: 一致（{first_identity.platform}:{first_identity.video_id}）"
            )
            print("videos.jsonには書き込んでいません。")
            return 0
    except SmokeTestFailure as exc:
        return report_failure(exc.stage, str(exc))
    except playwright_api.Error as exc:
        return report_failure(stage, str(exc))
    except OSError as exc:
        return report_failure(stage, str(exc))
    except (EOFError, KeyboardInterrupt):
        return report_failure(stage, "ユーザー操作により中断されました。")


if __name__ == "__main__":
    sys.exit(run())
