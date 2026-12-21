# Doraemon AI Companion Robot — Diploma Presentation

## Files

| File | What it is |
| --- | --- |
| `Doraemon_AI_Companion_Robot_Presentation.pptx` | **The presentation** — 11 slides, 16:9, speaker notes included |
| `Doraemon_Robot_3D_Model.glb` | Real 3D model of the robot — in PowerPoint use **Insert ▸ 3D Models** and drag to spin it live |
| `assets/turntable.gif` | 360° turntable animation embedded on slide 5 (auto-plays in slideshow) |
| `assets/` | Source renders: front / side / back / iso views, hero image, concept poster |
| `render_3d.py` | Builds the robot from primitives (~40k triangles) and renders everything |
| `build_ppt.py` | Assembles the PPTX (theme, layout, speaker notes) |
| `preview/` | Rough PNG thumbnails of each slide (layout check) |

## Slide outline

1. Title — Doraemon AI Companion Robot
2. Agenda
3. Introduction & Objectives (+ concept poster)
4. Design Overview — dimensions + 4 multi-view 3D renders
5. **Full 3D View — 360° turntable + interactive GLB instructions**
6. Key Components — the 9 hardware blocks
7. How It Works — Voice → AI → Response → Action
8. Build Guide — 5 steps
9. Facial Expressions & Features
10. Future Scope & Recommended Upgrades
11. Thank You / Q&A

## Regenerate

```bash
pip install -r requirements.txt
python render_3d.py   # rebuild assets (views, GIF, GLB)
python build_ppt.py   # rebuild the PPTX
python preview.py     # rebuild layout thumbnails
```

## Demo tips

- Run the slideshow with **F5** — the slide-5 turntable GIF animates automatically.
- For the live interactive model: `Insert ▸ 3D Models ▸ Doraemon_Robot_3D_Model.glb`,
  then drag with the mouse to orbit (PowerPoint 2016+/365).
- Fill in `‹your names here›` and `‹faculty name›` on the title slide before submitting.
