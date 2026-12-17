# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create two local XRef libraries and a master, or audit a pinned LocalReview copy.

Use --output FRESH --exchange EXCHANGE. To audit only a copy produced by
the trusted transfer test, add --seed PROBE_FOLDER --review FILE --sha256 HEX.
No user scene, scene script, update, merge, relink or path search is involved.
"""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import traceback


SCRIPT = Path(__file__).resolve()
FILES = ('scene-library.max', 'object-library.max', 'source.max')
NONCE = 'AXISMELD_MAX_REFERENCE_PROBE'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open('x', encoding='utf8') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)


def optional(query):
    try:
        value = query()
        return value if isinstance(value, (bool, int, float, str, list, dict, type(None))) else repr(value)
    except Exception as exc:
        return {'error': str(exc)[:250]}


def properties(value, names):
    return {name: optional(lambda: getattr(value, name)) for name in names.split()}


def point(value):
    return [round(float(v), 6) for v in (value.x, value.y, value.z)]


def geometry(rt, node):
    mesh = node.mesh
    coords = [point(rt.getVert(mesh, i)) for i in range(1, rt.getNumVerts(mesh) + 1)]
    return dict(vertices=len(coords), faces=int(rt.getNumFaces(mesh)), positions=coords)


def item_info(rt, item):
    fields = 'srcFileName srcItemName unresolved nested retargetable'
    return dict(value=str(item), direct=properties(item, fields),
                interface=optional(lambda: properties(item.IXRefItem, fields)),
                sourceKind=optional(lambda: str(rt.classOf(item.getSrcItem(resolveNested=True)))),
                recordID=optional(lambda: int(item.xrefRecord.recordID)),
                anim=optional(lambda: int(rt.getHandleByAnim(item))))


def describe(rt, node):
    def material():
        mat = node.material
        if mat is None:
            return None
        return dict(name=str(mat.name), kind=str(rt.classOf(mat)), color=optional(lambda: str(mat.diffuse)))

    def binding():
        obj = rt.objXRefMgr.isNodeXRefed(node)
        return item_info(rt, obj) if obj is not None else None

    kind = str(rt.superClassOf(node))
    return dict(name=str(node.name), handle=int(node.handle), kind=str(rt.classOf(node)), superClass=kind,
                baseKind=optional(lambda: str(rt.classOf(node.baseObject))),
                parent=optional(lambda: None if node.parent is None else str(node.parent.name)),
                position=optional(lambda: point(node.pos)), material=optional(material),
                mesh=optional(lambda: geometry(rt, node)) if kind.lower() == 'geometryclass' else None,
                scene=optional(lambda: rt.isSceneXrefNode(node)),
                object=optional(lambda: rt.isKindOf(node, rt.XRefObject)), binding=optional(binding),
                lookup=optional(lambda: rt.maxOps.getNodeByHandle(node.handle) == node))


def scene_info(rt, xref):
    def tree():
        pending = list(xref.tree.children)
        rows = []
        while pending:
            node = pending.pop()
            rows.append(describe(rt, node))
            pending.extend(node.children)
        return sorted(rows, key=lambda row: row['name'])

    return dict(value=str(xref), props=optional(lambda: [str(p) for p in rt.getPropNames(xref)]),
                state=properties(xref, 'filename name filePath path disabled hidden autoUpdate boxDisp overlay '
                                       'ignoreLights ignoreCameras ignoreShapes ignoreHelpers ignoreAnimation'),
                parent=optional(lambda: None if xref.parent is None else str(xref.parent.name)),
                rootHandle=optional(lambda: int(xref.tree.handle)),
                childCount=optional(lambda: int(rt.xrefs.getXRefFileCount(root=xref))), tree=optional(tree))


def record_info(rt, record):
    def items():
        kind = rt.name('XRefObjectType')
        count = int(record.itemCount(rt.Array(kind)))
        return [optional(lambda: item_info(rt, record.getItem(i, kind))) for i in range(1, count + 1)]

    return dict(state=properties(record, 'srcFileName enabled unresolved nested empty includeAll autoUpdate '
                                         'uptodate recordID handle'),
                options=optional(lambda: [str(x) for x in record.xrefOptions]),
                count=optional(lambda: int(record.itemCount(rt.Array(rt.name('XRefAllType'))))),
                first=optional(lambda: item_info(rt, record.getItem(1, rt.name('XRefObjectType')))),
                objects=optional(items))


def snapshot(rt):
    return dict(nodes=sorted((describe(rt, node) for node in rt.objects), key=lambda row: row['name']),
                sets=[[str(rt.getNamedSelSetName(i)),
                       [int(rt.getNamedSelSetItem(i, j).handle) for j in range(1, rt.getNamedSelSetItemCount(i)+1)]]
                      for i in range(1, rt.getNumNamedSelSets()+1)],
                unresolved=optional(lambda: [str(x) for x in rt.xrefs.findUnresolvedXRefs()]),
                scenes=optional(lambda: [scene_info(rt, rt.xrefs.getXRefFile(i))
                                         for i in range(1, rt.xrefs.getXRefFileCount()+1)]),
                records=optional(lambda: [record_info(rt, rt.objXRefMgr.getRecord(i))
                                          for i in range(1, rt.objXRefMgr.recordCount+1)]))


def box(rt, name, size, x, color):
    node = rt.Box(width=size, length=size+2, height=size+5, pos=rt.Point3(x, 0, 0))
    rt.convertToPoly(node)
    node.name = name
    node.material = rt.standardMaterial(name=name+'Material', diffuse=rt.color(*color))
    return node


def create(rt, folder, report):
    quiet = rt.name('noPrompt')

    def save(name):
        path = folder / name
        if os.path.lexists(path) or not rt.saveMaxFile(str(path), useNewFile=False, quiet=True):
            raise RuntimeError('Cannot save ' + name)
        report['hashes'][name] = digest(path)

    for name, label, size, x, color in [(FILES[0], 'Scene', 7, -30, (210, 40, 30)),
                                        (FILES[1], 'Object', 11, 30, (10, 150, 60))]:
        rt.resetMaxFile(quiet)
        parent = rt.dummy(name=label+'Root', pos=rt.Point3(x, 0, -4))
        child = box(rt, label+'Part', size, x, color)
        child.parent = parent
        report[label] = snapshot(rt)
        del parent, child
        save(name)
    rt.resetMaxFile(quiet)
    local = box(rt, 'LocalPanel', 15, 0, (15, 35, 220))
    put = rt.execute('(fn amLocalSet label nodes = (selectionSets[label] = nodes; true))')
    assert put('LocalSet', rt.Array(local))
    report['local'] = int(local.handle)
    report['sceneAdd'] = optional(lambda: str(rt.xrefs.addNewXRefFile(str(folder / FILES[0]))))
    report['objectAdd'] = optional(lambda: str(rt.objXRefMgr.addXRefItemsFromFile(
        str(folder / FILES[1]), promptObjNames=False, objNames=rt.Array('ObjectRoot', 'ObjectPart'))))
    report['loaded'] = snapshot(rt)
    write(folder / 'loaded.json', report)
    save(FILES[2])


def stable_node(row):
    return {k: row[k] for k in ('name', 'kind', 'superClass', 'parent', 'position', 'material', 'mesh',
                                 'scene', 'object')}


def stable(state, *, renamed):
    # Retain changing host IDs in the evidence. Compare semantics separately.
    nodes = []
    for row in state['nodes']:
        entry = stable_node(row)
        if renamed and entry['name'] == 'LocalReview':
            entry['name'] = 'LocalPanel'
        nodes.append(entry)
    return sorted(nodes, key=lambda r: r['name'])


def checks(before, after, local, renamed):
    selected = [n for n in after['nodes'] if n['handle'] == local]
    result = dict(local=len(selected) == 1 and selected[0]['name'] == ('LocalReview' if renamed else 'LocalPanel'),
                  sets=before['sets'] == after['sets'] == [['LocalSet', [local]]],
                  nodes=stable(before, renamed=False) == stable(after, renamed=renamed))
    for key in ('scenes', 'records'):
        a, b = before[key], after[key]
        result[key] = isinstance(a, list) and isinstance(b, list) and len(a) == len(b) == 1
        if not result[key]:
            continue
        old, current = a[0], b[0]
        if key == 'scenes':
            tree = current['tree']
            result['sceneTree'] = (isinstance(tree, list) and isinstance(old['tree'], list)
                                   and {n['name'] for n in tree} == {'SceneRoot', 'ScenePart'}
                                   and list(map(stable_node, tree)) == list(map(stable_node, old['tree'])))
            result['sceneState'] = (old['state'] == current['state'] and current['state']['disabled'] is False
                                    and not after['unresolved'] and old['value'] == current['value'])
        else:
            keys = ('srcFileName', 'enabled', 'unresolved', 'nested', 'empty', 'includeAll', 'autoUpdate')
            result['objectState'] = (all(old['state'][k] == current['state'][k] for k in keys)
                                     and current['state']['enabled'] is True
                                     and current['state']['unresolved'] is False
                                     and current['state']['empty'] is False)
            result['objectNode'] = any(n['name'] == 'ObjectPart' and (n['object'] is True or
                                       (isinstance(n['binding'], dict) and 'direct' in n['binding']))
                                       for n in after['nodes'])
    return result


def preview_source(rt, folder):
    """Only scene references, repeated names, per-corner UVs and a hidden tree."""
    quiet = rt.name('noPrompt')
    files = {}

    def save(name):
        path = folder / name
        assert not os.path.lexists(path) and rt.saveMaxFile(str(path), useNewFile=False, quiet=True)
        files[name] = digest(path)

    # Each map corner is distinct, including at a shared 3D point.
    uv = [[(i + 1) / 32, ((7 * i) % 31) / 32] for i in range(24)]
    sample = []
    for i, (x, color) in enumerate(((-20, (220, 50, 10)), (20, (30, 190, 40)), (60, (20, 40, 210)))):
        rt.resetMaxFile(quiet)
        rt.units.SystemType = rt.name('centimeters')
        rt.units.SystemScale = 1
        root = rt.dummy(name='Mount', pos=rt.Point3(x, 0, -4))
        panel = box(rt, 'Plate', 6 + i, x, color)
        panel.parent = root
        base, op = panel.baseObject, rt.polyOp
        faces = [[int(v)-1 for v in op.getFaceVerts(base, f)] for f in range(1, 7)]
        assert all(len(f) == 4 for f in faces)
        op.setNumMaps(base, 2)
        op.setMapSupport(base, 1, True)
        op.setNumMapVerts(base, 1, 24)
        op.setNumMapFaces(base, 1, 6)
        for index, (u, v) in enumerate(uv, 1):
            op.setMapVert(base, 1, index, rt.Point3(u, v, 0))
        for f in range(1, 7):
            op.setMapFace(base, 1, f, list(range(4 * f - 3, 4 * f + 1)))
        rt.update(panel)
        filename = f'panel-{i}.max'
        sample.append(dict(name=filename, x=x, color=color, faces=faces, uv=uv,
                           points=[point(op.getVert(base, j)) for j in range(1, 9)], hidden=i == 2))
        del base, panel, root
        save(filename)
    rt.resetMaxFile(quiet)
    rt.units.SystemType = rt.name('centimeters')
    rt.units.SystemScale = 1
    for item in sample:
        current = rt.xrefs.addNewXRefFile(str(folder / item['name']))
        current.hidden = item['hidden']
    assert not len(rt.objects)
    save('only.max')
    rt.resetMaxFile(quiet)
    assert rt.loadMaxFile(str(folder / 'only.max'), useFileUnits=True, quiet=True, allowPrompts=False)
    current = snapshot(rt)
    assert not current['nodes'] and len(current['scenes']) == 3
    scenes = {Path(ref['state']['filename']): ref for ref in current['scenes']}
    for row in sample:
        ref = scenes[folder / row['name']]
        assert ref['state']['hidden'] == row['hidden']
        assert sorted(n['name'] for n in ref['tree']) == ['Mount', 'Plate']
    assert all(digest(folder / name) == value for name, value in files.items())
    write(folder / 'result.json', dict(passed=True, mode='preview-only', samples=sample,
                                       hashes=files, reopened=current))


def measure(rt, folder, job):
    version = list(rt.maxVersion())
    assert version[0] == 28000
    if job.get('preview_only'):
        preview_source(rt, folder)
        return
    audit = 'review' in job
    root = Path(job['seed']) if audit else folder
    report = dict(version=version, hashes={}, mode='review' if audit else 'create')
    if audit:
        prior = json.loads((root / 'result.json').read_text(encoding='utf8'))
        report.update(local=prior['local'], hashes=prior['hashes'])
        before = prior['reopened']
        path = Path(job['review'])
        assert digest(path) == job['sha256']
    else:
        create(rt, folder, report)
        before = report['loaded']
        path = folder / FILES[2]
    assert all(digest(root / name) == report['hashes'][name] for name in FILES)
    quiet = rt.name('noPrompt')
    rt.resetMaxFile(quiet)
    assert rt.loadMaxFile(str(path), useFileUnits=True, allowPrompts=False, quiet=True)
    after = report['reopened'] = snapshot(rt)
    report['checks'] = checks(before, after, report['local'], audit)
    report['openedSha256'] = digest(path)
    report['checks']['intact'] = (all(digest(root / name) == report['hashes'][name] for name in FILES)
                                  and (not audit or report['openedSha256'] == job['sha256']))
    report['passed'] = all(report['checks'].values())
    write(folder / 'result.json', report)


def worker():
    from pymxs import runtime as rt

    path = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    folder = path.parent
    job = json.loads(path.read_text(encoding='utf8'))
    if (SCRIPT != folder / 'probe.py' or path.name != 'job.json' or
            Path(rt.getMAXIniFile()).resolve() != folder / '3dsmax.ini' or job['nonce'] != os.environ[NONCE]):
        raise RuntimeError('Expected dedicated test process with private INI')
    try:
        measure(rt, folder, job)
    except Exception:
        (folder / 'error.txt').write_text(traceback.format_exc(), encoding='utf8')
    finally:
        rt.quitMax(rt.name('noPrompt'), quiet=True)


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--exchange', type=Path, required=True)
    parser.add_argument('--seed', type=Path, help='Completed synthetic XRef probe folder')
    parser.add_argument('--review', type=Path, help='Only the trusted LocalReview transfer output')
    parser.add_argument('--sha256', help='Expected SHA-256 of that output')
    parser.add_argument('--preview-only', action='store_true', help='Create only external scene trees')
    args = parser.parse_args()
    source = args.exchange.resolve(strict=True)
    request = dict(preview_only=args.preview_only)
    if any((args.seed, args.review, args.sha256)):
        if args.preview_only:
            parser.error('A preview-only fixture is a separate task')
        if not all((args.seed, args.review, args.sha256)):
            parser.error('Provide --seed, --review and --sha256 together')
        root = args.seed.resolve(strict=True)
        prior = json.loads((root / 'result.json').read_text(encoding='utf8'))
        assert prior['mode'] == 'create' and prior['version'][0] == 28000
        for name in FILES:
            assert not (root / name).is_symlink() and digest(root / name) == prior['hashes'][name]
        path = args.review.resolve(strict=True)
        assert not args.review.is_symlink() and path.suffix.lower() == '.max'
        assert path not in [root / name for name in FILES] and digest(path) == args.sha256.lower()
        request.update(seed=str(root), review=str(path), sha256=args.sha256.lower())
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('_probe_exchange', source / '__init__.py',
                                                  submodule_search_locations=[str(source)])
    exchange = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = exchange
    spec.loader.exec_module(exchange)
    from _probe_exchange.max_process import run_private

    exe = exchange.find_program('.max')
    if not exe or exe.name.lower() != '3dsmax.exe':
        raise RuntimeError('Requires the standalone 3dsmax.exe')
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    entry, job = folder / 'probe.py', folder / 'job.json'
    shutil.copyfile(SCRIPT, entry)
    nonce = secrets.token_hex(24)
    write(job, dict(nonce=nonce, **request))
    env = exchange._environment(folder, job, max_scene=True)
    env[NONCE] = nonce
    code = run_private(exchange._max_command(exe, entry, standalone=True), folder, env, 180)
    if (folder / 'error.txt').exists():
        raise RuntimeError((folder / 'error.txt').read_text(encoding='utf8'))
    result = folder / 'result.json'
    if code or not result.is_file():
        raise RuntimeError(f'3ds Max probe failed ({code}). Check {folder / "max.log"}')
    report = json.loads(result.read_text(encoding='utf8'))
    print(result, report.get('checks', report['mode']))
    if not report['passed']:
        raise SystemExit('Incomplete XRef proof, inspect result.json and loaded.json')


if not __debug__:
    raise SystemExit('Assertions required')
if os.environ.get(NONCE):
    worker()
elif __name__ == '__main__':
    launch()
