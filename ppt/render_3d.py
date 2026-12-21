"""Build a stylised 3D Doraemon companion robot from primitives and render
static views + a 360° turntable GIF, plus export a GLB (for PowerPoint's
Insert ▸ 3D Models).  Robot faces -Y, Z is up, ground at Z=0.

Rendering note: ALL robot parts go into ONE Poly3DCollection so matplotlib's
per-face zsort handles occlusion correctly; the ground shadow stays separate.
"""
import os, math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
os.makedirs(OUT, exist_ok=True)

BG = "#0a1730"

# ----------------------------------------------------------------- meshes --
def _norm(v):
    n = np.linalg.norm(v)
    return v / n if n > 0 else v

def area_vertex_normals(V, F):
    tri = V[F]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])   # |n| = 2*area
    vn = np.zeros_like(V)
    for k in range(3):
        np.add.at(vn, F[:, k], n)
    L = np.linalg.norm(vn, axis=1, keepdims=True)
    L[L < 1e-12] = 1.0
    return vn / L

def ellipsoid(c, r, color, seg=24):
    u = np.linspace(0, np.pi, seg + 1)
    t = np.linspace(0, 2 * np.pi, 2 * seg + 1, endpoint=False)
    U, T = np.meshgrid(u, t, indexing="ij")
    unit = np.stack([np.sin(U) * np.cos(T), np.sin(U) * np.sin(T), np.cos(U)], -1)
    V = (unit * np.asarray(r)).reshape(-1, 3) + np.asarray(c)
    F = []
    row = 2 * seg
    for i in range(seg):
        for j in range(2 * seg):
            a, b = i*row + j, i*row + (j+1) % row
            d, e = (i+1)*row + j, (i+1)*row + (j+1) % row
            F += [[a, d, e], [a, e, b]]
    F = np.array(F)
    vn = unit.reshape(-1, 3) / np.asarray(r)
    vn /= np.linalg.norm(vn, axis=1, keepdims=True)
    return dict(V=V, F=F, vn=vn, color=np.asarray(color))

