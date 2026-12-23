# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
import socket
import tempfile
from unittest.mock import patch

from axismeld import mcp_bridge as bridge


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)
        self.calls = []
        self.server = bridge.Session(self.record, directory=self.workspace.name)
        self.addCleanup(self.server.close)
        self.path = self.server.ticket
        self.info = json.loads(self.path.read_bytes())
        self.info.pop('port')

    def record(self, action, params):
        self.calls.append((action, params))
        if action == 'probe':
            raise PermissionError('Requires editing')
        return {'count': len(self.calls)}

    def packet(self, **extra):
        request = dict(self.info, id='a' * 32, action='scene', params={})
        request.update(extra)
        return json.dumps(request).encode() + b'\0'

    def connect(self):
        sock = socket.create_connection(('127.0.0.1', self.server.port), timeout=1)
        self.addCleanup(sock.close)
        return sock

    def receive(self, sock):
        data = bytearray()
        sock.setblocking(False)
        for _ in range(1000):
            self.server.poll()
            try:
                chunk = sock.recv(4096)
            except BlockingIOError:
                continue
            if not chunk or chunk.endswith(b'\0'):
                data.extend(chunk)
                break
            data.extend(chunk)
        return bytes(data)

    def test_partial_packet(self):
        sock = self.connect()
        data = self.packet()
        sock.sendall(data[:-1])
        self.server.poll()
        self.server.poll()
        self.assertFalse(self.calls)
        sock.sendall(data[-1:])
        response = json.loads(self.receive(sock).removesuffix(b'\0'))
        self.assertEqual(response['result'], {'count': 1})
        self.assertEqual(response['instance'], self.info['instance'])
        self.assertEqual(response['id'], 'a' * 32)
        self.assertEqual(self.calls, [('scene', {})])

    def test_only_finite_numbers_and_unicode_scalar_values_reach_the_scene(self):
        for packet in (self.packet(params={'n': 12345}).replace(b'12345', b'1e900'),
                       self.packet(params={'n': float('nan')}),
                       self.packet(params={'value': ['\udc00']})):
            with self.subTest(packet_size=len(packet)):
                sock = self.connect()
                sock.sendall(packet)
                self.assertEqual(self.receive(sock), b'')
        self.assertEqual(self.calls, [])
        sock = self.connect()
        sock.sendall(self.packet(params={'name': '几何\U0001f600', 'scale': 0.5}))
        self.assertEqual(json.loads(self.receive(sock)[:-1])['status'], 'ok')
        self.assertEqual(self.calls, [('scene', {'name': '几何\U0001f600', 'scale': 0.5})])

    def test_permissions_and_errors(self):
        sock = self.connect()
        sock.sendall(self.packet(action='probe'))
        response = json.loads(self.receive(sock)[:-1])
        self.assertEqual(response['error']['kind'], 'permission')
        self.assertNotIn(self.info['token'], str(response))

    def test_reject_wrong_instance_or_malformed_requests(self):
        for data in (self.packet(instance='0' * 32), self.packet(token='bogus'), self.packet(params=[]),
                     self.packet(id=''), self.packet(full=True), self.packet(version=2),
                     self.packet() + self.packet(), b'[]\0', b'\x80\0', b'{"type":"execute"}\0'):
            sock = self.connect()
            sock.sendall(data)
            self.assertNotIn(self.info['token'].encode(), self.receive(sock))
            self.assertEqual(self.calls, [])
            sock.close()

    def test_shutdown_revokes_partial_requests(self):
        sock = self.connect()
        sock.sendall(self.packet()[:-1])
        self.server.poll()
        self.server.close()
        self.server.close()
        self.assertFalse(self.server.poll())
        self.assertFalse(self.path.exists())
        self.assertFalse(self.path.parent.exists())
        self.assertEqual(self.calls, [])

    def test_limit_and_expiration(self):
        with patch.object(bridge, 'MAX_REQUEST', 32):
            sock = self.connect()
            sock.sendall(self.packet())
            try:
                reply = self.receive(sock)
            except ConnectionResetError:
                # Winsock resets a socket that closes with unread excess data.
                reply = b''
            self.assertEqual(reply, b'')
            self.assertFalse(self.calls)
        sock = self.connect()
        sock.sendall(self.packet()[:-1])
        self.server.poll()
        with patch.object(bridge, 'IDLE_SECONDS', -1):
            self.server.poll()
        self.assertFalse(self.calls)
        self.assertFalse(self.server.clients)

    def test_cleanup_if_ticket_creation_fails(self):
        with patch.object(bridge, '_write_ticket', side_effect=OSError('Unavailable')):
            with self.assertRaisesRegex(OSError, 'Unavailable'):
                bridge.Session(self.record, directory=self.workspace.name)
        self.assertEqual(list(Path(self.workspace.name).iterdir()), [self.path.parent])


if __name__ == '__main__':
    unittest.main()
