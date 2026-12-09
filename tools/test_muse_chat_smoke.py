import unittest

from tools.muse_chat_smoke import (
    NEW_CHAT_NAME,
    VideoIdentity,
    extract_video_identity,
    is_confirmed_cat_pov,
    json_objects_in,
    latest_object_with_fields,
)


class NewTestConversationControlTests(unittest.TestCase):
    def test_matches_muse_side_chat_button_without_matching_existing_chat_titles(self):
        self.assertRegex("新しいサイドチャット", NEW_CHAT_NAME)
        self.assertRegex("New side chat", NEW_CHAT_NAME)
        self.assertNotRegex("一人称視点の猫動画を30件収集", NEW_CHAT_NAME)


class CatPovResultTests(unittest.TestCase):
    def test_only_confirmed_camera_mounting_passes_the_content_check(self):
        self.assertTrue(is_confirmed_cat_pov("yes"))
        self.assertFalse(is_confirmed_cat_pov("no"))
        self.assertFalse(is_confirmed_cat_pov("unknown"))


class ExtractVideoIdentityTests(unittest.TestCase):
    def test_youtube_watch_and_shorts_urls_have_the_same_identity(self):
        watch = extract_video_identity(
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ&feature=share"
        )
        shorts = extract_video_identity(
            "https://youtube.com/shorts/dQw4w9WgXcQ"
        )
        self.assertEqual(watch, VideoIdentity("YouTube", "dQw4w9WgXcQ"))
        self.assertEqual(watch, shorts)

    def test_tiktok_video_url_extracts_numeric_id(self):
        identity = extract_video_identity(
            "https://www.tiktok.com/@cats/video/7341234567890123456"
        )
        self.assertEqual(identity, VideoIdentity("TikTok", "7341234567890123456"))

    def test_rejects_non_https_and_untrusted_hosts(self):
        for url in (
            "http://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtube.com.example.org/watch?v=dQw4w9WgXcQ",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                extract_video_identity(url)

    def test_short_tiktok_links_are_rejected_without_an_id(self):
        with self.assertRaisesRegex(ValueError, "短縮URL"):
            extract_video_identity("https://vm.tiktok.com/ZM123456/")


class JsonResponseTests(unittest.TestCase):
    def test_extracts_json_from_markdown_and_surrounding_text(self):
        text = (
            "回答はこちらです。\n```json\n"
            '{"title":"Cat POV","url":"https://youtu.be/dQw4w9WgXcQ"}'
            "\n```\n"
        )
        result = latest_object_with_fields(text, {"title", "url"})
        self.assertEqual(result["title"], "Cat POV")

    def test_selects_latest_object_matching_the_required_fields(self):
        text = (
            '{"title":"First","url":"https://youtu.be/dQw4w9WgXcQ"} '
            '{"title":"Second","url":"https://youtu.be/dQw4w9WgXcQ",'
            '"camera_mounting":"unknown","evidence":"No reliable evidence."}'
        )
        result = latest_object_with_fields(
            text, {"title", "url", "camera_mounting", "evidence"}
        )
        self.assertEqual(result["title"], "Second")
        self.assertEqual(len(json_objects_in(text)), 2)


if __name__ == "__main__":
    unittest.main()
