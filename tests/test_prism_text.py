import unittest

from litebot_utils.prism_text import CODECS, execute, needs_reply


class PrismTests(unittest.TestCase):
    def test_forward_examples(self):
        for name, args, expected in (
            ("caesar", "3 Hello, 世界!", "Khoor, 世界!"),
            ("vigenere", "LEMON Attack at Dawn!", "Lxfopv ef Rnhr!"),
            ("atbash", "Abc-Z", "Zyx-A"),
            ("railfence", "3 WEAREDISCOVEREDFLEEATONCE", "WECRLTEERDSOEEFEAOCAIVDEN"),
            ("bacon", "ABZ", "AAAAA AAAAB BBAAB"),
            ("polybius", "aIJz", "11 24 24 55"),
            ("affine", "5 8 AFFINECIPHER", "IHHWVCSWFRCP"),
            (
                "playfair",
                "PLAYFAIREXAMPLE HIDE THE GOLD IN THE TREE STUMP",
                "BMODZBXDNABEKUDMUIXMMOUVIF",
            ),
            ("playfair", "ABC XX", "VSVS"),
        ):
            with self.subTest(name=name):
                assert execute(name, args) == expected

    def test_codecs(self):
        assert execute("base58", "encode Hello World") == "JxF12TrwUP45BMd"
        assert execute("base62", "encode A") == "13"
        assert execute("base32hex", "decode cpng") == "fo"
        assert execute("ascii85", "encode hello") == "BOu!rDZ"
        for name in CODECS:
            if name == "morse":
                continue
            for text in ("你好🙂", "\0\0abc", "\0\0\0\0"):
                with self.subTest(name=name, text=text):
                    encoded = execute(name, "encode " + text)
                    assert execute(name, "decode " + encoded) == text

    def test_morse(self):
        code = "... --- ... / .---- ..---"
        assert execute("morse", "encode sos 12") == code
        assert execute("morse", "decode " + code) == "SOS 12"

    def test_bytes(self):
        assert execute("charset", "encode gbk 中文") == "d6 d0 ce c4"
        assert execute("charset", "decode utf-16le 41 00") == "A"
        assert execute("endian", "01 02") == "大端: 258\n小端: 513\n逆序: 02 01"
        assert (
            execute("bytes", "中") == "UTF-8 (3 bytes)\nHEX: e4 b8 ad\nDEC: 228 184 173"
        )

    def test_invalid(self):
        for name, args in (
            ("caesar", "decode ABC"),
            ("affine", "2 3 hello"),
            ("playfair", "123 ABC"),
            ("vigenere", "中文 ABC"),
            ("railfence", "1 ABC"),
            ("polybius", "中文"),
            ("base58", "decode 0"),
            ("base62", "decode ?"),
            ("ascii85", "decode !"),
            ("base85", "decode 0"),
            ("base32hex", "decode ?"),
            ("morse", "decode ???"),
            ("charset", "decode unicode_escape ff"),
            ("charset", "decode utf-8 ff"),
            ("bytes", ""),
            ("endian", "00" * 17),
            ("base58", "encrypt abc"),
        ):
            with self.subTest(name=name, args=args):
                assert "用法" in execute(name, args)

    def test_reply(self):
        assert needs_reply("affine", "5 8")
        assert not needs_reply("affine", "5")
        assert not needs_reply("caesar", "3 ABC")
        assert execute("affine", "5 8", "ABC") == "INS"
        assert execute("caesar", "3 ABC", "ignore") == "DEF"
        assert execute("atbash", "", "Abc\nX") == "Zyx\nC"
        assert execute("charset", "encode ascii", " A ") == "20 41 20"

    def test_limits(self):
        assert "输入过长" in execute("caesar", "3", "abc", max_input=4)
        assert "输入过长" in execute("base62", "encode " + "中" * 1500)
        assert "输入过长" in execute("bytes", "a" * 4097)
        assert "输出过长" in execute("bacon", "ABC", max_output=10)
