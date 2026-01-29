from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlmodel import Field, SQLModel


class Photo(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True, index=True)

    # 归属相册（当前先用国家名作为 album key）
    album_key: str = Field(index=True)

    # 文件信息
    filename: str  # 存到磁盘上的文件名（uuid.ext）
    original_filename: str
    mime: str
    file_size: int

    # 元数据
    uploaded_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    shot_time: Optional[datetime] = Field(default=None, index=True)
    gps_lat: Optional[float] = Field(default=None, index=True)
    gps_lon: Optional[float] = Field(default=None, index=True)

    # 用户输入文案
    caption: str = ""


class PhotoPublic(SQLModel):
    id: str
    album_key: str
    filename: str
    original_filename: str
    mime: str
    file_size: int
    uploaded_at: datetime
    shot_time: Optional[datetime]
    gps_lat: Optional[float]
    gps_lon: Optional[float]
    caption: str
    raw_url: str

