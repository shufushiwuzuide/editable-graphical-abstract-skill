"""Small, standard-library-only geometry helpers for editable SVG relations."""


class Box:
    def __init__(self, eid, x=None, y=None, w=None, h=None):
        if isinstance(eid, (int, float)):
            self.eid, self.x, self.y, self.w, self.h = "", eid, x, y, w
        else:
            self.eid, self.x, self.y, self.w, self.h = eid, x, y, w, h

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2


def attach_points(src, dst):
    if abs(dst.cy - src.cy) < 24 and dst.cx != src.cx:
        if dst.cx > src.cx:
            return (src.x + src.w, src.cy), (dst.x, dst.cy)
        return (src.x, src.cy), (dst.x + dst.w, dst.cy)
    span = max(0.0, dst.w / 2 - 12.0)
    offset = src.cx - dst.cx
    factor = max(-1.0, min(1.0, offset / max(dst.w, 1.0))) if span > 0 else 0.0
    tx = dst.cx + factor * span
    if dst.cy > src.cy:
        return (src.cx, src.y + src.h), (tx, dst.y)
    return (src.cx, src.y), (tx, dst.y + dst.h)


def shorten(p0, p1, amount):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    distance = (dx * dx + dy * dy) ** 0.5
    if distance < 1e-6 or distance <= amount:
        return p1
    fraction = amount / distance
    return p1[0] - dx * fraction, p1[1] - dy * fraction


def cubic_mid(p0, p1, p2, p3):
    return ((p0[0] + 3 * p1[0] + 3 * p2[0] + p3[0]) / 8.0,
            (p0[1] + 3 * p1[1] + 3 * p2[1] + p3[1]) / 8.0)
