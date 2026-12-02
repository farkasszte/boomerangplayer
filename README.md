# Boomerang Player v5.1

<p align="center">
  <img src="resources/app_icon.png" width="120" height="120" alt="Boomerang Player Icon">
</p>

<p align="center">
  <a href="#-english">English</a> &middot;
  <a href="#-magyar">Magyar</a> &middot;
  <a href="https://farkasszte.github.io/boomerangplayer/">Website / Weboldal</a> &middot;
  <a href="https://github.com/farkasszte/boomerangplayer/releases">Releases / Kiadások</a>
</p>

---

## <a id="-english"></a>English

A high-performance, frame-accurate video analysis player built for **Windows 11 / 10**. Designed for sports coaching, biomechanics, animation review, and precise frame-by-frame inspection.

### Core Features

#### 1. Zero-Drift Bidirectional Playback & GPU Engine
- **Frame-Accurate Sync**: Powered by `ffprobe` stream metadata and a sliding RAM frame cache so UI counters, timeline sliders, and frames stay in lockstep.
- **Dual-Direction & Ping-Pong Playback**: Dedicated Forward and Backward play controls with instant direction switching.
- **Variable Playback Speed**: Smooth cached playback from **10% to 500%** speed, with optional speed lock across playlist items.
- **OpenGL GLSL Adjustments & Tone Mapping**: Real-time GPU brightness, contrast, gamma, saturation, hue, temperature, exposure, invert, sharpen, blur, rotation, and mirroring, plus automatic **HDR10 (PQ) / HLG-to-SDR** tone mapping.

#### 2. Annotation Suite & Media Export
- **Vector Drawing Tools**: Annotate directly on video frames using freehand pen, lines, arrows, rectangles, ellipses, triangles, text labels, and image watermarks.
- **Laser Mode**: Ephemeral presentation mode where annotations fade out automatically after interaction—ideal for live coaching and screen sharing.
- **Measurement & Erasers**: Built-in distance/angle measurement overlay, object eraser, area eraser, and transactional multi-step undo.
- **Frame & Segment Export**: Export annotated still frames (PNG/JPG/BMP/WebP) or trimmed loop segments (lossless copy or re-encoded with playback speed, mute, rotation, and color adjustments).

#### 3. A/B Looping, Zoom & Multi-Angle Synchronization
- **Multi-Segment Looping**: Set A/B loop markers and narrow the progress bar with **Zoom to Loop** or **Zoom to Window** modes.
- **Interactive Zoom & Pan**: Cursor-anchored zoom (**100%–1000%**) and smooth panning across zoomed details.
- **Multi-Instance UDP Sync**: Multicast peer-to-peer synchronization locks play/pause, playback speed, and frame positions across multiple open windows for multi-angle comparison.
- **Chronometer Overlay**: Track elapsed segment time cleanly on top of the viewport.

#### 4. Playlists, Audio EQ, Subtitles & Customization
- **Drag-and-Drop Playlists & `.bpl` Projects**: Drag media files or folders directly onto the player or playlist sidebar, reorder items manually via drag-and-drop, replace thumbnails from the current frame, and save/load `.bpl` projects with embedded thumbnails.
- **Motion Photos & Audio-Only Playback**: Automatically extracts embedded MP4 clips from Google/Samsung Motion Photos (`.jpg`/`.jpeg`), and plays MP3/audio tracks with a built-in **10-band equalizer**.
- **Subtitles & Personalization**: Customizable `.srt` / `.ass` / `.vtt` / `.sub` subtitles (font, outline, shadow, offset), custom color skins, configurable shortcuts, and **English / Hungarian** UI localization.
- **Per-Video Persistence**: Remembers last frame position, zoom level, loop markers, transforms, and color adjustments individually per file.

### Default Controls

| Action | Shortcut |
| :--- | :--- |
| Play / Pause (from viewer or playlist) | `Space` |
| Previous / Next Frame | `,` / `.` |
| Place Loop Marker | `S` |
| Toggle Loop Mode | `L` |
| Mute / Unmute Audio | `M` |
| Toggle Fullscreen | `F` |
| Subtitle Offset (`-100 ms` / `+100 ms`) | `[` / `]` |
| Play Selected Playlist Item | `Double-Click` or `Enter` |
| Move Selected Files to Recycle Bin | `Delete` |

### Getting Started

#### Prerequisites
- **Python 3.10+** (when running from source)
- **FFmpeg & FFprobe** (included in portable releases; place in the project root or system `PATH` when running from source)

#### Quick Start (From Source)
```bash
git clone https://github.com/farkasszte/boomerangplayer.git
cd boomerangplayer
pip install PyQt6 PyQt6-Fluent-Widgets numpy pywin32 pycaw
python main.py
```

#### Running Tests
```bash
python -m unittest discover -s tests -v
```

#### Building a Portable Executable
```bash
python build_dist.py
```
Outputs a standalone single-file executable in `dist/BoomerangPlayer.exe` bundling icons, translations, and FFmpeg/FFprobe binaries.

---

## <a id="-magyar"></a>Magyar

Nagy teljesítményű, képkocka-pontos videóelemző lejátszó **Windows 11 / 10** rendszerre. Sportedzéshez, biomechanikai elemzéshez, animáció-ellenőrzéshez és precíz képkockánkénti vizsgálathoz készült.

### Főbb funkciók

