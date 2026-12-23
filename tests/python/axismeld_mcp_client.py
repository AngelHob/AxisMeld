# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Invoke the packaged stdio endpoint through the official SDK, never import bpy here."""
import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def exercise(client, expected, access, report):
    counter = []

    async def call(name, *, error=None, **params):
        reply = await client.call_tool('axismeld_' + name, params)
        assert not reply.isError, (name, reply.content)
        response = reply.structuredContent
        assert response['status'] == ('error' if error else 'ok'), (name, response.get('error'))
        counter.append([name, error or 'ok'])
        if error:
            assert response['error']['kind'] == error and response['error']['message'], (name, response['error'])
            return
        return response['result']

    info = await call('session')
    assert info['access'] == access and info['version'] == expected['version']
    report.update(version=info['version'], blender=info['blender'], calls=counter)
    scene = await call('scene')
    active = 'bpy.context.active_object'
    assert scene['mode'] == 'OBJECT' and scene['active'] == expected['active']
    assert scene['selected'] == expected['selected'], scene
    operator = 'bpy.ops.object.axismeld_object_modeling_action'
    model = dict(path=operator, kwargs={'command': 'object.modeling_soften_edges'}, undo=True)
    method = dict(path='bpy.context.scene.axismeld_scaled_key_times', args=[[1, 1, 3, 1], 1, 2])
    if access == 'READ':
        for category in ('operators', 'types'):
            actual = []
            while True:
                page = await call('catalog', category=category, offset=len(actual), limit=1000)
                actual.extend(page['items'])
                if page['next_offset'] is None:
                    break
                assert page['next_offset'] == len(actual)
            assert actual == sorted(set(actual)) and page['total'] == len(actual)
            report[category] = {}
            for ours in (True, False):
                base = {s for s in expected[category] if ('axismeld' in s.lower()) == ours}
                found = {s for s in actual if ('axismeld' in s.lower()) == ours}
                entry = dict(count=len(found), missing=sorted(base - found), extra=sorted(found - base))
                report[category]['axismeld' if ours else 'other'] = entry
                assert base == found, entry
        for path in (operator, 'bpy.ops.mesh.subdivide', 'bpy.data', 'bpy.context'):
            description = await call('describe', path=path)
            assert description['properties'] and description['path'] == path
        await call('describe', path='bpy.ops.mesh.axismeld_not_registered_017', error='missing')
        await call('get', path='bpy.context.preferences', error='permission')
        await call('scene', area=99999, error='context')
        await call('operator', **model, error='permission')
        await call('poll', path=operator, error='permission')
        await call('method', **method, error='permission')
        await call('set', path=active + '.location', value=[7, 8, 9], error='permission')
        await call('python', code='result = 1', error='permission')
        assert (await call('get', path=active + '.data.polygons'))['total'] == 6
    elif access == 'EDIT':
        async def snapshot():
            edges = await call('get', path=active + '.data.edges')
            faces = await call('get', path=active + '.data.polygons')
            return [sum(edge['use_edge_sharp'] for edge in edges['value']),
                    sum(face['use_smooth'] for face in faces['value'])]

        assert await snapshot() == expected['before']
        await call('python', code='result = 1', error='permission')
        await call('method', **method, error='permission')
        await call('operator', path='bpy.ops.wm.save_mainfile', error='permission')
        await call('operator', path=operator, kwargs={'command': 'object.modeling_extrude'}, error='permission')
        assert (await call('poll', path=operator))['allowed']
        assert not (await call('poll', path='bpy.ops.mesh.subdivide'))['allowed']
        await call('operator', path='bpy.ops.mesh.subdivide', error='context')
        result = await call('operator', **model)
        report['soften'] = {'state': result['state'], 'counts': await snapshot()}
        assert report['soften'] == expected['soften'], report['soften']
        assert (await call('operator', path='bpy.ops.ed.undo'))['state'] == ['FINISHED']
        report['undo'] = await snapshot()
        assert report['undo'] == expected['before'], report['undo']
        assert (await call('set', path=active + '.location', value=[2, 3, 4]))['value'] == [2, 3, 4]
        await call('set', path=active + '.location', value=[0, 0, 0])
        await call('operator', path='bpy.ops.object.mode_set', kwargs={'mode': 'EDIT'})
        await call('operator', path='bpy.ops.mesh.select_all', kwargs={'action': 'SELECT'})
        await call('operator', path='bpy.ops.mesh.subdivide', kwargs={'no_such_property': 1}, error='arguments')
        result = await call('operator', path='bpy.ops.mesh.subdivide', kwargs={'number_cuts': 1})
        report['native'] = {'state': result['state'], 'counts': (await call('scene'))['selected'][0]}
        assert report['native'] == expected['native'], report['native']
        await call('operator', path='bpy.ops.object.mode_set', kwargs={'mode': 'OBJECT'})
    else:
        assert access == 'FULL'
        report['method'] = (await call('method', **method))['value']
        assert report['method'] == expected['method']
        result = await call('python', code='result = bpy.context.active_object.name')
        assert result['value'] == expected['active']
    print('SDK', access, len(counter), 'calls', flush=True)


async def main():
    output, script, session, access = sys.argv[1:]
    path = Path(output)
    expected = json.loads((path / ('bpy-' + access + '.json')).read_bytes())
    targets = StdioServerParameters(command=sys.executable, args=['-I', '-B', script, '--session', session])
    report = {'access': access, 'pass': False}
    try:
        async with stdio_client(targets) as streams:
            async with ClientSession(*streams) as client:
                await client.initialize()
                result = await client.list_tools()
                report['tools'] = sorted(tool.name for tool in result.tools)
                assert len(report['tools']) == 10
                await exercise(client, expected, access, report)
                report['pass'] = True
    finally:
        (path / ('sdk-' + access + '.json')).write_text(json.dumps(report, indent=2), encoding='utf8')


if __name__ == '__main__':
    asyncio.run(main())
