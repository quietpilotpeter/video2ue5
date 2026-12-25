"""Shared bounds and slot checks for a timed screen on a packed UE5 assembly."""
from hashlib import sha256

from build_scene import require


def layout(count, tile, padding):
    """Use power-of-two tile and atlas dimensions for predictable UE texture mips."""
    require(type(count) is int and count > 0, 'Empty screen timeline')
    require(isinstance(tile, (list, tuple)) and len(tile) == 2 and
            all(type(x) is int and 16 <= x <= 8192 and x & (x-1) == 0 for x in tile),
            'Screen tile sides must be powers of two between 16 and 8192')
    require(type(padding) is int and padding >= 2 and min(tile) - 2*padding >= 4,
            'Screen padding must leave an interior of at least 4 pixels')
    w, h = tile
    cols = rows = 1
    while cols * rows < count:
        if cols*w <= rows*h:
            cols *= 2
        else:
            rows *= 2
    require(max(cols*w, rows*h) <= 8192, 'Screen atlas exceeds 8192. Use a smaller tile or split the shot.')
    return dict(count=count, tile=[w, h], padding=padding, columns=cols, rows=rows)


def automatic_tile(count, padding):
    # Keep a single page. Explicit requests still raise if the page would overflow.
    for w in (512, 256, 128, 64):
        tile = (w, w//2)
        if count*w*(w//2) <= 8192**2 and w//2-2*padding >= 4:
            return tile
    raise ValueError('Split the shot or choose an explicit smaller tile and padding')


def target(scene, slot):
    m = scene['materials'][slot]
    require(m.get('kind') == 'unlit' and m.get('alpha', 1) == 1 and m.get('emit', 0) > 0,
            'Use an opaque unlit screen with positive emission')
    parts = [p for p in scene['parts'] if slot in p['slots']]
    require(len(parts) == 1 and parts[0]['slots'] == [slot],
            'Give each display its own assembly and single dedicated material slot')
    return parts[0]['name']


def validate_screens(scene, folder):
    for slot, m in scene['materials'].items():
        if 'screen' not in m:
            continue
        from PIL import Image
        name = target(scene, slot)
        spec = m['screen']
        require(isinstance(spec, dict), 'Invalid screen description')
        grid = layout(len(scene['camera']['motion']), spec.get('tile'), spec.get('padding'))
        require(spec.get('mesh') == name and all(type(spec.get(k)) is type(v) and spec[k] == v
                for k, v in grid.items()), 'Screen grid, mesh or frame count mismatch')
        require(m.get('tex') == 'Screen_'+slot+'.png' and
                sum(mat.get('tex') == m['tex'] for mat in scene['materials'].values()) == 1,
                'Screen atlas must be unique to its material')
        atlas = folder / m['tex']
        require(sha256(atlas.read_bytes()).hexdigest() == spec.get('sha256'), 'Screen atlas checksum mismatch')
        w, h = grid['tile']
        with Image.open(atlas) as image:
            require(image.format == 'PNG' and image.mode == 'RGB' and
                    image.size == (grid['columns'] * w, grid['rows'] * h), 'Screen atlas shape or format mismatch')
            image.verify()
