# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent screenshot geometry; no native layout or command state is read."""
import numpy as np


def observed_menu_rectangles(mask, minimum_width, minimum_height):
    """Four-neighbour components preserve actual gaps between native columns.

    Input is an observed background-color boolean mask, in bottom-up image pixels.
    Returns (xmin,ymin,xmax,ymax), sorted left to right.
    """
    parents=[];boxes=[];previous=[]
    def find(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]];i=parents[i]
        return i
    def join(a,b):
        a,b=find(a),find(b)
        if a==b:return
        parents[b]=a
        boxes[a]=[min(boxes[a][0],boxes[b][0]),min(boxes[a][1],boxes[b][1]),
                  max(boxes[a][2],boxes[b][2]),max(boxes[a][3],boxes[b][3])]
    for y in range(mask.shape[0]):
        xs=np.flatnonzero(mask[y]);current=[]
        for span in np.split(xs,np.flatnonzero(np.diff(xs)>1)+1):
            if not len(span):continue
            x0,x1=int(span[0]),int(span[-1])+1
            i=len(parents);parents.append(i);boxes.append([x0,y,x1,y+1]);current.append((x0,x1,i))
        start=0
        for x0,x1,i in current:
            while start<len(previous) and previous[start][1]<=x0:start+=1
            j=start
            while j<len(previous) and previous[j][0]<x1:
                join(i,previous[j][2]);j+=1
        previous=current
    result=[tuple(boxes[i]) for i in range(len(parents)) if find(i)==i
            and boxes[i][2]-boxes[i][0]>minimum_width and boxes[i][3]-boxes[i][1]>minimum_height]
    return sorted(result,key=lambda r:r[0])


def menu_background_mask(pixels):
    rgb=pixels[:,:,:3]
    return ((rgb[:,:,0]>.3)&(rgb[:,:,2]>.25)&
            (np.minimum(rgb[:,:,0],rgb[:,:,2])>2.2*rgb[:,:,1]))


def observed_common_titles(mask, center, scale):
    """Read the seven Common buttons from a diagnostic primary background."""
    cx, cy = center
    expected_y = cy + 76 * scale
    boxes = [r for r in observed_menu_rectangles(mask, 24 * scale, 25 * scale)
             if abs((r[1] + r[3]) / 2 - expected_y) <= 2 * scale
             and abs(r[3] - r[1] - 31 * scale) <= 3 * scale]
    if len(boxes) != 7 or abs((boxes[0][0] + boxes[-1][2]) / 2 - cx) > 2 * scale:
        raise AssertionError(f'Expected seven centered Common titles, got {boxes!r}')
    return [(x, y, right - x, top - y) for x, y, right, top in boxes]


def observed_radial_rectangles(pixels, scale, expected_directions):
    """Locate a direct Object/Create/component ring after its actual translation.

    Uses the diagnostic magenta theme shared by content GUI observers. It does
    not infer motion from companion count, height, column count or source press.
    """
    boxes=[r for r in observed_menu_rectangles(menu_background_mask(pixels),35*scale,13*scale)
           if r[3]-r[1]<=27*scale]
    if not boxes: raise AssertionError('No actual radial button backgrounds')
    # Native toolbar controls can share the diagnostic theme. Identify a full
    # directional constellation, rather than treating the highest colored box
    # in the entire window as its North button.
    candidates=[]
    for north in boxes:
        for south in boxes:
            ny=(north[1]+north[3])/2;sy=(south[1]+south[3])/2
            nx=(north[0]+north[2])/2;sx=(south[0]+south[2])/2
            if not 70*scale<ny-sy<=240*scale+1 or abs(nx-sx)>20*scale: continue
            cx=(nx+sx)/2;cy=(ny+sy)/2;found={};duplicate=False
            for rect in boxes:
                rx=(rect[0]+rect[2])/2;ry=(rect[1]+rect[3])/2
                if not sy<=ry<=ny or abs(rx-cx)>400*scale: continue
                # A sidebar popup can share the diagnostic theme at the viewport
                # edge. Every button on the same ring has the same painted height.
                if abs((rect[3]-rect[1])-(north[3]-north[1])) > 1: continue
                dx=rx-cx;dy=ry-cy
                direction=('N' if dy>16*scale else 'S' if dy < -16*scale else '')
                direction+=('E' if dx>20*scale else 'W' if dx < -20*scale else '')
                if not direction: continue
                if direction in found: duplicate=True;break
                found[direction]=rect
            if not duplicate and set(found)==set(expected_directions):
                candidates.append({'rects':found,'center':(cx,cy)})
    if len(candidates)!=1:
        raise AssertionError(f'Expected one complete observed radial constellation, got {candidates!r}; boxes={boxes!r}')
    return candidates[0]


