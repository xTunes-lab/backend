from unittest import TestCase

from pydantic import BaseModel

from src.lib.utils.multilang_sorting import transliterate_text


class RomanizeTests(TestCase):
    def test_romanize(self):
        s = "中文한글かなカナABC"
        roman = transliterate_text(s).lower()
        self.assertEqual(roman, "zhongwenhangeulkanakanaabc")


class TestModel(BaseModel):
    __test__ = False
    data: bool