#### 1. Nulla csúszású, kétirányú lejátszás és GPU-motor
- **Képkocka-pontos szinkron**: Az `ffprobe` adatfolyam-adataira és csúszó RAM-gyorsítótárra épül, így a számláló, az idővonal-csúszka és a videókép mindig pontosan szinkronban marad.
- **Előre-, hátra- és Ping-Pong lejátszás**: Önálló előre és hátra lejátszás azonnali irányváltással.
- **Változtatható sebesség**: Folyamatos lejátszás **10% és 500%** között, opcionális sebességzárolással a videók között.
- **OpenGL GLSL képkorrekció és HDR-leképezés**: Valós idejű GPU-alapú fényerő, kontraszt, gamma, telítettség, színárnyalat, színhőmérséklet, expozíció, invertálás, élesítés, elmosás, forgatás és tükrözés, valamint automatikus **HDR10 (PQ) / HLG → SDR** tónusleképezés.

#### 2. Rajzelemző eszköztár és exportálás
- **Vektoros rajzeszközök**: Közvetlen rajzolás a videóra szabadkézi tollal, egyenessel, nyíllal, téglalappal, ellipszissel, háromszöggel, szöveggel és képvízjellel.
- **Lézer mód**: Ideiglenes bemutató mód, amelyben a rajzok a használat után automatikusan eltűnnek — ideális élő elemzésekhez és képernyőmegosztáshoz.
- **Mérés és radírozás**: Távolság- és szögmérő réteg, objektumradír, területi radír és többlépéses visszavonás.
- **Képkocka- és szakaszexport**: Rajzokkal ellátott állóképek (PNG/JPG/BMP/WebP) vagy vágott hurokszakaszok mentése (veszteségmentes másolással vagy sebességgel, némítással, forgatással és képkorrekciókkal újrakevert kódolással).

#### 3. A/B hurokjelölők, nagyítás és többkamerás szinkron
- **Többszegmenses hurok**: A/B jelölők elhelyezése, valamint fókuszált idővonal **Nagyítás hurokra** vagy **Nagyítás ablakra** nézettel.
- **Interaktív nagyítás és pásztázás**: Kurzorhoz rögzített nagyítás (**100%–1000%**) és sima mozgatás a részletek vizsgálatához.
- **Többpeldányos UDP szinkron**: Multicast hálózati szinkronizálás több megnyitott ablak között (lejátszás/szünet, sebesség és képkocka-pozíció azonnali követésével több kameraálláshoz).
- **Időmérő átfedés**: Beépített stopper/kronométer a kijelölt szakaszok időtartamának követéséhez.

#### 4. Lejátszási listák, hangszínszabályzó, feliratok és testreszabás
- **Drag & Drop lejátszási lista és `.bpl` projektek**: Médiafájlok vagy mappák közvetlen behúzása a lejátszóba vagy a lista területére, sorrend kézi átrendezése húzással, bélyegkép cseréje az aktuális képkockára, valamint `.bpl` projektek mentése/betöltése beágyazott bélyegképekkel.
- **Motion Photo és hangfájl-lejátszás**: Automatikusan kinyeri a beágyazott MP4 videót Google/Samsung Motion Photo (`.jpg`/`.jpeg`) fájlokból, valamint kezeli az MP3/audió fájlokat beépített **10 sávos hangszínszabályzóval (EQ)**.
- **Feliratok és témák**: Testreszabható `.srt` / `.ass` / `.vtt` / `.sub` feliratok (betűtípus, körvonal, árnyék, késleltetés), egyedi színfelületek, testreszabható gyorsbillentyűk és **magyar / angol** felület.
- **Fájlonkénti mentés**: Videónként megjegyzi az utolsó képkockát, nagyítást, jelölőket, forgatást és képkorrekciókat.

### Alapértelmezett gyorsbillentyűk

| Művelet | Billentyű |
| :--- | :--- |
| Lejátszás / Szünet (lejátszóban vagy listában) | `Space` |
| Előző / Következő képkocka | `,` / `.` |
| Hurokjelölő elhelyezése | `S` |
| Hurok mód ki/be | `L` |
| Hang némítása ki/be | `M` |
| Teljes képernyő ki/be | `F` |
| Felirat késleltetés (`-100 ms` / `+100 ms`) | `[` / `]` |
| Kijelölt listaelem elindítása | `Dupla kattintás` vagy `Enter` |
| Kijelölt fájlok Lomtárba helyezése | `Delete` |

### Használat és telepítés

#### Előfeltételek
- **Python 3.10+** (forráskódból történő futtatáshoz)
- **FFmpeg és FFprobe** (a hordozható kiadás tartalmazza; forráskódból a projekt mappájában vagy a rendszer `PATH`-ban szükséges)

#### Indítás forráskódból
```bash
git clone https://github.com/farkasszte/boomerangplayer.git
cd boomerangplayer
pip install PyQt6 PyQt6-Fluent-Widgets numpy pywin32 pycaw
python main.py
```

#### Tesztek futtatása
```bash
python -m unittest discover -s tests -v
```

#### Hordozható `.exe` készítése
```bash
python build_dist.py
```
Egy önálló, egyfájlos futtatható alkalmazást hoz létre a `dist/BoomerangPlayer.exe` útvonalon, amely tartalmazza az ikonokat, fordításokat és az FFmpeg/FFprobe binárisokat.
