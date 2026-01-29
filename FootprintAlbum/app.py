import asyncio
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.websockets import WebSocketDisconnect
from sqlmodel import Session, select

from globe_engine import GlobeEngine
from country_picker import CountryPicker
from db import ALBUM_DIR, init_db, session_dep
from exif_utils import parse_exif_from_bytes
from models import Photo, PhotoPublic

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_engine: GlobeEngine | None = None
_picker: CountryPicker | None = None


@app.on_event("startup")
def _startup():
    init_db()


def get_engine() -> GlobeEngine:
    global _engine
    if _engine is None:
        print("[server] creating GlobeEngine...")
        _engine = GlobeEngine(width=1100, height=800)
        print("[server] GlobeEngine ready ✅")
    return _engine


def get_picker() -> CountryPicker:
    global _picker
    if _picker is None:
        print("[server] creating CountryPicker...")
        _picker = CountryPicker()
        print("[server] CountryPicker ready ✅")
    return _picker


@app.get("/health")
def health():
    return {"ok": True}


def _photo_to_public(p: Photo) -> PhotoPublic:
    return PhotoPublic(
        id=p.id,
        album_key=p.album_key,
        filename=p.filename,
        original_filename=p.original_filename,
        mime=p.mime,
        file_size=p.file_size,
        uploaded_at=p.uploaded_at,
        shot_time=p.shot_time,
        gps_lat=p.gps_lat,
        gps_lon=p.gps_lon,
        caption=p.caption,
        raw_url=f"/photos/{p.id}/raw",
    )


@app.post("/photos", response_model=PhotoPublic)
async def upload_photo(
    album_key: str = Form(...),
    caption: str = Form(""),
    file: UploadFile = File(...),
    session: Session = Depends(session_dep),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="missing filename")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="empty file")

    # 保留扩展名（用于浏览器 mime 推断/下载），否则 fallback 为 .jpg
    suffix = Path(file.filename).suffix or ".jpg"
    photo = Photo(
        album_key=album_key,
        filename=f"tmp{suffix}",  # 先占位，后面改成 id.ext
        original_filename=file.filename,
        mime=file.content_type or "application/octet-stream",
        file_size=len(content),
        caption=caption or "",
    )

    exif = parse_exif_from_bytes(content)
    photo.shot_time = exif.shot_time
    photo.gps_lat = exif.gps_lat
    photo.gps_lon = exif.gps_lon

    # 用 photo.id 作为最终文件名
    photo.filename = f"{photo.id}{suffix.lower()}"
    dest_path = ALBUM_DIR / photo.filename
    dest_path.write_bytes(content)

    session.add(photo)
    session.commit()
    session.refresh(photo)
    return _photo_to_public(photo)


@app.get("/photos", response_model=list[PhotoPublic])
def list_photos(
    album_key: str | None = None,
    offset: int = 0,
    limit: int = 50,
    session: Session = Depends(session_dep),
):
    limit = max(1, min(limit, 200))
    offset = max(0, offset)

    stmt = select(Photo).order_by(Photo.uploaded_at.desc()).offset(offset).limit(limit)
    if album_key:
        stmt = stmt.where(Photo.album_key == album_key)

    rows = session.exec(stmt).all()
    return [_photo_to_public(p) for p in rows]


@app.get("/photos/{photo_id}/raw")
def get_photo_raw(photo_id: str, session: Session = Depends(session_dep)):
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="photo not found")

    path = (ALBUM_DIR / photo.filename).resolve()
    # 防止 path traversal
    if ALBUM_DIR.resolve() not in path.parents and path != ALBUM_DIR.resolve():
        raise HTTPException(status_code=400, detail="invalid path")
    if not path.exists():
        raise HTTPException(status_code=404, detail="file missing")

    return FileResponse(path, media_type=photo.mime, filename=photo.original_filename)


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    print("[ws] client connected ✅")

    eng = get_engine()

    dyaw_buf = 0.0
    dpitch_buf = 0.0
    stop_event = asyncio.Event()

    async def reader():
        nonlocal dyaw_buf, dpitch_buf
        try:
            while not stop_event.is_set():
                try:
                    msg = await ws.receive_json()
                except WebSocketDisconnect:
                    break
                except Exception as e:
                    print("[ws] receive_json error:", repr(e))
                    break

                if not isinstance(msg, dict):
                    continue

                t = msg.get("type")
                if t == "rotate":
                    try:
                        dyaw_buf += float(msg.get("dyaw", 0.0))
                        dpitch_buf += float(msg.get("dpitch", 0.0))
                    except Exception:
                        pass

                elif t == "enter_album":
                    picker = get_picker()

                    sx = float(msg.get("screenX", 0))
                    sy = float(msg.get("screenY", 0))
                    sw = float(msg.get("screenW", 1))
                    sh = float(msg.get("screenH", 1))

                    country = picker.pick_country_from_screen(
                        engine=eng,
                        screen_x=sx,
                        screen_y=sy,
                        screen_w=sw,
                        screen_h=sh,
                        radius=1.0,
                    )

                    print("[ws] picked country:", country)

                    # ✅ 这里调用你的 album_controller（现在先 stub）
                    result = enter_album(country)  # 如果你用方案A(不需要)，就删掉这行并自己构造 result

                    # ✅ 发给前端：统一用 open_album
                    await ws.send_json({
                        "type": "open_album",
                        "data": result,
                    })

        finally:
            stop_event.set()

    reader_task = asyncio.create_task(reader())

    try:
        while not stop_event.is_set():
            if dyaw_buf != 0.0 or dpitch_buf != 0.0:
                eng.rotate(dyaw_buf, dpitch_buf)
                dyaw_buf = 0.0
                dpitch_buf = 0.0

            frame_b64 = eng.frame_base64_jpeg(quality=80)
            await ws.send_json({"type": "frame", "b64": frame_b64})

            await asyncio.sleep(1 / 30)

    except WebSocketDisconnect:
        print("[ws] client disconnected")
    except Exception as e:
        print("[ws] main loop error:", repr(e))
    finally:
        stop_event.set()
        try:
            reader_task.cancel()
        except Exception:
            pass
        print("[ws] connection closed cleanup ✅")
