from unittest import TestCase

from src.lib.audio.library_manager import LibraryManager
from src.lib.entities.metadata import ExchangeMetaInfo


class LibraryTests(TestCase):
    def test_is_require_update(self):
        diff_info = ExchangeMetaInfo(id=1, title="hello", artists=[
                                     "adele"], album_name="hello")  # type: ignore
        diff_info2 = ExchangeMetaInfo(id=1, title="hello1", artists=[
            "adele"], album_name="hello")  # type: ignore
        old_info = ExchangeMetaInfo(id=1, title="hello", artists=[
                                    "adele"], album_name="hello", album_artist="adele")  # type: ignore

        is_update = ExchangeMetaInfo.is_require_update(diff_info, old_info)
        self.assertFalse(is_update)

        is_update2 = ExchangeMetaInfo.is_require_update(diff_info2, old_info)
        self.assertTrue(is_update2)
