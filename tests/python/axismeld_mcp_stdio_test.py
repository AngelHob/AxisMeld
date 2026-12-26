# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Run with the standalone MCP SDK interpreter and -I. No Blender needed."""

import asyncio
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/mcp_stdio.py'
spec = importlib.util.spec_from_file_location('mcp_stdio', SCRIPT)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class TestStdio(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'session.json'
        self.record = dict(version=1, instance='e' * 32, token='f' * 64, port=61234)
        self.write()

    def write(self, **changes):
        with os.fdopen(os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as out:
            out.write(bridge._encode(self.record | changes))

    def test_cli(self):
        stderr, stdout = io.StringIO(), io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(stdout):
            for args in ([], ['--session', 'relative'], ['--session', str(self.path), '--http'],
                         ['--host', 'example.org'], ['--session', str(self.path) + 'missing']):
                self.assertEqual(bridge.main(args), 2)
        self.assertEqual(stdout.getvalue(), '')
        self.assertNotIn(str(self.path), stderr.getvalue())
        self.assertNotIn(self.record['token'], stderr.getvalue())

    def test_records(self):
        for changes in (dict(version=True), dict(version=2), dict(port=True), dict(port=65536), dict(port=0),
                        dict(instance='a' * 31), dict(token='B' * 64), dict(host='::1')):
            self.write(**changes)
            with self.assertRaises(ValueError):
                bridge._Client(self.path)
        for bad in (b'{}', b'[]', b'\xff', b' ' * 4096 + bridge._encode(self.record),
                    b'{"version":1,' + bridge._encode(self.record)[1:]):
            self.path.write_bytes(bad)
            with self.assertRaises(ValueError):
                bridge._Client(self.path)

    def test_private(self):
        bridge._Client(self.path)
        if os.name == 'nt':
            with patch.object(bridge, '_windows_private', side_effect=[True, False]):
                with self.assertRaises(ValueError):
                    bridge._Client(self.path)
        else:
            self.path.chmod(0o644)
            with self.assertRaises(ValueError):
                bridge._Client(self.path)
        (self.path.parent / 'copy').hardlink_to(self.path)
        with self.assertRaises(ValueError):
            bridge._Client(self.path)

    def test_pinned(self):
        with patch.object(bridge, '_exchange') as exchange:
            for changes in (dict(instance='d' * 32), dict(port=61235), dict(token='a' * 64)):
                self.write()
                client = bridge._Client(self.path)
                self.write(**changes)
                self.assertEqual(client.call('scene')['error']['kind'], 'SessionError')
            self.write()
            client = bridge._Client(self.path)
            self.path.rename(self.path.with_suffix('.old'))
            self.write()
            self.assertEqual(client.call('scene')['error']['kind'], 'SessionError')
            self.path.unlink()
            self.assertEqual(client.call('scene')['error']['kind'], 'SessionError')
            exchange.assert_not_called()

    def test_invalid_requests(self):
        client = bridge._Client(self.path)
        with patch.object(bridge, '_exchange') as exchange:
            for params in (dict(area=False), dict(area=-1), dict(value=float('nan')),
                           dict(code='x' * bridge._REQUEST_MAX), dict(value='\ud800')):
                self.assertEqual(client.call('set', **params)['error']['kind'], 'ValueError')
            exchange.assert_not_called()

    def test_transport(self):
        client = bridge._Client(self.path)
        header = dict(version=1, instance=self.record['instance'], id='c' * 32)
        valid = dict(header, status='ok', result=True)
        packet = bridge._encode(valid) + b'\0'
        with patch.object(bridge.secrets, 'token_hex', return_value=header['id']):
            for chunks in ([packet[:9], packet[9:]], [packet[:-1], b''], [packet + b'2'], [b'\xff\0'],
                           [TimeoutError(str(self.path))], [b'{}\0'], [b'{}' * 512, b'']):
                with patch.object(bridge.socket, 'socket') as create, patch.object(bridge, '_RESPONSE_MAX', 1024):
                    sock = create.return_value.__enter__.return_value
                    sock.recv.side_effect = chunks
                    reply = client.call('operator', path='bpy.ops.mesh.select_all')
                    create.assert_called_once_with(socket.AF_INET, socket.SOCK_STREAM)
                    sock.connect.assert_called_once_with(('127.0.0.1', self.record['port']))
                    sock.sendall.assert_called_once()
                    if len(chunks) == 2 and chunks[-1]:
                        self.assertEqual(reply, valid)
                    else:
                        self.assertEqual(reply['error']['kind'], 'TransportError')
                        self.assertNotIn(str(self.path), str(reply))
            for changes in (dict(version=True), dict(instance='a' * 32), dict(id='d' * 32), dict(status='error'),
                            dict(result={'hidden': [self.record['token']]}), dict(result=self.path.as_posix()),
                            dict(result=str(self.path)), dict(result=float('inf')), dict(extra=0)):
                with patch.object(bridge, '_exchange', return_value=valid | changes) as exchange:
                    self.assertEqual(client.call('scene')['error']['kind'], 'TransportError')
                    exchange.assert_called_once()

    @unittest.skipUnless(importlib.util.find_spec('mcp'), 'Standalone MCP SDK required')
    def test_stdio(self):
        asyncio.run(asyncio.wait_for(self.round_trip(), 30))

    async def round_trip(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        received, sent = [], []

        async def host(reader, writer):
            try:
                request = json.loads((await reader.readuntil(b'\0'))[:-1])
                received.append(request)
                header = {key: request[key] for key in ('version', 'instance', 'id')}
                if request['action'] == 'python':
                    reply = dict(header, status='error', error=dict(kind='PermissionError', message='Denied'))
                else:
                    reply = dict(header, status='ok', result={'count': len(received)})
                sent.append(reply)
                writer.write(bridge._encode(reply) + b'\0')
                await writer.drain()
            finally:
                writer.close()

        cases = [
            ('session', {}), ('scene', {'area': 0}),
            ('catalog', dict(category='types', prefix='Object', offset=1, limit=3)),
            ('describe', dict(path='bpy.types.Object', member='name')),
            ('poll', dict(path='bpy.ops.mesh.select_all')),
            ('operator', dict(path='bpy.ops.mesh.select_all', kwargs={'action': 'SELECT'},
                              execution='EXEC_DEFAULT', undo=False, area=1)),
            ('get', dict(path='bpy.data.objects', offset=0, limit=1)),
            ('set', dict(path='bpy.context.object.name', value='null')),
            ('set', dict(path='bpy.context.object.parent', value=None)),
            ('set', dict(path='bpy.context.tool_settings.snap_elements', value=['VERTEX', 'EDGE'])),
            ('set', dict(path='bpy.context.scene.camera', value={'$rna': 'bpy.context.active_object'})),
            ('method', dict(path='bpy.data.objects.new',
                            args=['New', {'$rna': 'bpy.context.active_object.data'}])),
            ('method', dict(path='bpy.context.object.select_set', args=[True], kwargs={})),
            ('python', dict(code='pass')),
        ]
        async with await asyncio.start_server(host, '127.0.0.1', 0) as endpoint:
            self.write(port=endpoint.sockets[0].getsockname()[1])
            config = StdioServerParameters(command=sys.executable, args=['-I', str(SCRIPT), '--session', str(self.path)])
            async with stdio_client(config) as streams, ClientSession(*streams) as client:
                await client.initialize()
                tools = (await client.list_tools()).tools
                self.assertEqual({tool.name for tool in tools}, {'axismeld_' + name for name, _ in cases})
                for index, (name, params) in enumerate(cases):
                    response = await client.call_tool('axismeld_' + name, params)
                    self.assertFalse(response.isError, response.content)
                    self.assertEqual(response.structuredContent, sent[index])
                    request = received[index]
                    self.assertRegex(request['id'], r'^[a-f0-9]{32}$')
                    self.assertEqual(request, dict(version=1, instance=self.record['instance'],
                                                   token=self.record['token'], id=request['id'],
                                                   action=name, params=params))
                for bad in (dict(area=True), dict(host='invalid'), dict(area='0'), dict(token='invalid')):
                    self.assertTrue((await client.call_tool('axismeld_scene', bad)).isError)
                self.assertEqual(len(received), len(cases))
                self.assertEqual(len({request['id'] for request in received}), len(cases))


if __name__ == '__main__':
    unittest.main()