def observed_axis_rectangles(pixels, scale):
    """The sparse Move/Scale Axis child has a North and West but no South.

    Recover its fitted center and row spacing from the visible buttons. The
    diagonal inner edges are inset 16 px relative to West, independently of
    label lengths, title width and a companion moving the entire composition.
    """
    boxes = [b for b in observed_menu_rectangles(menu_background_mask(pixels), 75*scale, 15*scale)
             if b[3] - b[1] <= 25*scale]
    candidates = []
    for north in boxes:
        cx = (north[0] + north[2]) / 2
        ny = (north[1] + north[3]) / 2
        for west in boxes:
            cy = (west[1] + west[3]) / 2
            # The outer rows retain a 28px pitch. Only the center-row gap
            # grows to keep the diagonal labels in their respective sectors.
            step = ny - cy - 28*scale
            if not 25*scale <= step <= 110*scale or not 30*scale < cx - west[2] < 180*scale:
                continue
            left = west[2] + 16*scale
            found = {'N': north, 'W': west}
            for direction, edge, y in [('NW', left, cy+step), ('SW', left, cy-step), ('NE', 2*cx-left, cy+step)]:
                matches = [b for b in boxes if abs((b[1]+b[3])/2-y) <= 2*scale
                           and abs(b[0 if direction == 'NE' else 2]-edge) <= 3*scale]
                if len(matches) == 1:
                    found[direction] = matches[0]
            if len(found) == 5:
                candidates.append({'center': (cx, cy), 'rects': found})
    if len(candidates) != 1:
        raise AssertionError(f'Expected one complete visible Axis ring, got {candidates!r}; boxes={boxes!r}')
    return candidates[0]


def observed_row_scanlines(ring, cy, row, scale):
    """Use measured Y extents only. Horizontal gap checks stay independent."""
    if ring is None:
        # The separate Views overlay retains 24 px buttons and its own step.
        lo, hi = (-12, 12) if row == 0 else sorted((row*20, row*44))
        return range(int(cy + lo*scale), int(cy + hi*scale)+1)
    prefix = {1: 'N', 0: '', -1: 'S'}[row]
    boxes = [ring['rects'][prefix + side] for side in ('W', 'E')]
    return range(min(b[1] for b in boxes), max(b[3] for b in boxes))


def observed_row_spans(pixels, ring, cx, cy, row, scale):
    """Measure inner edges independently of button X coordinates.

    Require a vertical 4px run at each edge, and an 18px horizontal extent.
    A full-height icon can split that extent. Only bridge it if the captured
    pixels show at least four complete horizontal lines of background across
    the hole. This never bridges a real gap between adjacent buttons.
    """
    ys = observed_row_scanlines(ring, cy, row, scale)
    x0 = max(2, int(cx - 470*scale))
    x1 = min(pixels.shape[1] - 2, int(cx + 470*scale))
    mask = menu_background_mask(pixels[max(0, ys.start):ys.stop, x0:x1])
    runs = np.zeros(mask.shape[1], dtype=np.int32)
    solid = np.zeros(mask.shape[1], dtype=bool)
    minimum = max(4, int(4*scale))
    for line in mask:
        runs = (runs + 1) * line
        solid |= runs >= minimum
    spans = []
    for x in np.flatnonzero(solid):
        if not spans:
            spans.append([x, x])
            continue
        last = spans[-1][1]
        if x - last <= 3 or np.count_nonzero(mask[:, last:x+1].all(axis=1)) >= minimum:
            spans[-1][1] = x
        else:
            spans.append([x, x])
    return [[int(a+x0), int(b+x0)] for a, b in spans if b-a >= 18*scale]
