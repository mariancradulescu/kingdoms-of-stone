import io
import unittest
from tools.inspect_public_client_download import allowed,get_link,DownloadLink

class Response(io.BytesIO):
    def geturl(self):
        return "https://www.mediafire.com/file/test/Midnight.zip/file"

class FakeOpener:
    def __init__(self,body):
        self.body=body
    def open(self,*args,**kwargs):
        return Response(self.body)

class PublicClientInspectionTests(unittest.TestCase):
    def test_only_mediafire_https(self):
        self.assertTrue(allowed("https://download123.mediafire.com/x/Midnight.zip"))
        for url in ("http://mediafire.com/a","https://mediafire.com.example.org/a",
                    "https://user@mediafire.com/a","https://mediafire.com:81/a"):
            self.assertFalse(allowed(url))
    def test_unique_normal_button(self):
        url="https://download123.mediafire.com/x/Midnight.zip"
        body=f'<a id="downloadButton" href="{url}">Download</a>'.encode()
        self.assertEqual(get_link(FakeOpener(body)),url)
        for bad in (b"<html>login required</html>",body+b'<a id="downloadButton" href="https://mediafire.com/other/Midnight.zip">Other</a>',
                    b'<a id="downloadButton" href="https://example.org/Midnight.zip">Download</a>',
                    b'<a id="downloadButton" href="https://mediafire.com/other.exe">Download</a>'):
            with self.assertRaises(ValueError):
                get_link(FakeOpener(bad))
