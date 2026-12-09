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
    r"(new\s+(chat|conversation|message)|start\s+(a\s+)?(new\s+)?"
    r"(chat|conversation)|compose|新しい(会話|チャット)|新規(会話|チャット))",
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
        "「New chat／新しい会話」操作が見つかりません。通常の会話は選択せず、"
        "Museの画面表示と言語設定を確認してください。",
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
        "この会話は1件だけの自動テストです。猫にカメラを装着して撮影した、"
        "公開されている猫目線（cat POV）の動画を1件だけ探してください。"
        "タイトルと元動画URLを、説明文を付けずにJSONオブジェクトで返してください。"
        "キーは title と url にしてください。URLは動画そのもののYouTubeまたは"
        "TikTokのHTTPSページにしてください。推測でURLを作らないでください。"
    )


def second_prompt(url: str) -> str:
    return (
        "先ほどの動画について確認してください。\n"
        f"元動画URL: {url}\n"
        "猫にカメラを装着した撮影か、確認できる根拠があるかを答えてください。"
        "動画や信頼できる説明から確認できない場合は推測せず unknown としてください。"
        "説明文を付けず、JSONオブジェクトで返してください。キーは title、url、"
        "camera_mounting（yes / no / unknown のいずれか）、evidence にしてください。"
        "urlは同じ動画の元動画URLを含めてください。"
    )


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
    context = None
    cleanup_attempted = False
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
            if login_gate_is_visible(page):
                print(
                    "開いた専用ブラウザーでMuseにログインしてください。"
                    "ログイン後、会話一覧またはMuseの画面が表示されたら、"
                    "このPowerShellに戻ってEnterを押してください。"
                )
                input("ログイン待ち: ")
                page = context.pages[-1] if context.pages else page
                page.wait_for_timeout(1_000)
                if login_gate_is_visible(page):
                    raise SmokeTestFailure(
                        stage,
                        "ログイン画面のままです。ログイン完了後にEnterを押してください。",
                    )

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

            stage = "ブラウザー終了"
            cleanup_attempted = True
            context.close()
            context = None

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
    finally:
        if context is not None and not cleanup_attempted:
            try:
                context.close()
            except playwright_api.Error as exc:
                print(f"\nブラウザー終了時の追加エラー: {exc}")


if __name__ == "__main__":
    sys.exit(run())
