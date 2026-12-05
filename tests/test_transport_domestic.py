"""providers.transport: Codal and TSETMC reached with a VPN on (2026-12-05).

Happ's tunnel owns the default route and refuses DNS outside it. An Iranian
host is therefore tried from the physical adapter FIRST, its address comes
from the last good answer when the resolver fails or answers with a
tunnel-only fake, and an unreachable verdict is retried after a minute
rather than kept for the life of the process.
"""

import json
import os
import shutil
import socket
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import settings  # noqa: E402
from providers import transport  # noqa: E402


class DomesticTests(unittest.TestCase):

    def test_iranian_hosts(self):
        for host in ("search.codal.ir", "codal.ir", "cdn.tsetmc.com",
                     "tsetmc.com", "X.IR."):
            self.assertTrue(transport.is_domestic(host), host)
        for host in ("example.com", "tsetmc.com.example.org", "notir", "", None):
            self.assertFalse(transport.is_domestic(host), host)


class DnsFallbackTests(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "dns_cache.json")
        self.patches = [mock.patch.object(transport, "dns_cache_path",
                                          return_value=self.path)]
        for p in self.patches:
            p.start()
        transport._dns_memo.update(path=None, value=None)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        transport._dns_memo.update(path=None, value=None)
        shutil.rmtree(self.dir, True)

    def seed(self, host, addresses):
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump({host: {"addresses": addresses, "at": 0}}, handle)
        transport._dns_memo.update(path=None, value=None)

    def test_a_failed_lookup_answers_from_the_last_good_one(self):
        self.seed("search.codal.ir", ["185.1.2.3"])
        with mock.patch.object(transport, "_system_getaddrinfo",
                               side_effect=socket.gaierror("no dns")):
            got = transport._getaddrinfo("search.codal.ir", 443)
        self.assertEqual(got[0][0], socket.AF_INET)
        self.assertEqual(got[0][4], ("185.1.2.3", 443))

    def test_a_fake_tunnel_address_is_replaced(self):
        self.seed("codal.ir", ["185.1.2.3"])
        fake = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("198.18.0.7", 443))]
        with mock.patch.object(transport, "_system_getaddrinfo", return_value=fake):
            got = transport._getaddrinfo("codal.ir", "https")
        self.assertEqual(got[0][4][0], "185.1.2.3")

    def test_a_good_answer_is_kept_for_later(self):
        answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("185.9.8.7", 443))]
        with mock.patch.object(transport, "_system_getaddrinfo", return_value=answer):
            self.assertEqual(transport._getaddrinfo("cdn.tsetmc.com", 443), answer)
        transport._dns_memo.update(path=None, value=None)
        self.assertEqual(transport.known_addresses("cdn.tsetmc.com"), ["185.9.8.7"])

    def test_a_foreign_name_is_never_answered_from_the_cache(self):
        self.seed("example.com", ["185.1.2.3"])
        with mock.patch.object(transport, "_system_getaddrinfo",
                               side_effect=socket.gaierror("no dns")):
            with self.assertRaises(socket.gaierror):
                transport._getaddrinfo("example.com", 443)

    def test_nothing_known_still_fails(self):
        with mock.patch.object(transport, "_system_getaddrinfo",
                               side_effect=socket.gaierror("no dns")):
            with self.assertRaises(socket.gaierror):
                transport._getaddrinfo("unknown.codal.ir", 443)


class DomesticFirstTests(unittest.TestCase):

    def setUp(self):
        self.saved = settings.BIND_SOURCE_IP
        settings.BIND_SOURCE_IP = "auto"
        transport.reset_bind_cache()

    def tearDown(self):
        settings.BIND_SOURCE_IP = self.saved
        transport.reset_bind_cache()

    def test_an_iranian_host_goes_out_of_the_physical_adapter_first(self):
        tried = []

        def reaches(host, port, source):
            tried.append(source)
            return source == "10.0.0.5"

        with mock.patch.object(transport, "domestic_addresses", return_value=["10.0.0.5"]), \
                mock.patch.object(transport, "_reaches", side_effect=reaches):
            self.assertEqual(transport.discover_source_ip("search.codal.ir"), "10.0.0.5")
        self.assertEqual(tried, ["10.0.0.5"])        # the tunnel never asked

    def test_a_foreign_host_keeps_the_default_route(self):
        with mock.patch.object(transport, "domestic_addresses") as domestic, \
                mock.patch.object(transport, "_reaches", return_value=True):
            self.assertIsNone(transport.discover_source_ip("example.com"))
        domestic.assert_not_called()

    def test_unreachable_is_retried_after_a_minute(self):
        clock = [5000.0]
        with mock.patch.object(transport, "domestic_addresses", return_value=["10.0.0.5"]), \
                mock.patch.object(transport, "local_addresses", return_value=[]), \
                mock.patch.object(transport, "_reaches", return_value=False) as reaches, \
                mock.patch.object(transport.time, "monotonic", side_effect=lambda: clock[0]):
            self.assertIsNone(transport.discover_source_ip("codal.ir"))
            asked = reaches.call_count
            self.assertIsNone(transport.discover_source_ip("codal.ir"))
            self.assertEqual(reaches.call_count, asked)          # cached
            clock[0] += transport.UNREACHABLE_RETRY_SECONDS + 1
            reaches.return_value = True
            self.assertEqual(transport.discover_source_ip("codal.ir"), "10.0.0.5")


if __name__ == "__main__":
    unittest.main()