def box(c, size, color):
    hx, hy, hz = np.asarray(size) / 2
    c = np.asarray(c)
    corners = np.array([[sx*hx, sy*hy, sz*hz] for sx in (-1,1) for sy in (-1,1) for sz in (-1,1)])
    quads = [(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
    V, F = [], []
    for q in quads:
        i = len(V)
        V += [corners[q[0]], corners[q[1]], corners[q[2]], corners[q[3]]]
        F += [[i,i+1,i+2],[i,i+2,i+3]]
    return dict(V=np.array(V)+c, F=np.array(F), vn=None, color=np.asarray(color))

def cylinder(p0, p1, r, color, seg=24):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    ax = p1 - p0; h = _norm(ax)
    tmp = np.array([1.,0,0]) if abs(h[0]) < 0.9 else np.array([0.,1,0])
    e1 = _norm(np.cross(h, tmp)); e2 = np.cross(h, e1)
    ang = np.linspace(0, 2*np.pi, seg, endpoint=False)
    ring = np.cos(ang)[:,None]*e1 + np.sin(ang)[:,None]*e2
    V, F = [], []
    b0 = len(V); V += list(p0 + r*ring)          # smooth side (shared)
    t0 = len(V); V += list(p1 + r*ring)
    for j in range(seg):
        k = (j+1) % seg
        F += [[b0+j, b0+k, t0+k], [b0+j, t0+k, t0+j]]
    cb = len(V); V.append(p0)                    # flat caps (duplicated)
    rb = len(V); V += list(p0 + r*ring)
    for j in range(seg):
        F.append([cb, rb + (j+1) % seg, rb + j])
    ct = len(V); V.append(p1)
    rt = len(V); V += list(p1 + r*ring)
    for j in range(seg):
        F.append([ct, rt + j, rt + (j+1) % seg])
    return dict(V=np.array(V), F=np.array(F), vn=None, color=np.asarray(color))

def sphere(c, r, color, seg=22):
    return ellipsoid(c, (r, r, r), color, seg=seg)

def capsule(p0, p1, r, color, seg=18):
    return [cylinder(p0, p1, r, color, seg=seg),
            ellipsoid(p0, (r,r,r), color, seg=seg),
            ellipsoid(p1, (r,r,r), color, seg=seg)]

def torus(c, R, rt, color, seg1=44, seg2=18):
    c = np.asarray(c, float)
    a = np.linspace(0, 2*np.pi, seg1, endpoint=False)
    b = np.linspace(0, 2*np.pi, seg2, endpoint=False)
    A, B = np.meshgrid(a, b, indexing="ij")
    cx = (R + rt*np.cos(B)) * np.cos(A)
    cy = (R + rt*np.cos(B)) * np.sin(A)
    cz = rt*np.sin(B)
    V = np.stack([cx, cy, cz], -1) + c
    vn = np.stack([np.cos(B)*np.cos(A), np.cos(B)*np.sin(A), np.sin(B)], -1)
    F = []
    for i in range(seg1):
        i2 = (i+1) % seg1
        for j in range(seg2):
            j2 = (j+1) % seg2
            F += [[i*seg2+j, i2*seg2+j, i2*seg2+j2], [i*seg2+j, i2*seg2+j2, i*seg2+j2]]
    return dict(V=V.reshape(-1,3), F=np.array(F), vn=vn.reshape(-1,3), color=np.asarray(color))

def polyline_tube(pts, r, color, seg=10):
    parts = [cylinder(a, b, r, color, seg=seg) for a, b in zip(pts[:-1], pts[1:])]
    parts += [sphere(pts[0], r*1.15, color, seg=12), sphere(pts[-1], r*1.15, color, seg=12)]
    return parts

# ----------------------------------------------------------------- robot ---
BLUE   = (0.10, 0.58, 0.95)
WHITE  = (0.98, 0.99, 1.00)
BLACK  = (0.05, 0.08, 0.13)
RED    = (1.00, 0.25, 0.34)
YELLOW = (1.00, 0.82, 0.40)
DARK   = (0.09, 0.14, 0.25)
CYAN   = (0.25, 0.88, 1.00)
NAVY   = (0.13, 0.20, 0.33)

def face_y(x, z):
    """front surface (y<0) of the white face ellipsoid at (x,z)"""
    fx = (x/0.66)**2 + ((z-2.10)/0.62)**2
    return -0.40 - 0.52*math.sqrt(max(0.0, 1-fx))

def build_robot():
    P = []
    # hoverboard base
    P.append(box((0,0,0.17), (1.80,0.70,0.34), DARK))
    P.append(box((0,0,0.17), (1.50,0.74,0.09), CYAN))          # LED strip
    for sx in (1,-1):                                           # wheels + hubs
        P.append(cylinder((0.86*sx,0,0.23), (1.06*sx,0,0.23), 0.24, NAVY, seg=26))
        P.append(cylinder((1.07*sx,0,0.23), (1.10*sx,0,0.23), 0.10, CYAN, seg=18))
    # body + belly
    P.append(ellipsoid((0,0,1.02), (0.68,0.60,0.75), BLUE, seg=30))
    P.append(ellipsoid((0,-0.30,0.95), (0.50,0.42,0.52), WHITE, seg=28))
    # arms + hands
    for sx in (1,-1):
        P += capsule((0.55*sx,-0.05,1.42), (0.88*sx,-0.28,1.02), 0.13, BLUE)
        P.append(sphere((0.93*sx,-0.32,0.95), 0.16, WHITE, seg=18))
    # collar + bell (collar pokes out past the head silhouette)
    P.append(torus((0,0,1.54), 0.60, 0.08, RED))
    P.append(sphere((0,-0.56,1.41), 0.14, YELLOW, seg=20))
    # head
    P.append(ellipsoid((0,0,2.15), (0.85,0.85,0.85), BLUE, seg=34))
    # white face patch
    P.append(ellipsoid((0,-0.40,2.10), (0.66,0.52,0.62), WHITE, seg=32))
    # eyes: black rim, white ball, pupil — each proud of the one behind it
    for sx in (1,-1):
        P.append(ellipsoid((0.215*sx,-0.775,2.47), (0.225,0.158,0.278), BLACK, seg=20))
        P.append(ellipsoid((0.215*sx,-0.795,2.47), (0.212,0.156,0.27), WHITE, seg=20))
        P.append(ellipsoid((0.185*sx,-0.925,2.45), (0.068,0.05,0.088), BLACK, seg=16))
    # nose + philtrum (slightly proud of the face)
    P.append(sphere((0,-0.95,2.22), 0.115, RED, seg=20))
    P.append(cylinder((0, face_y(0,2.11)-0.02, 2.11),
                      (0, face_y(0,1.97)-0.02, 1.97), 0.022, BLACK, seg=10))
    # smile arc on the face
    xs = np.linspace(-0.30, 0.30, 9)
    smile = [(float(x),
              face_y(float(x), float(1.95 - 0.08*(1-(x/0.30)**2))) - 0.02,
              float(1.95 - 0.08*(1-(x/0.30)**2))) for x in xs]
    P += polyline_tube(smile, 0.036, BLACK, seg=10)
    # whiskers — 3 per cheek, sitting just above the face surface
    for sx in (1,-1):
        for dz in (0.10, 0.0, -0.10):
            x0, z0 = 0.34*sx, 2.10 + dz
            x1, z1 = 0.62*sx, 2.10 + dz*1.6
            y0 = face_y(x0, z0) - 0.012 - 0.019
            y1 = face_y(x1, z1) - 0.012 - 0.019
            P.append(cylinder((x0,y0,z0), (x1,y1,z1), 0.019, BLACK, seg=8))
    # camera bump on top
    P.append(box((0,0,3.05), (0.24,0.22,0.17), (0.06,0.37,0.66)))
    P.append(cylinder((0,-0.10,3.05), (0,-0.15,3.05), 0.065, (0.03,0.10,0.19), seg=16))
    P.append(sphere((0,-0.155,3.05), 0.035, CYAN, seg=12))
    # tail
    P.append(sphere((0,0.60,0.95), 0.10, RED, seg=16))
    return P

def prep(parts):
    for p in parts:
        if p["vn"] is None:
            p["vn"] = area_vertex_normals(p["V"], p["F"])
    return parts

# ---------------------------------------------------------------- shading --
L_KEY  = _norm(np.array([-0.30, -0.85, 0.45]))    # front-left-top key light
L_FILL = _norm(np.array([ 0.65,  0.25, 0.40]))    # back-right fill

def shade(p, view):
    vn = p["vn"]
    k1 = np.clip(vn @ L_KEY, 0, 1)
    k2 = np.clip(vn @ L_FILL, 0, 1)
    amb = 0.34 + 0.12 * np.clip(vn @ view, 0, 1)
    half = _norm(L_KEY + view)
    spec = np.clip(vn @ half, 0, 1) ** 32 * 0.35
    rgb = p["color"][None, :] * (amb[:, None] + 0.62*k1[:, None] + 0.20*k2[:, None])
    rgb = rgb + spec[:, None] * 0.35
    return np.clip(rgb, 0, 1)

def cam_dir(elev, azim):
    e, a = math.radians(elev), math.radians(azim)
    return np.array([math.cos(e)*math.cos(a), math.cos(e)*math.sin(a), math.sin(e)])

# ---------------------------------------------------------------- render ---
def render(parts, elev, azim, size=(560, 840), dpi=100, path=None, shadow=True):
    w, h = size
    fig = plt.figure(figsize=(w/dpi, h/dpi), dpi=dpi)
    fig.patch.set_facecolor(BG)
    ax = fig.add_subplot(111, projection="3d")
    ax.set_facecolor(BG)
    view = cam_dir(elev, azim)
    if shadow:
        th = np.linspace(0, 2*np.pi, 40)
        disk = np.stack([1.45*np.cos(th), 1.00*np.sin(th), np.full_like(th, 0.012)], -1)
        ax.add_collection3d(Poly3DCollection([disk], facecolors="#12294d",
                                             edgecolors="none", zsort="average"))
    # ONE collection for the whole robot → per-face zsort = correct occlusion
    tris = np.concatenate([p["V"][p["F"]] for p in parts])
    face_cols = [shade(p, view)[p["F"]].mean(axis=1) for p in parts]  # per-face
    cols = np.concatenate(face_cols)
    ax.add_collection3d(Poly3DCollection(tris, facecolors=cols,
                                         edgecolors="none", zsort="average"))
    ax.set_xlim(-1.18, 1.18); ax.set_ylim(-1.12, 0.75); ax.set_zlim(0, 3.28)
    ax.set_box_aspect((2.36, 1.87, 3.28))
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    fig.subplots_adjust(0, 0, 1, 1)
    if path:
        fig.savefig(path, facecolor=BG, dpi=dpi)
        plt.close(fig)
        return None
    fig.canvas.draw()
    buf = np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()
    plt.close(fig)
    return buf

def render_gif(parts, elev, azim0, nframes, size=(600, 740), dpi=80, path="turntable.gif"):
    frames = []
    for i in range(nframes):
        az = azim0 + 360.0 * i / nframes
        frames.append(Image.fromarray(render(parts, elev, az, size=size, dpi=dpi)))
        print(f"  frame {i+1}/{nframes} (azim={az:.0f})", flush=True)
    frames[0].save(path, save_all=True, append_images=frames[1:],
                   duration=110, loop=0, optimize=True, disposal=2)
    print("  saved", path, os.path.getsize(path)//1024, "KB")

def export_glb(parts, path):
    import trimesh
    meshes = []
    for p in parts:
        m = trimesh.Trimesh(vertices=p["V"], faces=p["F"], process=False)
        col = np.concatenate([p["color"], [1.0]])
        m.visual.face_colors = np.tile((col*255).astype(np.uint8), (len(p["F"]), 1))
        meshes.append(m)
    whole = trimesh.util.concatenate(meshes)
    whole.export(path)
    print("  saved", path, os.path.getsize(path)//1024, "KB")

# ----------------------------------------------------------------- main ----
if __name__ == "__main__":
    parts = prep(build_robot())
    ntri = sum(len(p["F"]) for p in parts)
    print(f"robot: {len(parts)} parts, {ntri} triangles")

    views = [
        ("view_front.png", 6, -90),
        ("view_side.png",  4,   0),
        ("view_back.png",  6,  90),
        ("view_iso.png",  20, -50),
        ("hero_iso.png",  18, -55),
    ]
    for name, el, az in views:
        size = (760, 950) if name == "hero_iso.png" else (560, 840)
        render(parts, el, az, size=size, path=os.path.join(OUT, name))
        print("  saved", name, flush=True)

    render_gif(parts, elev=14, azim0=-90, nframes=24,
               path=os.path.join(OUT, "turntable.gif"))
    export_glb(parts, os.path.join(OUT, "robot3d.glb"))
    print("done")
